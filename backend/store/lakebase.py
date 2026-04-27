"""Lakebase (Postgres) store using psycopg2 + Databricks OAuth tokens.

Configuration (env vars):
    PG_HOST              Lakebase endpoint hostname (database.cloud.databricks.com)
    PG_DATABASE          Database name (default: databricks_postgres)
    PG_SCHEMA            Schema name (default: jnj_packaging)
    PG_USER              Postgres role for the app SP (UUID of the SP, or a custom role)
    LAKEBASE_ENDPOINT    Lakebase endpoint path used to mint OAuth credentials
                         (e.g. projects/<id>/branches/<id>/endpoints/primary)
"""
import logging
import os
import threading
import time
from typing import Any, Iterable, Optional

import psycopg2
from psycopg2 import pool as pg_pool
from databricks.sdk import WorkspaceClient

from .base import Store
from ._sql import to_pyformat

log = logging.getLogger("jnj_pkg.lakebase")


class LakebaseStore(Store):
    TOKEN_TTL_SECONDS = 50 * 60

    def __init__(self) -> None:
        self._host = os.environ["PG_HOST"]
        self._db = os.environ.get("PG_DATABASE", "databricks_postgres")
        self._schema = os.environ.get("PG_SCHEMA", "jnj_packaging")
        self._endpoint = os.environ["LAKEBASE_ENDPOINT"]

        self._pool: Optional[pg_pool.SimpleConnectionPool] = None
        self._pool_lock = threading.Lock()
        self._token: Optional[str] = None
        self._token_ts: float = 0.0
        self._user: Optional[str] = None
        self._token_lock = threading.Lock()

    # ---- token management ---------------------------------------------------

    def _refresh_token(self, force: bool = False) -> str:
        with self._token_lock:
            now = time.time()
            if self._token and not force and (now - self._token_ts) < self.TOKEN_TTL_SECONDS:
                return self._token
            w = WorkspaceClient()
            if self._user is None:
                self._user = os.environ.get("PG_USER") or os.environ.get("DATABRICKS_CLIENT_ID")
                if not self._user:
                    self._user = w.current_user.me().user_name
                log.info(f"Lakebase user = {self._user}")
            cred = w.postgres.generate_database_credential(endpoint=self._endpoint)
            self._token = cred.token
            self._token_ts = now
            log.info("Lakebase OAuth token refreshed")
            return self._token

    def _build_pool(self) -> pg_pool.SimpleConnectionPool:
        tok = self._refresh_token(force=True)
        return pg_pool.SimpleConnectionPool(
            minconn=1,
            maxconn=8,
            host=self._host,
            dbname=self._db,
            user=self._user,
            password=tok,
            sslmode="require",
            connect_timeout=20,
            application_name="jnj-packaging-tracker",
        )

    def _get_pool(self) -> pg_pool.SimpleConnectionPool:
        with self._pool_lock:
            if self._pool is None:
                self._pool = self._build_pool()
            return self._pool

    def _close_pool(self) -> None:
        with self._pool_lock:
            if self._pool is not None:
                self._pool.closeall()
                self._pool = None

    # ---- Store interface ----------------------------------------------------

    def table(self, name: str) -> str:
        return f"{self._schema}.{name}"

    def query(self, sql: str, params: Optional[Iterable[Any]] = None) -> list[dict]:
        return self._run(sql, params, fetch=True) or []

    def execute(self, sql: str, params: Optional[Iterable[Any]] = None) -> int:
        return int(self._run(sql, params, fetch=False) or 0)

    def health(self) -> dict:
        try:
            self.query("SELECT 1 AS ok")
            return {"backend": "lakebase", "host": self._host, "db": self._db,
                    "schema": self._schema, "ok": True}
        except Exception as e:
            return {"backend": "lakebase", "ok": False, "error": str(e)}

    def close(self) -> None:
        self._close_pool()

    # ---- internals ----------------------------------------------------------

    def _run(self, sql: str, params: Optional[Iterable[Any]], fetch: bool):
        sql_pg = to_pyformat(sql)
        pool = self._get_pool()
        conn = None
        try:
            conn = pool.getconn()
            with conn.cursor() as cur:
                cur.execute(sql_pg, list(params) if params else None)
                if fetch:
                    cols = [d[0] for d in cur.description] if cur.description else []
                    rows = cur.fetchall()
                    conn.commit()
                    return [dict(zip(cols, r)) for r in rows]
                conn.commit()
                return cur.rowcount
        except psycopg2.OperationalError as e:
            log.warning(f"OperationalError, reinit pool: {e}")
            try:
                if conn:
                    pool.putconn(conn, close=True)
                    conn = None
            except Exception:
                pass
            self._close_pool()
            pool = self._get_pool()
            conn = pool.getconn()
            with conn.cursor() as cur:
                cur.execute(sql_pg, list(params) if params else None)
                if fetch:
                    cols = [d[0] for d in cur.description] if cur.description else []
                    rows = cur.fetchall()
                    conn.commit()
                    return [dict(zip(cols, r)) for r in rows]
                conn.commit()
                return cur.rowcount
        except Exception as e:
            if conn:
                try:
                    conn.rollback()
                except Exception:
                    pass
            log.exception(f"SQL failed: {e}; stmt={sql[:160]}")
            raise
        finally:
            if conn:
                try:
                    pool.putconn(conn)
                except Exception:
                    pass
