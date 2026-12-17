import logging
from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from app.config import Config
from app.routes.auth_routes import auth_bp
from app.routes.profile_routes import profile_bp
from app.routes.records_routes import records_bp


def create_app() -> Flask:
    logging.basicConfig(
        level=logging.DEBUG if Config.DEBUG else logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    )

    app = Flask(__name__)
    app.config.from_object(Config)

    if not app.config.get('SECRET_KEY') and not app.config.get('DEBUG'):
        app.logger.warning('SECRET_KEY no está configurada en variables de entorno.')

    CORS(app, resources={r'/api/*': {'origins': app.config['CORS_ORIGINS']}})

    app.register_blueprint(auth_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(records_bp)

    @app.route('/api/health', methods=['GET'])
    def health():
        configured = bool(app.config.get('SUPABASE_URL') and app.config.get('SUPABASE_KEY'))
        status_code = 200 if configured else 503
        return jsonify({
            'success': configured,
            'message': (
                'Backend de FitYav funcionando correctamente'
                if configured
                else 'Faltan variables de entorno de Supabase'
            ),
        }), status_code

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        return jsonify({
            'success': False,
            'message': error.description or 'Error en la solicitud',
        }), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        app.logger.exception('Error no controlado: %s', error)
        return jsonify({
            'success': False,
            'message': 'Error interno del servidor',
        }), 500

    return app