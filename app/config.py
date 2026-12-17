import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SUPABASE_URL = os.getenv('SUPABASE_URL')
    # Debe ser la clave anon/publishable para que las políticas RLS sigan aplicando.
    SUPABASE_KEY = os.getenv('SUPABASE_KEY')

    SECRET_KEY = os.getenv('SECRET_KEY')
    DEBUG = os.getenv('FLASK_DEBUG', 'false').lower() == 'true'

    raw_origins = os.getenv('CORS_ORIGINS', '*')
    CORS_ORIGINS = [
        origin.strip()
        for origin in raw_origins.split(',')
        if origin.strip()
    ] or ['*']
