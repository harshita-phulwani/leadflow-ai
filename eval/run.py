import argparse,json,time,statistics,os
from pathlib import Path
from collections import Counter
from leadflow.crm import CRM
from .dataset import C
LABELS=["Hot","Warm","Cold"]
def run(mode,variant):
    crm=CRM(":memory:",mode,variant);rows=[];seen={}
    for c in C:
        exp=c["expected"];before=sum(len(crm.details(l["id"])["outbox"]) for l in crm.list())
        start=time.perf_counter();r=crm.intake(c["source"],c["payload"]);ms=(time.perf_counter()-start)*1000
        after=sum(len(crm.details(l["id"])["outbox"]) for l in crm.list())
        field_results={k:r["fields"].get(k)==v for k,v in exp["fields"].items()}
        dedup_ok=(r["duplicate"]==exp.get("duplicate",False) and r["replay"]==exp.get("replay",False)) if not exp.get("replay") else (r["replay"] and before==after)
        if exp.get("same_as"):dedup_ok=dedup_ok and r["lead_id"]==seen[exp["same_as"]]
        seen[c["id"]]=r["lead_id"]
        rows.append({"id":c["id"],"category":c["category"],"expected_label":exp["label"],"label":r["score"]["label"],"expected_route":exp["route"],"route":r["route"],"field_results":field_results,"fields":r["fields"],"dedup_correct":dedup_ok,"status":r["status"],"latency_ms":round(ms,3),"model":r["model"],"replay":r["replay"],"expected_fields":exp["fields"]})
    matrix={a:{b:sum(x["expected_label"]==a and x["label"]==b for x in rows) for b in LABELS} for a in LABELS}
    per={}
    for a in LABELS:
        tp=matrix[a][a];pred=sum(matrix[b][a] for b in LABELS);actual=sum(matrix[a].values())
        per[a]={"precision":tp/pred if pred else 0,"recall":tp/actual if actual else 0,"support":actual}
    field_flags=[v for r in rows for v in r["field_results"].values()]
    dups=[r for r in rows if r["category"]=="duplicate"]
    # A replay has no model call; don't count returned cached usage again.
    model_rows=[r["model"] for r in rows if r["model"] and not r["replay"]]
    costs=[m.get("cost_usd") for m in model_rows]
    total_cost=sum(costs) if all(x is not None for x in costs) else None
    metrics={"mode":mode,"variant":variant,"n":len(rows),"categories":dict(Counter(r["category"] for r in rows)),"accuracy":sum(r["label"]==r["expected_label"] for r in rows)/len(rows),"confusion_matrix":matrix,"per_class":per,"routing_accuracy":sum(r["route"]==r["expected_route"] for r in rows)/len(rows),"field_accuracy":sum(field_flags)/len(field_flags),"field_checks":len(field_flags),"duplicate_accuracy":sum(r["dedup_correct"] for r in dups)/len(dups),"mean_latency_ms":statistics.mean(r["latency_ms"] for r in rows),"p95_latency_ms":sorted(r["latency_ms"] for r in rows)[int(.95*(len(rows)-1))],"tokens_in":sum(m.get("tokens_in",0) for m in model_rows),"tokens_out":sum(m.get("tokens_out",0) for m in model_rows),"cost_per_lead_usd":total_cost/len(rows) if total_cost is not None else None,"provider_successes":sum(m.get("provider_ok") is True for m in model_rows),"provider_failures":sum(m.get("provider_ok") is False for m in model_rows),"unique_leads":len(crm.list()),"rows":rows}
    crm.close();return metrics
def report(results):
    pct=lambda n:f"{n:.1%}"
    out=["# Evaluation report","",f"Mode: **{results[0]['mode']}**. Evaluated 30 synthetic labelled events per variant. Offline is a deterministic extractor comparison, **not a live LLM prompt/model comparison**. Live mode uses two versioned prompts with the same model and reports provider failures separately.","","| Variant | Score accuracy | Hot recall | Field accuracy | Route accuracy | Duplicate accuracy | Mean / p95 ms | Cost/lead USD | Live success/failure |","|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in results:
        out.append(f"| {m['variant']} | {pct(m['accuracy'])} | {pct(m['per_class']['Hot']['recall'])} | {pct(m['field_accuracy'])} | {pct(m['routing_accuracy'])} | {pct(m['duplicate_accuracy'])} | {m['mean_latency_ms']:.2f} / {m['p95_latency_ms']:.2f} | {m['cost_per_lead_usd'] if m['cost_per_lead_usd'] is not None else 'unknown'} | {m['provider_successes']}/{m['provider_failures']} |")
    out+=["","## Dataset",f"Category counts: {results[0]['categories']}. Duplicates are retained in the event-level scoring metrics; unique lead count is reported separately. Field accuracy measures the explicitly labelled field checks, not all possible fields."]
    for m in results:
        out+=["",f"## {m['variant']} confusion matrix (actual rows, predicted columns)","","| Actual | Hot | Warm | Cold | Precision | Recall |","|---|---:|---:|---:|---:|---:|"]
        for a in LABELS:
            out.append(f"| {a} | "+ " | ".join(str(m["confusion_matrix"][a][b]) for b in LABELS)+f" | {pct(m['per_class'][a]['precision'])} | {pct(m['per_class'][a]['recall'])} |")
        out+=["","Failure analysis (score, routing, extraction or dedup mismatches):",""]
        fails=[r for r in m["rows"] if r["label"]!=r["expected_label"] or r["route"]!=r["expected_route"] or not all(r["field_results"].values()) or not r["dedup_correct"]]
        out+= [f"- **{r['id']}** ({r['category']}): expected {r['expected_label']}/{r['expected_route']}, got {r['label']}/{r['route']}; field mismatches: {[k for k,v in r['field_results'].items() if not v] or 'none'}; dedup correct: {r['dedup_correct']}." for r in fails] or ["- No mismatches on the labelled development dataset."]
    out+=["","## Interpretation","V2 extends the offline extractor with typo/Hinglish handling; its live prompt adds evidence grounding and explicit missing-field instructions. Critical guardrails and score thresholds are unchanged. Hot recall is protected by conservative clarification instead of discarding partially qualified prospects. The offline result is reproducible, but this small, development-used dataset is not a holdout. A true live model comparison requires configured credentials; provider failure/fallback results are not proof of model quality. Cost is zero for offline; unknown for live unless current prices are explicitly supplied. Latency is local end-to-end workflow time, not production throughput."]
    return "\n".join(out)+"\n"
def main():
    p=argparse.ArgumentParser();p.add_argument("--mode",choices=["offline","llm"],default="offline");p.add_argument("--output",default="eval/results");a=p.parse_args()
    if a.mode=="llm" and not os.getenv("LLM_API_KEY"):p.error("set LLM_API_KEY before live evaluation; no fabricated LLM metrics")
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    results=[run(a.mode,v) for v in ("v1","v2")]
    (out/"metrics.json").write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n")
    (out/"report.md").write_text(report(results));Path("eval/dataset.json").write_text(json.dumps(C,indent=2,ensure_ascii=False)+"\n")
    print(report(results))
if __name__=="__main__":main()
