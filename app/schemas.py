import re
from datetime import date
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

EMAIL_PATTERN = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


class _BaseSchema(BaseModel):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)


# --- Autenticación ---
class RegisterSchema(_BaseSchema):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator('email')
    @classmethod
    def validar_email(cls, value: str) -> str:
        clean = value.lower()
        if not EMAIL_PATTERN.match(clean):
            raise ValueError('Correo electrónico inválido')
        return clean


class LoginSchema(_BaseSchema):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator('email')
    @classmethod
    def validar_email(cls, value: str) -> str:
        clean = value.lower()
        if not EMAIL_PATTERN.match(clean):
            raise ValueError('Correo electrónico inválido')
        return clean


class RefreshSchema(_BaseSchema):
    refresh_token: str = Field(min_length=10)


# --- Tablas de registros ---
class StrengthRoutineCreate(_BaseSchema):
    name: str = Field(min_length=1, max_length=120)
    exercises: list[dict[str, Any]] = Field(min_length=1)


class StrengthRoutineUpdate(_BaseSchema):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    exercises: list[dict[str, Any]] | None = Field(default=None, min_length=1)


class StrengthWorkoutCreate(_BaseSchema):
    routine_id: str | int | None = None
    routine_name: str = Field(min_length=1, max_length=120)
    duration_seconds: int = Field(ge=0, le=86400)
    total_volume_kg: float = Field(ge=0)
    completed_sets: int = Field(ge=0, le=500)
    exercises_log: list[dict[str, Any]] = Field(default_factory=list)


class StrengthWorkoutUpdate(_BaseSchema):
    routine_id: str | int | None = None
    routine_name: str | None = Field(default=None, min_length=1, max_length=120)
    duration_seconds: int | None = Field(default=None, ge=0, le=86400)
    total_volume_kg: float | None = Field(default=None, ge=0)
    completed_sets: int | None = Field(default=None, ge=0, le=500)
    exercises_log: list[dict[str, Any]] | None = None


class CardioRecordCreate(_BaseSchema):
    activity_name: str = Field(min_length=1, max_length=120)
    duration_min: int = Field(gt=0, le=1440)
    distance_km: float = Field(ge=0, le=500)
    calories: int = Field(ge=0, le=20000)
    intensity: Literal['Baja', 'Media', 'Alta']
    notes: str = Field(default='', max_length=500)


class CardioRecordUpdate(_BaseSchema):
    activity_name: str | None = Field(default=None, min_length=1, max_length=120)
    duration_min: int | None = Field(default=None, gt=0, le=1440)
    distance_km: float | None = Field(default=None, ge=0, le=500)
    calories: int | None = Field(default=None, ge=0, le=20000)
    intensity: Literal['Baja', 'Media', 'Alta'] | None = None
    notes: str | None = Field(default=None, max_length=500)


MealTime = Literal['Desayuno', 'Almuerzo', 'Cena', 'Snack', 'Hidratación']


class NutritionHydrationCreate(_BaseSchema):
    entry_type: Literal['nutrition', 'hydration']
    title: str = Field(min_length=1, max_length=160)
    meal_time: MealTime
    water_ml: int = Field(default=0, ge=0, le=20000)
    calories: int = Field(default=0, ge=0, le=20000)
    protein_g: float = Field(default=0, ge=0, le=1000)
    notes: str = Field(default='', max_length=500)


class NutritionHydrationUpdate(_BaseSchema):
    entry_type: Literal['nutrition', 'hydration'] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=160)
    meal_time: MealTime | None = None
    water_ml: int | None = Field(default=None, ge=0, le=20000)
    calories: int | None = Field(default=None, ge=0, le=20000)
    protein_g: float | None = Field(default=None, ge=0, le=1000)
    notes: str | None = Field(default=None, max_length=500)


class DailyStepLogCreate(_BaseSchema):
    step_date: date
    steps: int = Field(ge=0, le=500000)
    goal: int = Field(default=8000, gt=0, le=500000)


class DailyStepLogUpdate(_BaseSchema):
    step_date: date | None = None
    steps: int | None = Field(default=None, ge=0, le=500000)
    goal: int | None = Field(default=None, gt=0, le=500000)


RECORD_SCHEMAS: dict[str, tuple[type[_BaseSchema], type[_BaseSchema]]] = {
    'strength_routines': (StrengthRoutineCreate, StrengthRoutineUpdate),
    'strength_workouts': (StrengthWorkoutCreate, StrengthWorkoutUpdate),
    'cardio_records': (CardioRecordCreate, CardioRecordUpdate),
    'nutrition_hydration_records': (NutritionHydrationCreate, NutritionHydrationUpdate),
    'daily_step_logs': (DailyStepLogCreate, DailyStepLogUpdate),
}


def format_validation_error(error: ValidationError) -> str:
    first = error.errors()[0] if error.errors() else None
    if not first:
        return 'Datos inválidos'
    field = '.'.join(str(part) for part in first.get('loc', ()))
    msg = first.get('msg', 'valor inválido')
    return f'Campo "{field}": {msg}' if field else msg
