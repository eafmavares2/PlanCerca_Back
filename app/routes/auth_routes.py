
from flask import Blueprint, request, jsonify
from app.supabase_client import conectar_supabase

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


# REGISTRO DE USUARIOS
@auth_bp.route('/register', methods=['POST'])
def register():

    try:
        data = request.get_json()

        name = data.get('name', '').strip()
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')

        if len(name) < 2:
            return jsonify({
                'success': False,
                'message': 'El nombre debe tener al menos 2 caracteres'
            }), 400

        if not email or len(password) < 8:
            return jsonify({
                'success': False,
                'message': 'Correo o contraseña inválidos'
            }), 400

        supabase = conectar_supabase()

        response = supabase.auth.sign_up({
            'email': email,
            'password': password,
            'options': {
                'data': {
                    'full_name': name
                }
            }
        })

        return jsonify({
            'success': True,
            'message': (
                'Cuenta creada. Revisa tu correo para confirmar el registro.'
                if not response.session
                else 'Registro exitoso'
            ),
            'user': {
                'id': str(response.user.id),
                'email': response.user.email,
                'name': name
            }
        }), 201

    except Exception as error:
        return jsonify({
            'success': False,
            'message': 'No se pudo registrar el usuario'
        }), 400


# INICIO DE SESIÓN
@auth_bp.route('/login', methods=['POST'])
def login():

    try:
        data = request.get_json()

        email = data.get('email', '').strip().lower()
        password = data.get('password', '')

        if not email or not password:
            return jsonify({
                'success': False,
                'message': 'Completa todos los campos'
            }), 400

        supabase = conectar_supabase()

        response = supabase.auth.sign_in_with_password({
            'email': email,
            'password': password
        })

        return jsonify({
            'success': True,
            'message': 'Inicio de sesión exitoso',
            'access_token': response.session.access_token,
            'refresh_token': response.session.refresh_token,
            'user': {
                'id': str(response.user.id),
                'email': response.user.email,
                'name': (
                    response.user.user_metadata.get('full_name')
                    or email.split('@')[0]
                )
            }
        }), 200

    except Exception:
        return jsonify({
            'success': False,
            'message': 'Correo o contraseña incorrectos'
        }), 401
