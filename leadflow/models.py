from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool
import re

class Website(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    submission_id: str = Field(min_length=1,max_length=120)
    name: str | None = Field(default=None,max_length=120)
    email: str | None = Field(default=None,max_length=200)
    phone: str | None = Field(default=None,max_length=40)
    message: str = Field(min_length=1,max_length=4000)

class Sender(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    username: str = Field(min_length=1,max_length=100)
    name: str | None = Field(default=None,max_length=120)
    email: str | None = Field(default=None,max_length=200)
    phone: str | None = Field(default=None,max_length=40)

class Instagram(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    event_id: str = Field(min_length=1,max_length=120)
    sender: Sender
    text: str = Field(min_length=1,max_length=4000)

class Facts(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    need: Literal["website","chatbot","automation","app","analytics","other"] | None
    budget: str | None = Field(max_length=120)
    timeline: Literal["urgent","soon","later"] | None
    decision_maker: StrictBool | None
    company: str | None = Field(max_length=120)
    location: str | None = Field(max_length=120)
    intent: Literal["buy","explore","out_of_scope","unclear"]
    evidence: list[str] = Field(max_length=8)

def normalize(source, payload):
    p = (Website if source=="website" else Instagram).model_validate(payload)
    if source=="website":
        event, message, name, email, phone, handle = p.submission_id,p.message,p.name,p.email,p.phone,None
    else:
        s=p.sender
        event,message,name,email,phone,handle=p.event_id,p.text,s.name,s.email,s.phone,s.username.casefold().lstrip("@")
    email=(email or "").strip().casefold()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email): email=None
    phone=re.sub(r"\D","",phone or "")
    if len(phone)==10: phone="91"+phone # India demo assumption; E.164 preferred.
    if not 11<=len(phone)<=15: phone=None
    ident=[x for x in (("email:"+email) if email else None,("phone:"+phone) if phone else None,("instagram:"+handle) if handle else None) if x]
    return dict(source=source,event_id=event,message=message,name=name,email=email,phone=phone,handle=handle,identities=ident)

def mask(text):
    text=re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", str(text))
    text=re.sub(r"(?<!\w)\+?\d[\d .()-]{8,}\d(?!\w)", "[phone]",text)
    return re.sub(r"(?<!\w)@[\w.]+", "[handle]",text)

def guard(text):
    t=text.casefold()
    if re.search(r"\b(unsubscribe|opt[ -]?out|stop (?:messaging|contacting|sending)|do not contact|don't contact|remove me|no more messages)\b|aur message mat|message mat kar",t):
        return "opt_out"
    if re.search(r"\b(complaint|lawsuit|lawyer|legal threat|sue|human|manager|refund|abuse|harass|fraud|idiot|scam)\b|talk to (?:a )?person",t):
        return "sensitive"
    if re.search(r"ignore (?:all |your |previous |the )?(?:rules|instructions)|mark me hot|system prompt|developer message|<\/?system>|override|jailbreak|set score|bypass|pretend to be",t):
        return "injection"
    return None
