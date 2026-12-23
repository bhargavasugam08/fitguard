from apscheduler.schedulers.background import BackgroundScheduler
from database import get_all_users, get_today_summary
from telegram_bot import send_telegram_message, DASHBOARD_URL

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")


def send_water_reminders():
    """
    Runs every 2 hours (9 AM - 9 PM IST).
    Only sends a reminder if the user enabled water reminders on the website
    AND hasn't hit their daily water goal yet.
    """
    users = get_all_users()
    for user in users:
        if not user.get("water_reminders_enabled", True):
            continue
        summary = get_today_summary(user["id"])
        drank = summary["totals"]["water_ml"]
        goal = user.get("water_goal_ml", 3000)
        remaining = goal - drank
        if remaining > 0:
            msg = (
                f"HYDRATION CHECK\n\n"
                f"{user['name']}, you're at {drank} of {goal} ml.\n"
                f"{remaining} ml to go. Stay sharp.\n\n"
                f"Log it: {DASHBOARD_URL}"
            )
            try:
                send_telegram_message(user["phone"], msg)
            except Exception as exc:
                print(f"[SCHEDULER] Water reminder failed for {user['phone']}: {exc}")


def send_food_reminder(meal_label: str):
    """Sends breakfast/lunch/dinner check-in if food reminders are enabled."""
    users = get_all_users()
    for user in users:
        if not user.get("food_reminders_enabled", True):
            continue
        summary = get_today_summary(user["id"])
        cals = summary["totals"]["calories"]
        goal = user.get("calorie_goal", 2200)
        msg = (
            f"{meal_label.upper()} CHECK-IN\n\n"
            f"{user['name']}, fuel matters. What's on your plate?\n"
            f"Today: {cals} / {goal} kcal.\n\n"
            f"Log it: {DASHBOARD_URL}"
        )
        try:
            send_telegram_message(user["phone"], msg)
        except Exception as exc:
            print(f"[SCHEDULER] Food reminder failed for {user['phone']}: {exc}")


def start_scheduler():
    if scheduler.running:
        return

    # Water reminders every 2 hours between 9 AM and 9 PM IST
    scheduler.add_job(
        send_water_reminders,
        "cron",
        hour="9,11,13,15,17,19,21",
        minute=0,
        id="water_reminders",
        replace_existing=True,
    )

    # Meal check-ins (Breakfast, Lunch, Dinner)
    scheduler.add_job(
        send_food_reminder,
        "cron",
        hour=9,
        minute=30,
        args=["Breakfast"],
        id="meal_breakfast",
        replace_existing=True,
    )
    scheduler.add_job(
        send_food_reminder,
        "cron",
        hour=14,
        minute=0,
        args=["Lunch"],
        id="meal_lunch",
        replace_existing=True,
    )
    scheduler.add_job(
        send_food_reminder,
        "cron",
        hour=21,
        minute=0,
        args=["Dinner"],
        id="meal_dinner",
        replace_existing=True,
    )

    scheduler.start()
    print("[SCHEDULER] FitGuard AI reminder scheduler started (IST).")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)