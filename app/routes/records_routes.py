from datetime import date, datetime, timezone
from flask import Blueprint, current_app, jsonify, request
from postgrest.exceptions import APIError
from pydantic import ValidationError

from app.schemas import RECORD_SCHEMAS, format_validation_error
from app.supabase_client import conectar_supabase

records_bp = Blueprint('records', __name__, url_prefix='/api/records')

DEFAULT_LIMIT = 200
MAX_LIMIT = 500


def _error_response(message: str, status_code: int):
    return jsonify({'success': False, 'message': message}), status_code


def _handle_postgrest_error(error: APIError, context: str, fallback_message: str):
    code = getattr(error, 'code', '') or ''
    current_app.logger.warning('PostgREST error en %s (%s): %s', context, code, error)

    if code == '22P02':
        return _error_response('Identificador o formato de dato inválido', 400)
    if code == '23505':
        return _error_response('Ya existe un registro con esos datos', 409)
    if code == '23503':
        return _error_response('Referencia inválida a otro registro', 400)
    if code == '42501':
        return _error_response('No tienes permisos para realizar esta acción', 403)
    if code == '42P10':
        return _error_response(
            'Falta la restricción UNIQUE (user_id, step_date) en daily_step_logs',
            500,
        )

    return _error_response(fallback_message, 500)


def _parse_pagination():
    raw_limit = request.args.get('limit')
    raw_offset = request.args.get('offset')

    limit = DEFAULT_LIMIT
    offset = 0

    if raw_limit is not None:
        try:
            limit = int(raw_limit)
        except ValueError:
            return None, None, _error_response('El parámetro limit debe ser numérico', 400)
        if limit < 1 or limit > MAX_LIMIT:
            return None, None, _error_response(f'limit debe estar entre 1 y {MAX_LIMIT}', 400)

    if raw_offset is not None:
        try:
            offset = int(raw_offset)
        except ValueError:
            return None, None, _error_response('El parámetro offset debe ser numérico', 400)
        if offset < 0:
            return None, None, _error_response('offset no puede ser negativo', 400)

    return limit, offset, None


def obtener_cliente_autenticado():
    authorization = request.headers.get('Authorization', '')
    if not authorization.startswith('Bearer '):
        return None, None, _error_response('Token de autenticación requerido', 401)

    token = authorization.split(' ', 1)[1].strip()
    if not token:
        return None, None, _error_response('Token inválido', 401)

    try:
        supabase = conectar_supabase()
        respuesta_usuario = supabase.auth.get_user(token)
        usuario = getattr(respuesta_usuario, 'user', None)

        if not usuario:
            return None, None, _error_response('Sesión inválida o expirada', 401)

        supabase.postgrest.auth(token)
        return supabase, usuario.id, None

    except Exception as error:
        current_app.logger.warning('Error autenticando token: %s', repr(error))
        return None, None, _error_response('Sesión inválida o expirada', 401)


@records_bp.route('/dashboard', methods=['GET'])
def obtener_dashboard():
    """
    Carga inicial consolidada en una sola validación de token contra Supabase Auth.
    Acepta ?date=YYYY-MM-DD (fecha local del cliente) para devolver daily_step_log.
    """
    raw_date = request.args.get('date')
    if raw_date:
        try:
            target_date = date.fromisoformat(raw_date).isoformat()
        except ValueError:
            return _error_response('El parámetro date debe tener formato YYYY-MM-DD', 400)
    else:
        target_date = datetime.now(timezone.utc).date().isoformat()

    supabase, user_id, error = obtener_cliente_autenticado()
    if error:
        return error

    try:
        routines_res = (
            supabase.table('strength_routines')
            .select('*')
            .eq('user_id', user_id)
            .order('created_at', desc=True)
            .limit(DEFAULT_LIMIT)
            .execute()
        )
        workouts_res = (
            supabase.table('strength_workouts')
            .select('*')
            .eq('user_id', user_id)
            .order('created_at', desc=True)
            .limit(DEFAULT_LIMIT)
            .execute()
        )
        cardio_res = (
            supabase.table('cardio_records')
            .select('*')
            .eq('user_id', user_id)
            .order('created_at', desc=True)
            .limit(DEFAULT_LIMIT)
            .execute()
        )
        wellness_res = (
            supabase.table('nutrition_hydration_records')
            .select('*')
            .eq('user_id', user_id)
            .order('created_at', desc=True)
            .limit(300)
            .execute()
        )
        step_res = (
            supabase.table('daily_step_logs')
            .select('*')
            .eq('user_id', user_id)
            .eq('step_date', target_date)
            .limit(1)
            .execute()
        )

        return jsonify({
            'success': True,
            'data': {
                'strength_routines': routines_res.data or [],
                'strength_workouts': workouts_res.data or [],
                'cardio_records': cardio_res.data or [],
                'nutrition_hydration_records': wellness_res.data or [],
                'daily_step_log': step_res.data[0] if step_res.data else None,
            },
        }), 200

    except APIError as api_error:
        return _handle_postgrest_error(
            api_error,
            'dashboard',
            'No se pudo cargar el resumen inicial',
        )
    except Exception as unexpected:
        current_app.logger.exception('Error en dashboard: %s', unexpected)
        return _error_response('No se pudo cargar el resumen inicial', 500)


@records_bp.route('/<tabla>', methods=['GET'])
def listar_registros(tabla):
    if tabla not in RECORD_SCHEMAS:
        return _error_response('Tabla no permitida', 404)

    limit, offset, pagination_error = _parse_pagination()
    if pagination_error:
        return pagination_error

    raw_date = request.args.get('date')
    raw_from = request.args.get('from')
    raw_to = request.args.get('to')

    if raw_date:
        try:
            date.fromisoformat(raw_date)
        except ValueError:
            return _error_response('El parámetro date debe tener formato YYYY-MM-DD', 400)

    supabase, user_id, error = obtener_cliente_autenticado()
    if error:
        return error

    try:
        consulta = supabase.table(tabla).select('*').eq('user_id', user_id)

        if tabla == 'daily_step_logs':
            if raw_date:
                consulta = consulta.eq('step_date', raw_date)
            consulta = consulta.order('step_date', desc=True)
        else:
            if raw_from:
                consulta = consulta.gte('created_at', raw_from)
            if raw_to:
                consulta = consulta.lt('created_at', raw_to)
            consulta = consulta.order('created_at', desc=True)

        consulta = consulta.range(offset, offset + limit - 1)
        respuesta = consulta.execute()

        return jsonify({
            'success': True,
            'data': respuesta.data or [],
        }), 200

    except APIError as api_error:
        return _handle_postgrest_error(
            api_error,
            f'GET {tabla}',
            'No se pudieron obtener los registros',
        )
    except Exception as unexpected:
        current_app.logger.exception('Error listando %s: %s', tabla, unexpected)
        return _error_response('No se pudieron obtener los registros', 500)


@records_bp.route('/<tabla>', methods=['POST'])
def crear_registro(tabla):
    if tabla not in RECORD_SCHEMAS:
        return _error_response('Tabla no permitida', 404)

    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return _error_response('El cuerpo de la petición debe ser un objeto JSON', 400)

    create_schema, _ = RECORD_SCHEMAS[tabla]
    try:
        modelo = create_schema.model_validate(datos)
    except ValidationError as validation_error:
        return _error_response(format_validation_error(validation_error), 400)

    supabase, user_id, error = obtener_cliente_autenticado()
    if error:
        return error

    datos_validados = modelo.model_dump(mode='json')
    datos_validados['user_id'] = user_id

    try:
        if tabla == 'daily_step_logs':
            respuesta = (
                supabase.table(tabla)
                .upsert(datos_validados, on_conflict='user_id,step_date')
                .execute()
            )
            registro = respuesta.data[0] if respuesta.data else None
            return jsonify({
                'success': True,
                'message': 'Pasos sincronizados correctamente',
                'data': registro,
            }), 200

        respuesta = supabase.table(tabla).insert(datos_validados).execute()
        registro = respuesta.data[0] if respuesta.data else None

        return jsonify({
            'success': True,
            'message': 'Registro creado correctamente',
            'data': registro,
        }), 201

    except APIError as api_error:
        return _handle_postgrest_error(
            api_error,
            f'POST {tabla}',
            'No se pudo crear el registro',
        )
    except Exception as unexpected:
        current_app.logger.exception('Error creando registro en %s: %s', tabla, unexpected)
        return _error_response('No se pudo crear el registro', 500)


@records_bp.route('/<tabla>/<record_id>', methods=['PUT'])
def actualizar_registro(tabla, record_id):
    if tabla not in RECORD_SCHEMAS:
        return _error_response('Tabla no permitida', 404)

    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return _error_response('El cuerpo de la petición debe ser un objeto JSON', 400)

    _, update_schema = RECORD_SCHEMAS[tabla]
    try:
        modelo = update_schema.model_validate(datos)
    except ValidationError as validation_error:
        return _error_response(format_validation_error(validation_error), 400)

    datos_validados = modelo.model_dump(mode='json', exclude_unset=True)
    if not datos_validados:
        return _error_response('No se recibieron datos válidos para actualizar', 400)

    supabase, user_id, error = obtener_cliente_autenticado()
    if error:
        return error

    try:
        respuesta = (
            supabase.table(tabla)
            .update(datos_validados)
            .eq('id', record_id)
            .eq('user_id', user_id)
            .execute()
        )

        if not respuesta.data:
            return _error_response('Registro no encontrado', 404)

        return jsonify({
            'success': True,
            'message': 'Registro actualizado correctamente',
            'data': respuesta.data[0],
        }), 200

    except APIError as api_error:
        return _handle_postgrest_error(
            api_error,
            f'PUT {tabla}',
            'No se pudo actualizar el registro',
        )
    except Exception as unexpected:
        current_app.logger.exception('Error actualizando registro en %s: %s', tabla, unexpected)
        return _error_response('No se pudo actualizar el registro', 500)


@records_bp.route('/<tabla>/<record_id>', methods=['DELETE'])
def eliminar_registro(tabla, record_id):
    if tabla not in RECORD_SCHEMAS:
        return _error_response('Tabla no permitida', 404)

    supabase, user_id, error = obtener_cliente_autenticado()
    if error:
        return error

    try:
        respuesta = (
            supabase.table(tabla)
            .delete()
            .eq('id', record_id)
            .eq('user_id', user_id)
            .execute()
        )

        if not respuesta.data:
            return _error_response('Registro no encontrado', 404)

        return jsonify({
            'success': True,
            'message': 'Registro eliminado correctamente',
        }), 200

    except APIError as api_error:
        return _handle_postgrest_error(
            api_error,
            f'DELETE {tabla}',
            'No se pudo eliminar el registro',
        )
    except Exception as unexpected:
        current_app.logger.exception('Error eliminando registro de %s: %s', tabla, unexpected)
        return _error_response('No se pudo eliminar el registro', 500)
