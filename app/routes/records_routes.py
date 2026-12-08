
from flask import Blueprint, request, jsonify
from app.supabase_client import conectar_supabase

records_bp = Blueprint(
    'records',
    __name__,
    url_prefix='/api/records'
)

# Tablas y campos permitidos
TABLE_FIELDS = {
    'strength_routines': {
        'name',
        'exercises'
    },

    'strength_workouts': {
        'routine_id',
        'routine_name',
        'duration_seconds',
        'total_volume_kg',
        'completed_sets',
        'exercises_log'
    },

    'cardio_records': {
        'activity_name',
        'duration_min',
        'distance_km',
        'calories',
        'intensity',
        'notes'
    },

    'nutrition_hydration_records': {
        'entry_type',
        'title',
        'meal_time',
        'water_ml',
        'calories',
        'protein_g',
        'notes'
    },

    # Registro diario del podómetro
    'daily_step_logs': {
        'step_date',
        'steps',
        'goal'
    }
}


def obtener_cliente_autenticado():
    """
    Valida el token de Supabase y devuelve:
    - Cliente Supabase autenticado.
    - ID del usuario autenticado.
    """

    authorization = request.headers.get('Authorization', '')

    if not authorization.startswith('Bearer '):
        return None, None, (
            jsonify({
                'success': False,
                'message': 'Token de autenticación requerido'
            }),
            401
        )

    token = authorization.split(' ', 1)[1].strip()

    if not token:
        return None, None, (
            jsonify({
                'success': False,
                'message': 'Token inválido'
            }),
            401
        )

    try:
        supabase = conectar_supabase()

        # Validar token con Supabase Auth
        respuesta_usuario = supabase.auth.get_user(token)
        usuario = respuesta_usuario.user

        if not usuario:
            return None, None, (
                jsonify({
                    'success': False,
                    'message': 'Sesión inválida o expirada'
                }),
                401
            )

        # Aplicar el token para respetar las políticas RLS
        supabase.postgrest.auth(token)

        return supabase, usuario.id, None

    except Exception as error:
        print('Error autenticando usuario:', repr(error))

        return None, None, (
            jsonify({
                'success': False,
                'message': 'No se pudo validar la sesión'
            }),
            401
        )


def filtrar_campos(tabla, datos):
    """Acepta únicamente los campos permitidos para cada tabla."""

    campos_permitidos = TABLE_FIELDS[tabla]

    return {
        campo: valor
        for campo, valor in datos.items()
        if campo in campos_permitidos
    }


@records_bp.route('/<tabla>', methods=['GET'])
def listar_registros(tabla):

    if tabla not in TABLE_FIELDS:
        return jsonify({
            'success': False,
            'message': 'Tabla no permitida'
        }), 404

    supabase, user_id, error = obtener_cliente_autenticado()

    if error:
        return error

    try:
        consulta = (
            supabase
            .table(tabla)
            .select('*')
            .eq('user_id', user_id)
        )

        # Ordenar por fecha de creación cuando corresponda.
        if tabla != 'daily_step_logs':
            consulta = consulta.order('created_at', desc=True)
        else:
            consulta = consulta.order('step_date', desc=True)

        respuesta = consulta.execute()

        return jsonify({
            'success': True,
            'data': respuesta.data
        }), 200

    except Exception as error:
        print(f'Error listando {tabla}:', repr(error))

        return jsonify({
            'success': False,
            'message': 'No se pudieron obtener los registros'
        }), 500


@records_bp.route('/<tabla>', methods=['POST'])
def crear_registro(tabla):

    if tabla not in TABLE_FIELDS:
        return jsonify({
            'success': False,
            'message': 'Tabla no permitida'
        }), 404

    supabase, user_id, error = obtener_cliente_autenticado()

    if error:
        return error

    datos = request.get_json(silent=True) or {}
    datos_filtrados = filtrar_campos(tabla, datos)

    if not datos_filtrados:
        return jsonify({
            'success': False,
            'message': 'No se recibieron datos válidos'
        }), 400

    # El usuario se obtiene exclusivamente del token.
    datos_filtrados['user_id'] = user_id

    try:
        respuesta = (
            supabase
            .table(tabla)
            .insert(datos_filtrados)
            .execute()
        )

        registro = respuesta.data[0] if respuesta.data else None

        return jsonify({
            'success': True,
            'message': 'Registro creado correctamente',
            'data': registro
        }), 201

    except Exception as error:
        print(f'Error creando registro en {tabla}:', repr(error))

        return jsonify({
            'success': False,
            'message': 'No se pudo crear el registro'
        }), 500


@records_bp.route('/<tabla>/<record_id>', methods=['PUT'])
def actualizar_registro(tabla, record_id):

    if tabla not in TABLE_FIELDS:
        return jsonify({
            'success': False,
            'message': 'Tabla no permitida'
        }), 404

    supabase, user_id, error = obtener_cliente_autenticado()

    if error:
        return error

    datos = request.get_json(silent=True) or {}
    datos_filtrados = filtrar_campos(tabla, datos)

    if not datos_filtrados:
        return jsonify({
            'success': False,
            'message': 'No se recibieron datos válidos para actualizar'
        }), 400

    try:
        respuesta = (
            supabase
            .table(tabla)
            .update(datos_filtrados)
            .eq('id', record_id)
            .eq('user_id', user_id)
            .execute()
        )

        if not respuesta.data:
            return jsonify({
                'success': False,
                'message': 'Registro no encontrado'
            }), 404

        return jsonify({
            'success': True,
            'message': 'Registro actualizado correctamente',
            'data': respuesta.data[0]
        }), 200

    except Exception as error:
        print(f'Error actualizando registro en {tabla}:', repr(error))

        return jsonify({
            'success': False,
            'message': 'No se pudo actualizar el registro'
        }), 500


@records_bp.route('/<tabla>/<record_id>', methods=['DELETE'])
def eliminar_registro(tabla, record_id):

    if tabla not in TABLE_FIELDS:
        return jsonify({
            'success': False,
            'message': 'Tabla no permitida'
        }), 404

    supabase, user_id, error = obtener_cliente_autenticado()

    if error:
        return error

    try:
        respuesta = (
            supabase
            .table(tabla)
            .delete()
            .eq('id', record_id)
            .eq('user_id', user_id)
            .execute()
        )

        if not respuesta.data:
            return jsonify({
                'success': False,
                'message': 'Registro no encontrado'
            }), 404

        return jsonify({
            'success': True,
            'message': 'Registro eliminado correctamente'
        }), 200

    except Exception as error:
        print(f'Error eliminando registro de {tabla}:', repr(error))

        return jsonify({
            'success': False,
            'message': 'No se pudo eliminar el registro'
        }), 500
