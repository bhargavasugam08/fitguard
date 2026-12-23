import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    raise RuntimeError("Missing SUPABASE_URL or SUPABASE_SERVICE_KEY in .env")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


def normalize_phone(phone: str) -> str:
    """Always store/lookup Telegram IDs in the format 'telegram:<chat_id>'."""
    phone = phone.strip()
    if phone and not phone.startswith("telegram:"):
        phone = f"telegram:{phone}"
    return phone


def get_or_create_user(phone: str, name: str = "User") -> dict:
    phone = normalize_phone(phone)
    resp = supabase.table("fit_users").select("*").eq("phone", phone).limit(1).execute()
    if resp.data:
        return resp.data[0]
    created = (
        supabase.table("fit_users")
        .insert({"phone": phone, "name": name})
        .execute()
    )
    return created.data[0]


def get_user_by_phone(phone: str) -> dict | None:
    phone = normalize_phone(phone)
    resp = supabase.table("fit_users").select("*").eq("phone", phone).limit(1).execute()
    return resp.data[0] if resp.data else None


def get_all_users() -> list[dict]:
    resp = supabase.table("fit_users").select("*").order("created_at", desc=False).execute()
    return resp.data or []


def update_user_settings(phone: str, updates: dict) -> dict:
    phone = normalize_phone(phone)
    clean = {k: v for k, v in updates.items() if v is not None}
    if not clean:
        return get_or_create_user(phone)
    resp = (
        supabase.table("fit_users")
        .update(clean)
        .eq("phone", phone)
        .execute()
    )
    return resp.data[0]


def log_food(
    user_id: str,
    raw_text: str,
    estimated: bool,
    calories: int,
    protein: float,
    carbs: float,
    fat: float,
) -> dict:
    resp = (
        supabase.table("fit_logs")
        .insert(
            {
                "user_id": user_id,
                "log_type": "food",
                "raw_text": raw_text,
                "estimated": estimated,
                "calories": calories,
                "protein": protein,
                "carbs": carbs,
                "fat": fat,
                "water_ml": 0,
            }
        )
        .execute()
    )
    return resp.data[0]


def log_water(user_id: str, raw_text: str, water_ml: int) -> dict:
    resp = (
        supabase.table("fit_logs")
        .insert(
            {
                "user_id": user_id,
                "log_type": "water",
                "raw_text": raw_text,
                "estimated": False,
                "water_ml": water_ml,
            }
        )
        .execute()
    )
    return resp.data[0]


def log_workout(
    user_id: str,
    raw_text: str,
    exercise: str,
    sets: int,
    reps: int,
    weight_kg: float,
) -> dict:
    resp = (
        supabase.table("fit_workouts")
        .insert(
            {
                "user_id": user_id,
                "raw_text": raw_text,
                "exercise": exercise,
                "sets": sets,
                "reps": reps,
                "weight_kg": weight_kg,
            }
        )
        .execute()
    )
    return resp.data[0]


def _start_of_today_utc() -> str:
    now = datetime.now(timezone.utc)
    return datetime(now.year, now.month, now.day, tzinfo=timezone.utc).isoformat()


def get_today_summary(user_id: str) -> dict:
    since = _start_of_today_utc()
    logs_resp = (
        supabase.table("fit_logs")
        .select("*")
        .eq("user_id", user_id)
        .gte("created_at", since)
        .order("created_at", desc=True)
        .execute()
    )
    workouts_resp = (
        supabase.table("fit_workouts")
        .select("*")
        .eq("user_id", user_id)
        .gte("created_at", since)
        .order("created_at", desc=True)
        .execute()
    )
    logs = logs_resp.data or []
    workouts = workouts_resp.data or []

    totals = {
        "calories": sum(r.get("calories", 0) for r in logs if r["log_type"] == "food"),
        "protein": round(sum(r.get("protein", 0.0) for r in logs if r["log_type"] == "food"), 1),
        "carbs": round(sum(r.get("carbs", 0.0) for r in logs if r["log_type"] == "food"), 1),
        "fat": round(sum(r.get("fat", 0.0) for r in logs if r["log_type"] == "food"), 1),
        "water_ml": sum(r.get("water_ml", 0) for r in logs if r["log_type"] == "water"),
    }
    return {
        "totals": totals,
        "logs": logs,
        "workouts": workouts,
    }