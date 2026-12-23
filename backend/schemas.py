from typing import Literal
from pydantic import BaseModel, Field


class IntentClassification(BaseModel):
    intent: Literal[
        "food_log", "water_log", "workout_log", "fitness_qa", "update_goals"
    ] = Field(
        description="Classify the user's message into one primary intent."
    )
    confidence: float = Field(ge=0.0, le=1.0, default=0.9)


class FoodParseResult(BaseModel):
    summary: str = Field(description="Short clean description of the meal/food item.")
    estimated: bool = Field(
        description="True if quantity was unmeasured/approximate (e.g. '2 roti'), False if explicitly weighed/measured (e.g. '150g paneer')."
    )
    calories: int = Field(ge=0, description="Total estimated calories (kcal).")
    protein: float = Field(ge=0.0, description="Protein in grams.")
    carbs: float = Field(ge=0.0, description="Carbohydrates in grams.")
    fat: float = Field(ge=0.0, description="Fat in grams.")
    note: str = Field(
        default="",
        description="Brief note on portion assumption if estimated=True.",
    )


class WaterParseResult(BaseModel):
    water_ml: int = Field(
        ge=0,
        description="Water amount in milliliters (e.g. 1 glass = 250ml, 1 bottle = 1000ml).",
    )
    note: str = Field(default="")


class WorkoutParseResult(BaseModel):
    exercise: str = Field(description="Standardized exercise name.")
    sets: int = Field(ge=0, default=0)
    reps: int = Field(ge=0, default=0)
    weight_kg: float = Field(ge=0.0, default=0.0)
    note: str = Field(default="")


class ProfileParseResult(BaseModel):
    age: int | None = Field(default=None, ge=10, le=120)
    weight_kg: float | None = Field(default=None, ge=20.0, le=300.0)
    height_cm: float | None = Field(default=None, ge=100.0, le=250.0)
    gender: Literal["male", "female"] | None = None
    activity_level: Literal[
        "sedentary", "light", "moderate", "athlete", "senior"
    ] | None = None
    goal: Literal[
        "fat_loss", "maintain", "muscle_gain", "stamina", "healthy_aging"
    ] | None = None
    # Direct manual overrides when user asks e.g. "set protein to 140g"
    calorie_goal: int | None = Field(default=None, ge=1000, le=6000)
    protein_goal: int | None = Field(default=None, ge=20, le=400)
    water_goal_ml: int | None = Field(default=None, ge=500, le=8000)
    # Relative adjustments when user asks e.g. "increase calories by 200"
    calorie_delta: int = Field(default=0)
    protein_delta: int = Field(default=0)
    water_delta_ml: int = Field(default=0)


class UserSettingsUpdate(BaseModel):
    name: str | None = None
    calorie_goal: int | None = Field(default=None, ge=1000, le=6000)
    protein_goal: int | None = Field(default=None, ge=20, le=400)
    water_goal_ml: int | None = Field(default=None, ge=500, le=8000)
    water_reminders_enabled: bool | None = None
    food_reminders_enabled: bool | None = None
    age: int | None = Field(default=None, ge=10, le=120)
    weight_kg: float | None = Field(default=None, ge=20.0, le=300.0)
    height_cm: float | None = Field(default=None, ge=100.0, le=250.0)
    gender: str | None = None
    activity_level: str | None = None
    goal: str | None = None
    profile_completed: bool | None = None