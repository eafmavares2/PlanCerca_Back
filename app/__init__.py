
from flask import Flask, jsonify
from flask_cors import CORS

from app.routes.auth_routes import auth_bp
from app.routes.records_routes import records_bp


def create_app():
    app = Flask(__name__)

    CORS(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(records_bp)

    @app.route('/api/health', methods=['GET'])
    def health():
        return jsonify({
            'success': True,
            'message': 'Backend de PlanCerca funcionando correctamente'
        }), 200

    return app
