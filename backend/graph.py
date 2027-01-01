import json
import re
import time
from typing import Optional, TypedDict

from langgraph.graph import END, StateGraph
from pydantic import BaseModel

from database import (
    get_today_summary,
    log_food,
    log_water,
    log_workout,
    update_user_settings,
)
from llm import chat_structured, chat_text
from schemas import (
    FoodParseResult,
    IntentClassification,
    ProfileParseResult,
    WaterParseResult,
)


class FitState(TypedDict):
    user: dict
    message: str
    intent: str
    action_summary: str
    specialist_notes: str
    reply: str
    parts: dict
    parsed_workout: object


class LogParts(BaseModel):
    food_log: str = ""
    water_log: str = ""
    workout_log: str = ""


class ExerciseEntry(BaseModel):
    exercise: str = ""
    sets: Optional[int] = None
    reps: Optional[int] = None
    weight_kg: Optional[float] = None


class ExerciseList(BaseModel):
    is_workout: bool = False
    exercises: list[ExerciseEntry] = []


# Exercises waiting for details: user_id -> (saved_at, list of dicts)
PENDING_WORKOUTS: dict = {}
PENDING_TTL_SECONDS = 30 * 60

CARDIO_PATTERN = re.compile(
    r"\b(steps?|walk(ed|ing)?|run(ning)?|ran|jog(ged|ging)?|cycl(e|ed|ing)|swim(ming)?|swam|cardio|treadmill)\b",
    re.IGNORECASE,
)


def get_pending(user_id) -> list[dict]:
    saved_at, items = PENDING_WORKOUTS.get(user_id, (0, []))
    return items if time.time() - saved_at < PENDING_TTL_SECONDS else []


def parse_workout(msg: str, pending: list[dict]) -> ExerciseList:
    return chat_structured(
        "fit-primary",
        "Extract every exercise or activity in the user's message as a separate item.\n"
        "- Use null for any of sets, reps or weight_kg the user did not mention.\n"
        "- Set weight_kg=0 only if the user says bodyweight, or the exercise normally uses no weight (push-ups, crunches, pull-ups).\n"
        "- For walking, running, cycling, swimming or steps, keep the distance, count or duration in the exercise name (e.g. 'ran 3 km').\n"
        "- PENDING lists exercises still missing details. If the message supplies them (even a bare number like '35 kg'), "
        "return those items with the exact same exercise name and the new values.\n"
        "- is_workout: true only if the message is purely about exercise or supplies pending details. "
        "False for food, water, questions or profile updates such as body weight.\n"
        f"PENDING: {json.dumps(pending)}",
        msg,
        ExerciseList,
        temperature=0.0,
    )


GENERIC_WORKOUT_TERMS = {
    "workout",
    "legs",
    "leg",
    "leg day",
    "chest",
    "back",
    "arms",
    "shoulders",
    "push",
    "pull",
    "upper",
    "lower",
    "full body",
    "gym",
    "cardio",
    "training",
    "exercise",
    "biceps",
    "triceps",
    "abs",
    "core",
    "glutes",
    "back and biceps",
    "chest and triceps",
}

REQUIRED_PROFILE_FIELDS = [
    "age",
    "weight_kg",
    "height_cm",
    "gender",
    "activity_level",
    "goal",
]

ACTIVITY_MULTIPLIERS = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "athlete": 1.8,
    "senior": 1.25,
}

PROTEIN_PER_KG = {
    "sedentary": 0.9,
    "light": 1.1,
    "moderate": 1.6,
    "athlete": 2.0,
    "senior": 1.15,
}

GOAL_CALORIE_DELTA = {
    "fat_loss": -400,
    "maintain": 0,
    "muscle_gain": 300,
    "stamina": 150,
    "healthy_aging": 0,
}


def calculate_targets(
    age: int,
    weight_kg: float,
    height_cm: float,
    gender: str,
    activity_level: str,
    goal: str,
) -> dict:
    """Mifflin-St Jeor TDEE + persona-aware protein & water calculator."""
    base = 10 * float(weight_kg) + 6.25 * float(height_cm) - 5 * int(age)
    bmr = base + 5 if str(gender).lower() == "male" else base - 161

    multiplier = ACTIVITY_MULTIPLIERS.get(activity_level, 1.375)
    tdee = bmr * multiplier
    cal_delta = GOAL_CALORIE_DELTA.get(goal, 0)
    calorie_goal = max(1200, min(6000, int(round((tdee + cal_delta) / 10) * 10)))

    pro_factor = PROTEIN_PER_KG.get(activity_level, 1.2)
    if goal == "fat_loss" and activity_level in ("moderate", "athlete"):
        pro_factor = max(pro_factor, 1.8)
    protein_goal = max(30, min(400, int(round(float(weight_kg) * pro_factor))))

    water_base = float(weight_kg) * 35
    if activity_level == "athlete":
        water_base += 750
    elif activity_level == "moderate":
        water_base += 400
    water_goal_ml = max(1500, min(8000, int(round(water_base / 50) * 50)))

    return {
        "calorie_goal": calorie_goal,
        "protein_goal": protein_goal,
        "water_goal_ml": water_goal_ml,
    }


def _missing_profile_fields(user: dict) -> list[str]:
    return [f for f in REQUIRED_PROFILE_FIELDS if not user.get(f)]


def intent_router_node(state: FitState) -> FitState:
    user = state["user"]
    if not user.get("profile_completed"):
        state["intent"] = "update_goals"
        return state

    pending = get_pending(user["id"])
    if pending:
        parsed = parse_workout(state["message"], pending)
        if parsed.is_workout and parsed.exercises:
            state["intent"] = "workout_log"
            state["parsed_workout"] = parsed
            return state

    result: IntentClassification = chat_structured(
        "fit-fast",
        "Classify the user's fitness message into exactly one intent:\n"
        "- food_log: user is reporting food/meal/drink they ate (measured or unmeasured).\n"
        "- water_log: user is reporting water they drank.\n"
        "- workout_log: user is reporting a workout/exercise they completed, even vaguely (e.g. 'back and biceps workout').\n"
        "- update_goals: user is updating their age, weight, height, gender, activity level, lifestyle, goal, or asking to change/increase/decrease their daily calories, protein, or water target.\n"
        "- fitness_qa: user is asking a question or for advice (exercise alternatives, stretching, form, diet). "
        "A question such as 'can I eat only 500 calories a day?' is fitness_qa, not update_goals. Reporting skipped meals, fasting or crash dieting (e.g. 'I skipped meals for 2 days to cut fast') is also fitness_qa.",
        state["message"],
        IntentClassification,
        temperature=0.0,
    )
    state["intent"] = result.intent

    if result.intent in ("food_log", "water_log", "workout_log"):
        parts: LogParts = chat_structured(
            "fit-fast",
            "Split the message by category, copying the user's own words:\n"
            "- food_log: food or drinks other than plain water.\n"
            "- water_log: plain water.\n"
            "- workout_log: exercise, walking, running or steps.\n"
            "- Timing words such as 'after workout' or 'before gym' are context, not a workout_log.\n"
            "- Water used to mix or take a food or supplement (e.g. 'whey with water') belongs to food_log, not water_log.\n"
            "Keep all items of one category together. Use an empty string for absent categories.",
            state["message"],
            LogParts,
            temperature=0.0,
        )
        found = {k: v.strip() for k, v in parts.model_dump().items() if v.strip()}
        if len(found) > 1:
            state["intent"] = "multi_log"
            state["parts"] = found
    return state


def route_by_intent(state: FitState) -> str:
    intent = state.get("intent", "fitness_qa")
    if intent in ("food_log", "water_log"):
        return "nutrition_agent"
    if intent == "workout_log":
        return "workout_agent"
    if intent == "update_goals":
        return "profile_agent"
    if intent == "multi_log":
        return "multi_log_agent"
    return "coach_agent"


def profile_agent_node(state: FitState) -> FitState:
    user = state["user"]
    msg = state["message"]

    parsed: ProfileParseResult = chat_structured(
        "fit-primary",
        "Extract any profile or target updates from the user's message:\n"
        "- age (int), weight_kg (float), height_cm (float, convert feet/inches to cm if needed), gender ('male' or 'female').\n"
        "- activity_level: map desk/normal/beginner -> 'sedentary', light walk/yoga -> 'light', gym/regular workout -> 'moderate', competitive/heavy athlete -> 'athlete', 60+ or older adult -> 'senior'.\n"
        "- goal: map weight loss/cut -> 'fat_loss', muscle/bulk/gain -> 'muscle_gain', stay fit/maintain -> 'maintain', endurance/cardio -> 'stamina', healthy aging/mobility -> 'healthy_aging'.\n"
        "- Direct targets if explicitly requested: calorie_goal, protein_goal, water_goal_ml.\n"
        "- Relative deltas if user says increase/decrease by X (e.g., 'increase calories by 200' -> calorie_delta=200, 'reduce protein by 10g' -> protein_delta=-10). Leave absent fields null/0.",
        msg,
        ProfileParseResult,
        temperature=0.0,
    )

    updates: dict = {}
    for field in REQUIRED_PROFILE_FIELDS:
        val = getattr(parsed, field)
        if val is not None:
            updates[field] = val

    merged = {**user, **updates}
    missing = _missing_profile_fields(merged)
    was_onboarding = not user.get("profile_completed")

    # If still onboarding and fields are missing, save partial progress and ask for the rest
    if was_onboarding and missing:
        if updates:
            updated_user = update_user_settings(user["phone"], updates)
            state["user"] = updated_user
        labels = {
            "age": "age",
            "weight_kg": "weight (kg)",
            "height_cm": "height (cm)",
            "gender": "gender (male/female)",
            "activity_level": "lifestyle (normal, light, gym, athlete, or senior)",
            "goal": "goal (fat loss, muscle gain, maintain, stamina, or healthy aging)",
        }
        missing_str = ", ".join(labels[f] for f in missing)
        state["action_summary"] = "ONBOARDING_INCOMPLETE"
        state["specialist_notes"] = (
            f"Ask the user briefly and clearly for their remaining profile details: {missing_str}. "
            "Let them know you can calculate exact daily calories, protein, and water targets for normal users, gym-goers, athletes, and seniors."
        )
        return state

    # All required profile fields exist -> recalculate targets when profile info changed or onboarding just completed
    if (was_onboarding and not missing) or (
        updates and not missing
    ):
        targets = calculate_targets(
            age=int(merged["age"]),
            weight_kg=float(merged["weight_kg"]),
            height_cm=float(merged["height_cm"]),
            gender=str(merged["gender"]),
            activity_level=str(merged["activity_level"]),
            goal=str(merged["goal"]),
        )
        updates.update(targets)
        updates["profile_completed"] = True

    # Apply direct manual overrides if user asked for specific numbers
    if parsed.calorie_goal is not None:
        updates["calorie_goal"] = max(1200, min(6000, parsed.calorie_goal))
    if parsed.protein_goal is not None:
        updates["protein_goal"] = parsed.protein_goal
    if parsed.water_goal_ml is not None:
        updates["water_goal_ml"] = parsed.water_goal_ml

    # Apply relative adjustments (e.g. "+200 kcal", "-10g protein")
    base_cal = updates.get("calorie_goal", user.get("calorie_goal", 2200))
    base_pro = updates.get("protein_goal", user.get("protein_goal", 120))
    base_water = updates.get("water_goal_ml", user.get("water_goal_ml", 3000))

    if parsed.calorie_delta:
        updates["calorie_goal"] = max(1000, min(6000, int(base_cal) + parsed.calorie_delta))
    if parsed.protein_delta:
        updates["protein_goal"] = max(20, min(400, int(round(float(base_pro) + parsed.protein_delta))))
    if parsed.water_delta_ml:
        updates["water_goal_ml"] = max(500, min(8000, int(base_water) + parsed.water_delta_ml))

    if not updates:
        state["action_summary"] = "NO_PROFILE_CHANGES"
        state["specialist_notes"] = (
            "No specific profile or target change was found. Ask what they want to update "
            "(e.g., weight, goal, calories, protein, or water target)."
        )
        return state

    updated_user = update_user_settings(user["phone"], updates)
    state["user"] = updated_user
    state["action_summary"] = (
        f"Targets updated: {updated_user['calorie_goal']} kcal | "
        f"{updated_user['protein_goal']}g P | {updated_user['water_goal_ml']} ml water"
    )
    state["specialist_notes"] = (
        "Confirm the updated profile/targets cleanly. Mention that all dashboard graphs and coaching advice now use these new numbers."
    )
    return state


def nutrition_agent_node(state: FitState) -> FitState:
    user = state["user"]
    msg = state["message"]

    if state["intent"] == "water_log":
        parsed: WaterParseResult = chat_structured(
            "fit-fast",
            "Extract water intake in milliliters from the user's message. "
            "Standard conversions: 1 glass = 250ml, 1 cup = 200ml, 1 bottle = 1000ml, 1 litre = 1000ml.",
            msg,
            WaterParseResult,
            temperature=0.0,
        )
        log_water(user["id"], msg, parsed.water_ml)
        state["action_summary"] = f"Logged {parsed.water_ml} ml water."
        state["specialist_notes"] = parsed.note
        return state

    parsed_food: FoodParseResult = chat_structured(
        "fit-primary",
        "You are an accurate Indian & global nutrition calculator. Parse the user's meal into realistic macros.\n"
        "Use these standard Indian reference anchors (unless the user explicitly states different weights/brands):\n"
        "- 1 medium wheat roti (without ghee): ~80 kcal | 3g P | 16g C | 0.5g F\n"
        "- 1 tsp ghee/oil: ~45 kcal | 0g P | 0g C | 5g F (1 tbsp = ~120 kcal | 13.5g F)\n"
        "- 1 katori cooked dal (150g): ~130 kcal | 7g P | 18g C | 3g F\n"
        "- 1 katori cooked white rice (150g): ~195 kcal | 4g P | 43g C | 0.5g F\n"
        "- 1 medium idli: ~60 kcal | 2g P | 12g C | 0.2g F\n"
        "- 1 katori sambar (150g): ~110 kcal | 5g P | 16g C | 3g F\n"
        "- 1 plate cooked white rice with no weight given: assume 150g, ~195 kcal | 4g P | 43g C | 0.5g F, and state this in 'note'\n"
        "- 100g paneer: ~265 kcal | 18g P | 3g C | 20g F\n"
        "- 100g cooked chicken breast: ~165 kcal | 31g P | 0g C | 3.6g F\n"
        "- 1 whole boiled egg: ~70 kcal | 6g P | 0.5g C | 5g F (1 egg white: ~17 kcal | 3.6g P)\n"
        "- 1 medium aloo paratha (with light oil/ghee): ~260 kcal | 6g P | 35g C | 10g F\n"
        "- 1 cup milk tea/chai (with sugar): ~80 kcal | 2g P | 11g C | 3g F\n"
        "- 1 scoop whey protein (standard): ~120 kcal | 24g P | 3g C | 1.5g F\n"
        "- 250ml toned milk: ~150 kcal | 7.5g P | 12g C | 7.5g F\n\n"
        "RULES:\n"
        "- If the user gives explicit weights/measurements (e.g., '150g chicken', '200ml milk'), set estimated=False.\n"
        "- If portions are unmeasured/approximate (e.g., '2 roti aur dal'), set estimated=True and state the exact portion assumption in 'note'.\n"
        "- Avoid inflating hidden oil/ghee unless the dish is restaurant-style, fried, or explicitly mentions tadka/butter/ghee.\n"
        "- Sanity check: total calories must roughly match (4 * protein) + (4 * carbs) + (9 * fat).",
        msg,
        FoodParseResult,
        temperature=0.0,
    )
    log_food(
        user_id=user["id"],
        raw_text=parsed_food.summary or msg,
        estimated=parsed_food.estimated,
        calories=parsed_food.calories,
        protein=parsed_food.protein,
        carbs=parsed_food.carbs,
        fat=parsed_food.fat,
    )
    tag = "Estimated" if parsed_food.estimated else "Logged"
    state["action_summary"] = (
        f"{tag}: {parsed_food.summary} — "
        f"{parsed_food.calories} kcal | {parsed_food.protein}g P | "
        f"{parsed_food.carbs}g C | {parsed_food.fat}g F"
    )
    state["specialist_notes"] = parsed_food.note
    return state


def workout_agent_node(state: FitState) -> FitState:
    user = state["user"]
    msg = state["message"]
    pending = get_pending(user["id"])
    parsed = state.get("parsed_workout") or parse_workout(msg, pending)

    # Merge new details into the pending exercises
    items = {p["exercise"].lower(): dict(p) for p in pending}
    for entry in parsed.exercises:
        name = entry.exercise.strip()
        new_values = {k: v for k, v in entry.model_dump().items() if v is not None}
        new_values["exercise"] = name
        items.setdefault(name.lower(), {}).update(new_values)

    # A real exercise name replaces a vague placeholder such as "legs"
    vague = GENERIC_WORKOUT_TERMS | {""}
    if any(key not in vague for key in items):
        items = {k: v for k, v in items.items() if k not in vague}

    logged, waiting, questions = [], [], []
    for key, item in items.items():
        name = item.get("exercise", "")
        sets, reps, weight = item.get("sets"), item.get("reps"), item.get("weight_kg")

        if CARDIO_PATTERN.search(name):
            log_workout(user_id=user["id"], raw_text=name, exercise=name, sets=1, reps=1, weight_kg=0.0)
            logged.append(name)
            continue

        missing = []
        if key in vague:
            missing.append("exercise name")
        if not sets:
            missing.append("sets")
        if not reps:
            missing.append("reps")
        if weight is None:
            missing.append("weight (kg)")

        if missing:
            waiting.append(item)
            questions.append(f"{name or 'workout'}: {', '.join(missing)}")
            continue

        log_workout(user_id=user["id"], raw_text=msg, exercise=name, sets=sets, reps=reps, weight_kg=weight)
        weight_str = f"{weight}kg" if weight > 0 else "bodyweight"
        logged.append(f"{name} ({sets}x{reps} @ {weight_str})")

    mentioned = {e.exercise.strip().lower() for e in parsed.exercises}
    current = [q for q in questions if q.split(":")[0].strip().lower() in mentioned]
    if current or logged:
        questions = current  # older unfinished items stay pending silently

    if not items:
        questions.append("workout: exercise name, sets, reps, weight (kg)")
    PENDING_WORKOUTS[user["id"]] = (time.time(), waiting)

    summary = [f"Logged workout: {', '.join(logged)}"] if logged else []
    notes = ""
    if questions:
        summary.append("NOT_LOGGED_MISSING_DETAILS")
        notes = "Ask ONLY for these missing details: " + "; ".join(questions)
    state["action_summary"] = " | ".join(summary)
    state["specialist_notes"] = notes
    return state


def coach_and_guardrail_agent_node(state: FitState) -> FitState:
    user = state["user"]
    summary = get_today_summary(user["id"])
    totals = summary["totals"]

    rem_cal = max(0, int(user["calorie_goal"]) - int(totals["calories"]))
    rem_pro = round(max(0.0, float(user["protein_goal"]) - float(totals["protein"])), 1)
    rem_water = max(0, int(user["water_goal_ml"]) - int(totals["water_ml"]))

    action = state.get("action_summary", "None (Q&A)")
    if action == "NOT_LOGGED_MISSING_DETAILS":
        details = state.get("specialist_notes", "").replace("Ask ONLY for these missing details: ", "")
        state["reply"] = f"Nothing logged yet. Please share: {details}."
        return state
    sys_prompt = (
        "You are FitGuard AI, a crisp, professional health, strength & nutrition coach (max 4 short lines).\n"
        "- LANGUAGE: Always reply in clean English, even if the message is in Hindi or Hinglish.\n"
        "- Always write water amounts in ml (e.g. 1000 ml, never 1 L).\n"
        "- For food suggestions in an Indian context, use common Indian foods and number any list 1., 2., 3.\n"
        "- NEVER use technical jargon like 'NLP', 'NLP-estimated', 'AI estimate', or 'database'.\n"
        "- If ACTION TAKEN is 'ONBOARDING_INCOMPLETE', do NOT dump daily totals; just ask warmly and clearly for the missing profile details listed in NOTES.\n"
        "- If ACTION TAKEN contains 'NOT_LOGGED_MISSING_DETAILS', ask only for the details listed in NOTES, "
        "never for ones already given. Do not say those exercises are logged. Confirm any other logged items. "
        "If nothing was logged, do not dump daily totals.\n"
        "- If ACTION TAKEN starts with 'Targets updated:', confirm only the targets the user asked to change (all of them if profile details changed) and mention the dashboard updates automatically.\n"
        "- If an item or workout was logged, confirm it cleanly and show remaining kcal, protein, and water for today.\n"
        "- Tailor advice to the user's lifestyle/goal (normal, gym, athlete, or senior citizen).\n"
        "- SAFETY GUARDRAIL: Never recommend extreme starvation diets, unsafe heavy lifting with acute pain, "
        "or medical diagnoses. For injuries/pain, briefly advise consulting a physiotherapist/doctor. "
        "For sharp pain, say to stop that exercise now and get it checked before training it again; "
        "do not suggest lighter versions, and do not mention daily totals."
    )
    usr_prompt = (
        f"USER: {user['name']} (lifestyle: {user.get('activity_level') or 'unset'}, goal: {user.get('goal') or 'unset'})\n"
        f"TARGETS: {user['calorie_goal']} kcal, {user['protein_goal']}g protein, {user['water_goal_ml']}ml water\n"
        f"MESSAGE: {state['message']}\n"
        f"INTENT: {state['intent']}\n"
        f"ACTION TAKEN: {action}\n"
        f"NOTES: {state.get('specialist_notes', '')}\n"
        f"TODAY TOTALS: {totals['calories']} kcal, {totals['protein']}g protein, {totals['water_ml']}ml water\n"
        f"REMAINING: {rem_cal} kcal, {rem_pro}g protein, {rem_water}ml water"
    )

    reply = chat_text("fit-primary", sys_prompt, usr_prompt, temperature=0.3)
    state["reply"] = reply.strip()
    return state


def multi_log_node(state: FitState) -> FitState:
    summaries, notes = [], []
    for intent, text in state["parts"].items():
        node = workout_agent_node if intent == "workout_log" else nutrition_agent_node
        result = node({**state, "intent": intent, "message": text})
        summaries.append(result["action_summary"])
        notes.append(result["specialist_notes"] or "")
    state["action_summary"] = " | ".join(summaries)
    state["specialist_notes"] = " | ".join(notes)
    return state


def build_fit_graph():
    workflow = StateGraph(FitState)
    workflow.add_node("intent_router", intent_router_node)
    workflow.add_node("profile_agent", profile_agent_node)
    workflow.add_node("nutrition_agent", nutrition_agent_node)
    workflow.add_node("workout_agent", workout_agent_node)
    workflow.add_node("multi_log_agent", multi_log_node)
    workflow.add_node("coach_agent", coach_and_guardrail_agent_node)

    workflow.set_entry_point("intent_router")
    workflow.add_conditional_edges(
        "intent_router",
        route_by_intent,
        {
            "profile_agent": "profile_agent",
            "nutrition_agent": "nutrition_agent",
            "workout_agent": "workout_agent",
            "multi_log_agent": "multi_log_agent",
            "coach_agent": "coach_agent",
        },
    )
    workflow.add_edge("profile_agent", "coach_agent")
    workflow.add_edge("nutrition_agent", "coach_agent")
    workflow.add_edge("workout_agent", "coach_agent")
    workflow.add_edge("multi_log_agent", "coach_agent")
    workflow.add_edge("coach_agent", END)

    return workflow.compile()


fit_graph = build_fit_graph()