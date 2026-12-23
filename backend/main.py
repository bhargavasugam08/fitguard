from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from database import (
    get_or_create_user,
    get_today_summary,
    update_user_settings,
)
from graph import fit_graph
from scheduler import start_scheduler, stop_scheduler
from schemas import UserSettingsUpdate
from telegram_bot import start_telegram_polling, stop_telegram_polling


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_telegram_polling()
    try:
        start_scheduler()
        yield
    finally:
        try:
            stop_scheduler()
        finally:
            stop_telegram_polling()


app = FastAPI(title="FitGuard AI Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatTestRequest(BaseModel):
    phone: str
    message: str


@app.get("/")
async def root():
    return {"service": "fitguard-ai", "status": "running", "docs": "/docs"}


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "fitguard-ai"}


@app.post("/api/chat")
async def chat_from_web(payload: ChatTestRequest):
    """Lets you test the full multi-agent pipeline directly from the React dashboard."""
    user = get_or_create_user(phone=payload.phone.strip())
    result = fit_graph.invoke(
        {
            "user": user,
            "message": payload.message.strip(),
            "intent": "",
            "action_summary": "",
            "specialist_notes": "",
            "reply": "",
        }
    )
    return {
        "intent": result["intent"],
        "action_summary": result.get("action_summary", ""),
        "reply": result["reply"],
    }


@app.get("/api/dashboard")
async def get_dashboard(phone: str):
    """Returns user profile, reminder toggles, today's totals, logs, and workouts."""
    if not phone.strip():
        raise HTTPException(status_code=400, detail="phone query param is required")
    user = get_or_create_user(phone=phone.strip())
    summary = get_today_summary(user["id"])
    return {
        "user": user,
        "totals": summary["totals"],
        "logs": summary["logs"],
        "workouts": summary["workouts"],
    }


@app.patch("/api/settings")
async def patch_settings(phone: str, updates: UserSettingsUpdate):
    """Updates daily targets and water/food reminder toggles from the website."""
    get_or_create_user(phone=phone.strip())
    updated = update_user_settings(phone.strip(), updates.model_dump())
    return {"user": updated}