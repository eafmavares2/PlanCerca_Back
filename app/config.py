
import os
from dotenv import load_dotenv

# Cargar las variables del archivo .env
load_dotenv()


class Config:

    # Credenciales de Supabase
    SUPABASE_URL = os.getenv('SUPABASE_URL')
    SUPABASE_KEY = os.getenv('SUPABASE_KEY')

    # Configuración de Flask
    SECRET_KEY = os.getenv(
        'SECRET_KEY',
        'plancerca-development-key'
    )

    DEBUG = True
