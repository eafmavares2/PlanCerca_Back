from supabase import Client, create_client
from app.config import Config


def conectar_supabase() -> Client:
    """
    Crea un cliente de Supabase nuevo por petición para no compartir ni filtrar
    el token JWT de PostgREST entre distintos usuarios.
    """
    if not Config.SUPABASE_URL or not Config.SUPABASE_KEY:
        raise ValueError('Faltan las credenciales de Supabase (SUPABASE_URL / SUPABASE_KEY)')

    return create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY)
