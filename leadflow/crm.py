import sqlite3,json,hashlib,uuid,datetime as dt,os,time,threading
from .models import normalize,guard,mask
from .extract import extract
from .policy import TRANSITIONS,score,MAX_MESSAGES,SLOTS,TEMPLATES
def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def js(x): return json.dumps(x,ensure_ascii=False,sort_keys=True)
def hashval(x):return hashlib.sha256(js(x).encode()).hexdigest()
class Conflict(ValueError): pass
class CRM:
    def __init__(self,path="leadflow.db", mode="offline",variant="v2",transport=None,deliver=None):
        self.path=path;self.mode=mode;self.variant=variant;self.transport=transport;self.deliver=deliver or (lambda msg: None)
        self.lock=threading.RLock()
        self.conn=sqlite3.connect(path,check_same_thread=False,timeout=5)
        self.conn.row_factory=sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS leads(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS identities(key TEXT PRIMARY KEY, lead_id TEXT NOT NULL REFERENCES leads(id));
        CREATE TABLE IF NOT EXISTS events(source TEXT,event_id TEXT,digest TEXT,lead_id TEXT REFERENCES leads(id),result TEXT NOT NULL,PRIMARY KEY(source,event_id));
        CREATE TABLE IF NOT EXISTS activities(id INTEGER PRIMARY KEY,lead_id TEXT REFERENCES leads(id),at TEXT,kind TEXT,data TEXT);
        CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY,lead_id TEXT REFERENCES leads(id),event_key TEXT UNIQUE,body TEXT,state TEXT,at TEXT);
        CREATE TABLE IF NOT EXISTS errors(id INTEGER PRIMARY KEY,lead_id TEXT,at TEXT,stage TEXT,detail TEXT);
        CREATE TABLE IF NOT EXISTS bookings(lead_id TEXT PRIMARY KEY REFERENCES leads(id),slot TEXT,at TEXT);
        """)
    def close(self): self.conn.close()
    def _audit(self,lid,kind,data): self.conn.execute("INSERT INTO activities(lead_id,at,kind,data) VALUES(?,?,?,?)",(lid,now(),kind,mask(js(data))))
    def _error(self,lid,stage,detail): self.conn.execute("INSERT INTO errors(lead_id,at,stage,detail) VALUES(?,?,?,?)",(lid,now(),stage,mask(str(detail))))
    def _save(self,l): self.conn.execute("INSERT INTO leads VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",(l["id"],js(l)))
    def _load(self,lid):
        row=self.conn.execute("SELECT data FROM leads WHERE id=?",(lid,)).fetchone()
        if not row: raise KeyError(lid)
        return json.loads(row[0])
    def _transition(self,l,status):
        if status==l["status"]:return
        if status not in TRANSITIONS[l["status"]]:raise Conflict(f"Invalid transition {l['status']} -> {status}")
        self._audit(l["id"],"transition",{"from":l["status"],"to":status})
        l["status"]=status;l["updated_at"]=now()
    def _send(self,l,event_key,template,questions=None):
        if l["status"] in {"Opted-out","Handed Over","Closed"}: return False
        count=self.conn.execute("SELECT COUNT(*) FROM outbox WHERE lead_id=?",(l["id"],)).fetchone()[0]
        if count>=MAX_MESSAGES: self._audit(l["id"],"suppressed",{"reason":"message_limit"});return False
        if self.conn.execute("SELECT 1 FROM outbox WHERE event_key=?",(event_key,)).fetchone():return False
        msg=TEMPLATES[template].format(questions=questions or "")
        outcome="failed"
        # Delivery is deliberately simulated and can be fault-injected for tests; no external API calls.
        for _ in range(3):
            try: self.deliver(msg);outcome="simulated";break
            except Exception: time.sleep(.01)
        self.conn.execute("INSERT INTO outbox VALUES(?,?,?,?,?,?)",(str(uuid.uuid4()),l["id"],event_key,msg,outcome,now()))
        self._audit(l["id"],"delivery",{"template":template,"status":outcome})
        if outcome=="failed":self._error(l["id"],"delivery","3 attempts exhausted")
        return outcome=="simulated"
    def intake(self, source, payload):
        n=normalize(source,payload)
        for attempt in range(3):
            try:
                with self.lock,self.conn: return self._intake(n)
            except sqlite3.OperationalError as e:
                if attempt<2:time.sleep(.1*2**attempt);continue
                # Only a hash is written when the DB itself is unavailable.
                try:
                    with open(os.getenv("LEADFLOW_DEADLETTER","errors.jsonl"),"a") as f:f.write(js({"at":now(),"event_hash":hashval(n),"stage":"crm_write","error":type(e).__name__})+"\n")
                except OSError:pass
                raise
    def _intake(self,n):
        source,eid=n["source"],n["event_id"];digest=hashval(n);event_key=source+":"+eid
        old=self.conn.execute("SELECT digest,result FROM events WHERE source=? AND event_id=?",(source,eid)).fetchone()
        if old:
            if old["digest"]!=digest:raise Conflict("Event ID reused with different payload")
            return {**json.loads(old["result"]),"replay":True}
        ids={r[0] for ident in n["identities"] for r in self.conn.execute("SELECT lead_id FROM identities WHERE key=?",(ident,))}
        collision=len(ids)>1; duplicate=len(ids)==1
        if collision or not ids:
            l={"id":str(uuid.uuid4()),"sources":[source],"name":n["name"],"contact":{k:n[k] for k in ("email","phone","handle")},"fields":{},"score":None,"status":"New","owner":"AI queue","created_at":now(),"updated_at":now(),"last_message":"","route":None}
            self._save(l)
        else:
            l=self._load(next(iter(ids)));l["sources"]=sorted(set(l["sources"]+[source]))
            l["name"]=l["name"] or n["name"]
            for k in ("email","phone","handle"):l["contact"][k]=l["contact"].get(k) or n[k]
        if not collision:
            for ident in n["identities"]: self.conn.execute("INSERT OR IGNORE INTO identities VALUES(?,?)",(ident,l["id"]))
        self._audit(l["id"],"input",{"source":source,"event":eid,"message":n["message"]})
        g=guard(n["message"])
        # Only new/active leads are processed. Opt-out supersedes every other route.
        if l["status"]=="Opted-out" or g=="opt_out":
            # All leads have a score, even suppressed cases; this is a policy override, not a model claim.
            l["score"]=l["score"] or dict(label="Cold",points=0,reason="Opt-out; not a sales opportunity",confidence=.99,signals={},missing=[])
            self._transition(l,"Opted-out");l["route"]="opt_out";l["owner"]="Suppression list"
        elif collision or g in {"sensitive","injection"}:
            l["score"]=l["score"] or dict(label="Cold",points=0,reason="Safety review required",confidence=.4,signals={},missing=[])
            if l["status"]!="Closed":self._transition(l,"Handed Over")
            l["route"]="human_review";l["owner"]="Human review";self._audit(l["id"],"guard",{"reason":g or "identity_collision"})
        elif l["status"] in {"Handed Over","Closed","Booked"}:
            self._audit(l["id"],"suppressed",{"reason":"terminal_or_human_owned"})
        else:
            prior_status=l["status"]
            self._transition(l,"Qualifying")
            # Combine previous facts-bearing text with the new clarification; never include raw contact fields in model payload.
            message=(l.get("last_message","")+"\n"+n["message"]).strip()[-6000:]
            f,meta=extract(message,self.variant,self.mode,self.transport)
            # Independent evidence check on high-stakes hot classification: raw message must independently support intent,
            # urgency and decision authority. Semantic model can extract other details, but cannot override these gates.
            if self.mode=="llm":
                from .extract import offline
                corroboration=offline(message,"v2")
                if f.timeline=="urgent" and corroboration.timeline!="urgent": f.timeline=None
                if f.decision_maker is True and corroboration.decision_maker is not True:f.decision_maker=None
            l["last_message"]=message;l["fields"]=f.model_dump()
            l["score"]=score(f,bool(l["contact"]["email"] or l["contact"]["phone"] or l["contact"]["handle"]))
            l["model"]=meta
            self._audit(l["id"],"extraction",{"facts":f.model_dump(),"meta":meta})
            self._transition(l,"Scored")
            s=l["score"];self._audit(l["id"],"decision",s)
            if meta["provider_ok"] is False:
                self._error(l["id"],"llm",meta.get("errors"));l["route"]="human_review"
            elif s["label"]=="Cold" and f.intent=="out_of_scope":l["route"]="park"
            elif s["confidence"]<.55 or not (l["contact"]["email"] or l["contact"]["phone"] or l["contact"]["handle"]):l["route"]="human_review"
            elif s["label"]=="Hot":l["route"]="book"
            elif s["label"]=="Warm" and s["missing"]:l["route"]="clarify"
            elif s["label"]=="Warm":l["route"]="follow_up"
            else:l["route"]="park"
            route=l["route"]
            if route=="human_review": self._transition(l,"Handed Over");l["owner"]="Human review"
            elif route=="park":self._transition(l,"Parked")
            else:
                qs=", ".join({"need":"your project need","budget":"your approximate budget","timeline":"your timeline","decision_maker":"who makes the decision","contact":"your preferred contact channel"}[x] for x in s["missing"][:2])
                if route=="book" and prior_status=="Booking Offered":
                    self._audit(l["id"],"suppressed",{"reason":"booking_offer_already_sent"})
                    success=True
                else:
                    success=self._send(l,event_key,{"book":"book","clarify":"clarify","follow_up":"warm"}[route],qs)
                if success:self._transition(l,{"book":"Booking Offered","clarify":"Awaiting Reply","follow_up":"Follow-up Sent"}[route])
                else:self._transition(l,"Handed Over");l["route"]="human_review";l["owner"]="Human review"
        l["updated_at"]=now();self._save(l)
        result={"lead_id":l["id"],"duplicate":duplicate,"replay":False,"status":l["status"],"score":l["score"],"route":l["route"],"fields":l["fields"],"model":l.get("model")}
        self.conn.execute("INSERT INTO events VALUES(?,?,?,?,?)",(source,eid,digest,l["id"],js(result)))
        return result
    def list(self):
        with self.lock:return [json.loads(r[0]) for r in self.conn.execute("SELECT data FROM leads ORDER BY rowid DESC")]
    def details(self,lid):
        with self.lock:
            l=self._load(lid)
            l["activity"]=[dict(r) for r in self.conn.execute("SELECT at,kind,data FROM activities WHERE lead_id=? ORDER BY id",(lid,))]
            l["outbox"]=[dict(r) for r in self.conn.execute("SELECT body,state,at FROM outbox WHERE lead_id=? ORDER BY rowid",(lid,))]
            l["bookings"]=[dict(r) for r in self.conn.execute("SELECT slot,at FROM bookings WHERE lead_id=?",(lid,))]
            return l
    def book(self,lid,slot):
        if slot not in SLOTS:raise Conflict("Unknown demo slot")
        with self.lock,self.conn:
            l=self._load(lid)
            if l["status"]=="Booked":
                old=self.conn.execute("SELECT slot FROM bookings WHERE lead_id=?",(lid,)).fetchone()
                if old and old[0]==slot:return self.details(lid)
                raise Conflict("Already booked")
            if l["status"]!="Booking Offered":raise Conflict("Lead is not eligible for booking")
            self.conn.execute("INSERT INTO bookings VALUES(?,?,?)",(lid,slot,now()))
            self._send(l,"booking:"+lid,"confirm")
            self._transition(l,"Booked");self._save(l);return self.details(lid)
    def close_lead(self,lid):
        with self.lock,self.conn:
            l=self._load(lid);self._transition(l,"Closed");self._save(l);return l
    def expire(self, hours=24):
        cutoff=dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=hours);count=0
        with self.lock,self.conn:
            for l in self.list():
                if l["status"]=="Awaiting Reply" and dt.datetime.fromisoformat(l["updated_at"])<=cutoff:
                    self._transition(l,"Parked");l["route"]="park";self._audit(l["id"],"timeout",{"reason":"no reply"});self._save(l);count+=1
        return count
    def errors(self):
        with self.lock:return [dict(r) for r in self.conn.execute("SELECT * FROM errors ORDER BY id DESC")]
