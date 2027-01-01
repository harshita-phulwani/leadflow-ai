MAX_MESSAGES=2
SLOTS={"demo-slot-a":"Tuesday, 10:00 IST","demo-slot-b":"Wednesday, 15:00 IST"}
TRANSITIONS={
"New":{"Qualifying","Opted-out","Handed Over"},
"Qualifying":{"Scored","Handed Over","Opted-out"},
"Scored":{"Follow-up Sent","Awaiting Reply","Booking Offered","Parked","Handed Over","Opted-out"},
"Awaiting Reply":{"Qualifying","Parked","Opted-out","Handed Over"},
"Follow-up Sent":{"Qualifying","Closed","Opted-out","Handed Over"},
"Booking Offered":{"Booked","Qualifying","Closed","Opted-out","Handed Over"},
"Booked":{"Closed","Opted-out","Handed Over"},
"Parked":{"Qualifying","Opted-out","Closed","Handed Over"},
"Handed Over":{"Closed","Opted-out"},
"Closed":{"Opted-out"},
"Opted-out":set(),
}
def score(f, reachable):
    signals={"need":25 if f.need else 0,"intent":20 if f.intent=="buy" else 10 if f.intent=="explore" else 0,"budget":20 if f.budget else 0,"timeline":20 if f.timeline=="urgent" else 10 if f.timeline=="soon" else 0,"decision_maker":10 if f.decision_maker else 0,"contact":5 if reachable else 0}
    points=sum(signals.values())
    missing=[k for k,v in (("need",f.need),("budget",f.budget),("timeline",f.timeline),("decision_maker",f.decision_maker is not None),("contact",reachable)) if not v]
    confidence=round(.4+.12*(5-len(missing)),2)
    if f.intent=="out_of_scope": label="Cold";confidence=.95
    elif points>=85 and f.intent=="buy" and f.budget and f.timeline=="urgent" and f.decision_maker and reachable: label="Hot"
    elif points>=25: label="Warm"
    else: label="Cold"
    return dict(label=label,points=points,confidence=confidence,signals=signals,missing=missing,reason=f"{points}/100; intent={f.intent}; "+("missing "+", ".join(missing) if missing else "all critical fields present"))

TEMPLATES={
"book":"Thanks for your enquiry. Would you like a consultation via Google Meet? Please choose demo slot A (Tuesday 10:00 IST) or B (Wednesday 15:00 IST). These are simulated options, not live availability.",
"warm":"Thanks for your interest in our technology services. Would you like to discuss your project requirements with our team?",
"clarify":"Thanks for reaching out. Could you share {questions}? We will use this to understand your requirements.",
"confirm":"Your simulated consultation choice is recorded. No real calendar event or invitation was created."
}
