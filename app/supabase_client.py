
from supabase import create_client
from app.config import Config


def conectar_supabase():

    if not Config.SUPABASE_URL or not Config.SUPABASE_KEY:
        raise ValueError(
            "Faltan las credenciales de Supabase"
        )

    return create_client(
        Config.SUPABASE_URL,
        Config.SUPABASE_KEY
    )
