"""Compatibility shim — routes import `query`, `execute`, `table` from here.

The real work happens inside the configured Store (see backend/store/).
"""
from .store import close_store, get_store


def query(sql, params=None):
    return get_store().query(sql, params)


def execute(sql, params=None):
    return get_store().execute(sql, params)


def table(name: str) -> str:
    return get_store().table(name)


def get_pool():
    """Warm the underlying connection up (called from FastAPI startup)."""
    get_store()


def close_pool():
    close_store()


def health() -> dict:
    return get_store().health()
