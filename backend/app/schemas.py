from pydantic import BaseModel
from typing import List

class ProfileCreate(BaseModel):
    age: int
    height_cm: float
    weight_kg: float
    gender: str
    race: str = "other_race"
    goal: str
    has_diabetes: bool = False
    allergies: List[str] = []  # <-- НОВОЕ ПОЛЕ

class RationResponse(BaseModel):
    ration_id: int
    target_calories: float
    target_proteins: float
    target_fats: float
    target_carbs: float
    diet_type: str
    products: list
    recipes: list