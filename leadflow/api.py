import os,sqlite3
from pathlib import Path
from fastapi import FastAPI,HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel,ValidationError
from .crm import CRM,Conflict
from .models import Website,Instagram
from .policy import SLOTS,MAX_MESSAGES

def create_app(crm=None):
    crm=crm or CRM(os.getenv("LEADFLOW_DB","leadflow.db"),os.getenv("LEADFLOW_MODE","offline"))
    app=FastAPI(title="LeadFlow AI",version="1.0")
    app.state.crm=crm
    def process(fn,*args):
        try: return fn(*args)
        except KeyError:raise HTTPException(404,"Unknown lead")
        except Conflict as e:raise HTTPException(409,str(e))
        except (ValidationError,ValueError):raise HTTPException(422,"Invalid lead payload")
        except sqlite3.Error:raise HTTPException(503,"CRM unavailable; retry same event ID")
    @app.get("/",response_class=HTMLResponse)
    def dashboard():return Path(__file__).with_name("dashboard.html").read_text()
    @app.post("/api/webhooks/website")
    def website(p:Website):return process(crm.intake,"website",p.model_dump())
    @app.post("/api/webhooks/instagram")
    def instagram(p:Instagram):return process(crm.intake,"instagram",p.model_dump())
    @app.get("/api/leads")
    def leads():return crm.list()
    @app.get("/api/leads/{lead_id}")
    def detail(lead_id:str):return process(crm.details,lead_id)
    class Book(BaseModel):
        slot:str
    @app.post("/api/leads/{lead_id}/book")
    def book(lead_id:str,p:Book):return process(crm.book,lead_id,p.slot)
    @app.post("/api/leads/{lead_id}/close")
    def close(lead_id:str):return process(crm.close_lead,lead_id)
    @app.get("/api/errors")
    def errors():return crm.errors()
    @app.post("/api/maintenance/expire")
    def expire():return {"parked":crm.expire()}
    @app.get("/api/meta")
    def meta():return {"mode":crm.mode,"model":os.getenv("LLM_MODEL","openai/gpt-oss-20b") if crm.mode=="llm" else "offline-rules","slots":SLOTS,"max_messages":MAX_MESSAGES,"delivery":"simulated","crm":"SQLite"}
    return app
app=create_app()
