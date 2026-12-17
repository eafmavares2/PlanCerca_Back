import re
from datetime import date
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

EMAIL_PATTERN = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
USERNAME_PATTERN = re.compile(r'^[a-z0-9_.]{3,30}$')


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


# --- Perfil y medidas corporales ---
SexType = Literal['male', 'female', 'other']
ActivityLevel = Literal['sedentary', 'light', 'moderate', 'active', 'athlete']
FitnessGoal = Literal['lose_fat', 'maintain', 'gain_muscle', 'endurance']
WeightUnit = Literal['kg', 'lb']


class ProfileUpdateSchema(_BaseSchema):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    username: str | None = Field(default=None, max_length=30)
    bio: str | None = Field(default=None, max_length=200)
    birth_date: date | None = None
    sex: SexType | None = None
    height_cm: float | None = Field(default=None, ge=80, le=250)
    target_weight_kg: float | None = Field(default=None, ge=25, le=350)
    activity_level: ActivityLevel | None = None
    goal: FitnessGoal | None = None
    weight_unit: WeightUnit | None = None
    daily_step_goal: int | None = Field(default=None, ge=1000, le=100000)
    daily_water_goal_ml: int | None = Field(default=None, ge=500, le=15000)
    daily_active_minutes_goal: int | None = Field(default=None, ge=5, le=480)

    @field_validator(
        'full_name',
        'username',
        'bio',
        'birth_date',
        'sex',
        'height_cm',
        'target_weight_kg',
        mode='before',
    )
    @classmethod
    def vacio_a_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator('username')
    @classmethod
    def validar_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.lower()
        if not USERNAME_PATTERN.match(clean):
            raise ValueError('Usa entre 3 y 30 caracteres (letras, números, _ o .)')
        return clean

    @field_validator('birth_date')
    @classmethod
    def validar_birth_date(cls, value: date | None) -> date | None:
        if value is None:
            return None
        if value > date.today() or value < date(1900, 1, 1):
            raise ValueError('Fecha de nacimiento fuera de rango')
        return value
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    username: str | None = Field(default=None, max_length=30)
    bio: str | None = Field(default=None, max_length=200)
    birth_date: date | None = None
    sex: SexType | None = None
    height_cm: float | None = Field(default=None, ge=80, le=250)
    target_weight_kg: float | None = Field(default=None, ge=25, le=350)
    activity_level: ActivityLevel | None = None
    goal: FitnessGoal | None = None
    weight_unit: WeightUnit | None = None

    @field_validator(
        'full_name',
        'username',
        'bio',
        'birth_date',
        'sex',
        'height_cm',
        'target_weight_kg',
        mode='before',
    )
    @classmethod
    def vacio_a_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator('username')
    @classmethod
    def validar_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.lower()
        if not USERNAME_PATTERN.match(clean):
            raise ValueError('Usa entre 3 y 30 caracteres (letras, números, _ o .)')
        return clean

    @field_validator('birth_date')
    @classmethod
    def validar_birth_date(cls, value: date | None) -> date | None:
        if value is None:
            return None
        if value > date.today() or value < date(1900, 1, 1):
            raise ValueError('Fecha de nacimiento fuera de rango')
        return value


class BodyMeasurementCreate(_BaseSchema):
    weight_kg: float = Field(ge=20, le=400)
    body_fat_pct: float | None = Field(default=None, ge=2, le=70)
    muscle_mass_kg: float | None = Field(default=None, ge=10, le=200)
    chest_cm: float | None = Field(default=None, ge=30, le=250)
    waist_cm: float | None = Field(default=None, ge=30, le=250)
    hip_cm: float | None = Field(default=None, ge=30, le=250)
    arm_cm: float | None = Field(default=None, ge=10, le=100)
    thigh_cm: float | None = Field(default=None, ge=20, le=150)
    calf_cm: float | None = Field(default=None, ge=15, le=80)
    neck_cm: float | None = Field(default=None, ge=15, le=80)
    notes: str = Field(default='', max_length=300)

    @field_validator(
        'body_fat_pct',
        'muscle_mass_kg',
        'chest_cm',
        'waist_cm',
        'hip_cm',
        'arm_cm',
        'thigh_cm',
        'calf_cm',
        'neck_cm',
        mode='before',
    )
    @classmethod
    def vacio_a_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value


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