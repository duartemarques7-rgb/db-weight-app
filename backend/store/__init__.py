"""Store factory — picks the backend at runtime based on STORE_BACKEND env var.

STORE_BACKEND=lakebase   -> backend/store/lakebase.py  (Postgres via psycopg2)
STORE_BACKEND=uc_delta   -> backend/store/uc_delta.py  (Delta via databricks-sql-connector)
"""
import logging
import os
import threading
from typing import Optional

from .base import Store

log = logging.getLogger("jnj_pkg.store")

_store: Optional[Store] = None
_lock = threading.Lock()


def get_store() -> Store:
    global _store
    with _lock:
        if _store is not None:
            return _store
        backend = (os.environ.get("STORE_BACKEND") or "lakebase").strip().lower()
        log.info(f"Initializing store backend: {backend}")
        if backend in ("lakebase", "postgres", "pg"):
            from .lakebase import LakebaseStore
            _store = LakebaseStore()
        elif backend in ("uc_delta", "delta", "uc"):
            from .uc_delta import UCDeltaStore
            _store = UCDeltaStore()
        else:
            raise ValueError(
                f"Unknown STORE_BACKEND={backend!r}; expected 'lakebase' or 'uc_delta'"
            )
        return _store


def close_store() -> None:
    global _store
    with _lock:
        if _store is not None:
            try:
                _store.close()
            except Exception:
                log.exception("close store failed")
            _store = None
