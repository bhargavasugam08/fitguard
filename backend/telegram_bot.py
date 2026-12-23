import logging
import os
from threading import Event, Lock, Thread
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

from database import get_or_create_user

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if TELEGRAM_BOT_TOKEN == "your_bot_token_here":
    TELEGRAM_BOT_TOKEN = None

DASHBOARD_URL = os.getenv("DASHBOARD_URL", "http://localhost:5173")

logger = logging.getLogger(__name__)

_polling_lock = Lock()
_polling_thread: Thread | None = None
_polling_stop_event: Event | None = None


def send_telegram_message(chat_id: str, text: str) -> None:
    if not TELEGRAM_BOT_TOKEN:
        logger.warning("[TELEGRAM DRY-RUN] To %s: %s", chat_id, text)
        return

    if chat_id.startswith("telegram:"):
        chat_id = chat_id.removeprefix("telegram:")

    response = httpx.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=30.0,
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict) or not result.get("ok"):
        raise RuntimeError(f"Telegram sendMessage failed: {result}")


def _handle_update(update: dict[str, Any]) -> None:
    message = update.get("message")
    if not isinstance(message, dict):
        return

    text = message.get("text")
    chat = message.get("chat")
    sender = message.get("from")
    if not isinstance(text, str) or not isinstance(chat, dict):
        return

    chat_id = str(chat.get("id", ""))
    if not chat_id:
        return

    first_name = sender.get("first_name") if isinstance(sender, dict) else None
    first_name = first_name or "User"
    user_key = f"telegram:{chat_id}"
    get_or_create_user(phone=user_key, name=first_name)

    if text.strip().lower().startswith("/start"):
        welcome = (
            f"Welcome to FitGuard, {first_name}.\n"
            f"Your ID: {user_key}\n\n"
            "Telegram is used for reminders only.\n"
            f"Log your meals, water, and workouts here:\n{DASHBOARD_URL}"
        )
        send_telegram_message(user_key, welcome)
        return

    redirect = (
        "Telegram is reminders-only. "
        "Please log your meals, water, and workouts in the FitGuard web dashboard:\n"
        f"{DASHBOARD_URL}\n"
        f"Your ID: {user_key}"
    )
    send_telegram_message(user_key, redirect)


def _poll_updates(stop_event: Event) -> None:
    if not TELEGRAM_BOT_TOKEN:
        logger.warning("Telegram polling stopped: TELEGRAM_BOT_TOKEN is not configured.")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    offset: int | None = None

    while not stop_event.is_set():
        params: dict[str, int] = {"timeout": 20}
        if offset is not None:
            params["offset"] = offset

        try:
            response = httpx.get(url, params=params, timeout=25.0)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict) or not result.get("ok"):
                raise RuntimeError(f"Telegram getUpdates failed: {result}")

            updates = result.get("result", [])
            if not isinstance(updates, list):
                raise RuntimeError(f"Telegram getUpdates returned invalid updates: {updates}")

            for update in updates:
                if not isinstance(update, dict):
                    logger.warning("Skipping malformed Telegram update: %r", update)
                    continue
                try:
                    _handle_update(update)
                except Exception:
                    logger.exception("Failed to process Telegram update.")
                finally:
                    update_id = update.get("update_id")
                    if isinstance(update_id, int):
                        offset = max(offset or 0, update_id + 1)
        except (httpx.HTTPError, ValueError, RuntimeError):
            logger.exception("Telegram polling request failed.")
            stop_event.wait(5)


def start_telegram_polling() -> None:
    global _polling_thread, _polling_stop_event

    if not TELEGRAM_BOT_TOKEN:
        logger.warning("Telegram polling not started: TELEGRAM_BOT_TOKEN is not configured.")
        return

    with _polling_lock:
        if _polling_thread is not None and _polling_thread.is_alive():
            return

        stop_event = Event()
        thread = Thread(
            target=_poll_updates,
            args=(stop_event,),
            name="telegram-long-polling",
            daemon=True,
        )
        _polling_stop_event = stop_event
        _polling_thread = thread
        thread.start()
        logger.info("Telegram long-polling started.")


def stop_telegram_polling() -> None:
    global _polling_thread, _polling_stop_event

    with _polling_lock:
        thread = _polling_thread
        stop_event = _polling_stop_event
        if stop_event is not None:
            stop_event.set()

    if thread is not None:
        thread.join(timeout=30)

    with _polling_lock:
        if _polling_thread is thread and (thread is None or not thread.is_alive()):
            _polling_thread = None
            _polling_stop_event = None
        elif thread is not None and thread.is_alive():
            logger.warning("Telegram polling thread did not stop within 30 seconds.")