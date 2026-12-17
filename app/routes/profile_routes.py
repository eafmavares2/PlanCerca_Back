import time
import httpx
from app.config import Config
from datetime import date, datetime, timezone
from uuid import UUID
from flask import Blueprint, current_app, jsonify, request
from pydantic import ValidationError
from app.schemas import (
    BodyMeasurementCreate,
    ProfileUpdateSchema,
    format_validation_error,
)
from app.supabase_client import conectar_supabase

profile_bp = Blueprint('profile', __name__, url_prefix='/api/profile')

ACTIVITY_MULTIPLIERS = {
    'sedentary': 1.2,
    'light': 1.375,
    'moderate': 1.55,
    'active': 1.725,
    'athlete': 1.9,
}


def _get_authenticated_context():
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None, None, (jsonify({'success': False, 'message': 'No autorizado'}), 401)

    token = auth_header.split(' ', 1)[1].strip()
    if not token:
        return None, None, (jsonify({'success': False, 'message': 'Token inválido'}), 401)

    try:
        supabase = conectar_supabase()
        user_response = supabase.auth.get_user(token)
        user = getattr(user_response, 'user', None)
        if not user:
            return None, None, (jsonify({'success': False, 'message': 'Sesión inválida o expirada'}), 401)

        # Inyecta el JWT en este cliente aislado para que auth.uid() aplique en RLS.
        supabase.postgrest.auth(token)
        return supabase, user, None
    except Exception:
        current_app.logger.warning('Error al validar token en profile_routes', exc_info=True)
        return None, None, (jsonify({'success': False, 'message': 'Sesión inválida o expirada'}), 401)


def _to_float(value):
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _calculate_age(birth_date_str: str | None) -> int | None:
    if not birth_date_str:
        return None
    try:
        born = date.fromisoformat(str(birth_date_str)[:10])
    except ValueError:
        return None
    today = date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def _compute_metrics(profile: dict, latest: dict | None, previous: dict | None) -> dict:
    weight_kg = _to_float(latest.get('weight_kg')) if latest else None
    prev_weight_kg = _to_float(previous.get('weight_kg')) if previous else None
    height_cm = _to_float(profile.get('height_cm'))
    target_weight_kg = _to_float(profile.get('target_weight_kg'))
    age = _calculate_age(profile.get('birth_date'))

    bmi = None
    if weight_kg and height_cm and height_cm > 0:
        height_m = height_cm / 100.0
        value = round(weight_kg / (height_m * height_m), 1)
        if value < 18.5:
            label = 'Bajo peso'
        elif value < 25:
            label = 'Normal'
        elif value < 30:
            label = 'Sobrepeso'
        else:
            label = 'Obesidad'
        bmi = {'value': value, 'label': label}

    weight_delta_kg = None
    if weight_kg is not None and prev_weight_kg is not None:
        weight_delta_kg = round(weight_kg - prev_weight_kg, 2)

    distance_to_goal_kg = None
    if weight_kg is not None and target_weight_kg is not None:
        distance_to_goal_kg = round(weight_kg - target_weight_kg, 2)

    bmr = None
    tdee = None
    sex = profile.get('sex')
    if weight_kg and height_cm and age is not None and sex in ('male', 'female'):
        offset = 5 if sex == 'male' else -161
        bmr_val = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) + offset
        bmr = round(bmr_val)
        multiplier = ACTIVITY_MULTIPLIERS.get(profile.get('activity_level') or 'moderate', 1.55)
        tdee = round(bmr_val * multiplier)

    return {
        'age': age,
        'bmi': bmi,
        'weight_delta_kg': weight_delta_kg,
        'distance_to_goal_kg': distance_to_goal_kg,
        'bmr': bmr,
        'tdee': tdee,
    }

NOT_NULL_PROFILE_FIELDS = {
    'activity_level',
    'goal',
    'weight_unit',
    'daily_step_goal',
    'daily_water_goal_ml',
    'daily_active_minutes_goal',
}

def _default_profile(user) -> dict:
    meta = getattr(user, 'user_metadata', None) or {}
    fallback_name = meta.get('full_name') or (user.email.split('@')[0] if user.email else None)
    return {
        'id': str(user.id),
        'full_name': fallback_name,
        'username': None,
        'bio': None,
        'birth_date': None,
        'sex': None,
        'height_cm': None,
        'target_weight_kg': None,
        'activity_level': 'moderate',
        'goal': 'maintain',
        'weight_unit': 'kg',
        'daily_step_goal': 8000,
        'daily_water_goal_ml': 2500,
        'daily_active_minutes_goal': 45,
        'updated_at': None,
        'avatar_url': None,
    }


@profile_bp.route('', methods=['GET'])
def get_profile():
    supabase, user, err = _get_authenticated_context()
    if err:
        return err

    user_id = str(user.id)
    meta = getattr(user, 'user_metadata', None) or {}

    prof_res = supabase.table('profiles').select('*').eq('id', user_id).limit(1).execute()
    profile = prof_res.data[0] if prof_res.data else _default_profile(user)
    if not profile.get('full_name'):
        profile['full_name'] = meta.get('full_name') or (
            user.email.split('@')[0] if user.email else None
        )

    meas_res = (
        supabase.table('body_measurements')
        .select('*')
        .eq('user_id', user_id)
        .order('recorded_at', desc=True)
        .limit(2)
        .execute()
    )
    rows = meas_res.data or []
    latest = rows[0] if len(rows) >= 1 else None
    previous = rows[1] if len(rows) >= 2 else None

    return jsonify({
        'success': True,
        'data': {
            'email': user.email,
            'profile': profile,
            'latest_measurement': latest,
            'metrics': _compute_metrics(profile, latest, previous),
        },
    }), 200


@profile_bp.route('', methods=['PUT'])
def update_profile():
    supabase, user, err = _get_authenticated_context()
    if err:
        return err

    raw_data = request.get_json(silent=True) or {}
    try:
        validated = ProfileUpdateSchema.model_validate(raw_data)
    except ValidationError as error:
        return jsonify({
            'success': False,
            'message': format_validation_error(error),
        }), 400

    payload = {
        k: v
        for k, v in validated.model_dump(exclude_unset=True, mode='json').items()
        if not (k in NOT_NULL_PROFILE_FIELDS and v is None)
    }
    payload['id'] = str(user.id)
    payload['updated_at'] = datetime.now(timezone.utc).isoformat()

    try:
        res = supabase.table('profiles').upsert(payload, on_conflict='id').execute()
        saved = res.data[0] if res.data else payload
        return jsonify({
            'success': True,
            'message': 'Perfil actualizado',
            'data': saved,
        }), 200
    except Exception as exc:
        err_text = str(exc)
        if '23505' in err_text or 'profiles_username_key' in err_text:
            return jsonify({
                'success': False,
                'message': 'Ese nombre de usuario ya está en uso',
            }), 409
        current_app.logger.exception('Error al actualizar perfil: %s', exc)
        return jsonify({
            'success': False,
            'message': 'No se pudo actualizar el perfil',
        }), 500


@profile_bp.route('/measurements', methods=['GET'])
def list_measurements():
    supabase, user, err = _get_authenticated_context()
    if err:
        return err

    raw_limit = request.args.get('limit', default=30, type=int)
    limit = min(max(raw_limit if raw_limit is not None else 30, 1), 100)

    res = (
        supabase.table('body_measurements')
        .select('*')
        .eq('user_id', str(user.id))
        .order('recorded_at', desc=True)
        .limit(limit)
        .execute()
    )
    return jsonify({
        'success': True,
        'data': res.data or [],
    }), 200


@profile_bp.route('/measurements', methods=['POST'])
def create_measurement():
    supabase, user, err = _get_authenticated_context()
    if err:
        return err

    raw_data = request.get_json(silent=True) or {}
    try:
        validated = BodyMeasurementCreate.model_validate(raw_data)
    except ValidationError as error:
        return jsonify({
            'success': False,
            'message': format_validation_error(error),
        }), 400

    dumped = validated.model_dump(mode='json')
    payload = {k: v for k, v in dumped.items() if v is not None}
    payload['user_id'] = str(user.id)

    try:
        res = supabase.table('body_measurements').insert(payload).execute()
        created = res.data[0] if res.data else payload
        return jsonify({
            'success': True,
            'message': 'Medición registrada',
            'data': created,
        }), 201
    except Exception as exc:
        current_app.logger.exception('Error al registrar medición: %s', exc)
        return jsonify({
            'success': False,
            'message': 'No se pudo guardar la medición',
        }), 500


@profile_bp.route('/measurements/<measurement_id>', methods=['DELETE'])
def delete_measurement(measurement_id: str):
    supabase, user, err = _get_authenticated_context()
    if err:
        return err

    try:
        UUID(measurement_id)
    except ValueError:
        return jsonify({'success': False, 'message': 'Identificador inválido'}), 400

    res = (
        supabase.table('body_measurements')
        .delete()
        .eq('id', measurement_id)
        .eq('user_id', str(user.id))
        .execute()
    )
    if not res.data:
        return jsonify({'success': False, 'message': 'Medición no encontrada'}), 404

    return jsonify({
        'success': True,
        'message': 'Medición eliminada',
    }), 200

AVATAR_BUCKET = 'avatars'
MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 5 MB


def _get_bearer_token() -> str | None:
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None
    token = auth_header.split(' ', 1)[1].strip()
    return token or None


def _detect_image_type(data: bytes) -> tuple[str, str] | None:
    """Valida el tipo real por firma de bytes (magic bytes), no solo por extensión."""
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg', 'jpg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png', 'png'
    if len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp', 'webp'
    return None


def _storage_object_url(object_path: str) -> str:
    base = Config.SUPABASE_URL.rstrip('/')
    return f'{base}/storage/v1/object/{AVATAR_BUCKET}/{object_path}'


def _storage_public_url(object_path: str) -> str:
    base = Config.SUPABASE_URL.rstrip('/')
    return f'{base}/storage/v1/object/public/{AVATAR_BUCKET}/{object_path}'


def _extract_owned_avatar_path(avatar_url: str | None, user_id: str) -> str | None:
    if not avatar_url:
        return None
    prefix = f"{Config.SUPABASE_URL.rstrip('/')}/storage/v1/object/public/{AVATAR_BUCKET}/"
    if not avatar_url.startswith(prefix):
        return None
    path = avatar_url[len(prefix):].split('?', 1)[0]
    if not path.startswith(f'{user_id}/') or '..' in path:
        return None
    return path


def _storage_headers(token: str, content_type: str | None = None, upsert: bool = False) -> dict:
    headers = {
        'apikey': Config.SUPABASE_KEY,
        'Authorization': f'Bearer {token}',
    }
    if content_type:
        headers['Content-Type'] = content_type
    if upsert:
        headers['x-upsert'] = 'true'
    return headers


def _delete_avatar_from_storage(object_path: str, token: str) -> None:
    try:
        httpx.delete(
            _storage_object_url(object_path),
            headers=_storage_headers(token),
            timeout=15.0,
        )
    except Exception:
        current_app.logger.warning('No se pudo eliminar avatar anterior: %s', object_path, exc_info=True)


@profile_bp.route('/avatar', methods=['POST'])
def upload_avatar():
    supabase, user, err = _get_authenticated_context()
    if err:
        return err

    token = _get_bearer_token()
    if not token:
        return jsonify({'success': False, 'message': 'No autorizado'}), 401

    file = request.files.get('avatar')
    if not file or not file.filename:
        return jsonify({'success': False, 'message': 'Selecciona una imagen para subir'}), 400

    file_bytes = file.read(MAX_AVATAR_BYTES + 1)
    if not file_bytes:
        return jsonify({'success': False, 'message': 'El archivo está vacío'}), 400
    if len(file_bytes) > MAX_AVATAR_BYTES:
        return jsonify({'success': False, 'message': 'La imagen no debe superar los 5 MB'}), 413

    detected = _detect_image_type(file_bytes)
    if not detected:
        return jsonify({
            'success': False,
            'message': 'Formato no válido. Usa una imagen JPG, PNG o WebP.',
        }), 400

    content_type, ext = detected
    user_id = str(user.id)

    prev_res = supabase.table('profiles').select('avatar_url').eq('id', user_id).limit(1).execute()
    old_avatar_url = prev_res.data[0].get('avatar_url') if prev_res.data else None
    old_path = _extract_owned_avatar_path(old_avatar_url, user_id)

    new_path = f'{user_id}/avatar_{int(time.time() * 1000)}.{ext}'
    try:
        upload_res = httpx.post(
            _storage_object_url(new_path),
            content=file_bytes,
            headers=_storage_headers(token, content_type=content_type, upsert=True),
            timeout=20.0,
        )
    except httpx.HTTPError:
        current_app.logger.exception('Error de red al subir avatar a Supabase Storage')
        return jsonify({'success': False, 'message': 'No se pudo conectar con Storage'}), 502

    if upload_res.status_code not in (200, 201):
        current_app.logger.warning(
            'Supabase Storage rechazó el avatar (%s): %s',
            upload_res.status_code,
            upload_res.text,
        )
        return jsonify({'success': False, 'message': 'No se pudo subir la imagen al servidor'}), 500

    public_url = _storage_public_url(new_path)
    try:
        supabase.table('profiles').upsert(
            {
                'id': user_id,
                'avatar_url': public_url,
                'updated_at': datetime.now(timezone.utc).isoformat(),
            },
            on_conflict='id',
        ).execute()
    except Exception:
        _delete_avatar_from_storage(new_path, token)
        current_app.logger.exception('Error al guardar avatar_url en profiles')
        return jsonify({'success': False, 'message': 'No se pudo guardar la foto en el perfil'}), 500

    if old_path and old_path != new_path:
        _delete_avatar_from_storage(old_path, token)

    return jsonify({
        'success': True,
        'message': 'Foto de perfil actualizada',
        'data': {'avatar_url': public_url},
    }), 200


@profile_bp.route('/avatar', methods=['DELETE'])
def delete_avatar():
    supabase, user, err = _get_authenticated_context()
    if err:
        return err

    token = _get_bearer_token()
    if not token:
        return jsonify({'success': False, 'message': 'No autorizado'}), 401

    user_id = str(user.id)
    prev_res = supabase.table('profiles').select('avatar_url').eq('id', user_id).limit(1).execute()
    old_avatar_url = prev_res.data[0].get('avatar_url') if prev_res.data else None
    old_path = _extract_owned_avatar_path(old_avatar_url, user_id)

    try:
        supabase.table('profiles').upsert(
            {
                'id': user_id,
                'avatar_url': None,
                'updated_at': datetime.now(timezone.utc).isoformat(),
            },
            on_conflict='id',
        ).execute()
    except Exception:
        current_app.logger.exception('Error al quitar avatar_url en profiles')
        return jsonify({'success': False, 'message': 'No se pudo eliminar la foto de perfil'}), 500

    if old_path:
        _delete_avatar_from_storage(old_path, token)

    return jsonify({
        'success': True,
        'message': 'Foto de perfil eliminada',
        'data': {'avatar_url': None},
    }), 200