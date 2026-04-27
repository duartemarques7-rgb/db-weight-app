"""Unity Catalog Delta store using databricks-sql-connector.

Connects to a serverless SQL warehouse and runs queries against UC-managed Delta
tables. Service-principal OAuth (M2M) is provided automatically inside Databricks
Apps via DATABRICKS_HOST + DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET.

Configuration (env vars):
    UC_CATALOG          Unity Catalog name (e.g. main)
    UC_SCHEMA           Schema (e.g. jnj_packaging)
    SQL_WAREHOUSE_ID    Serverless SQL warehouse ID (the bit after /sql/1.0/warehouses/)
    DATABRICKS_HOST     Workspace URL (provided by Apps automatically)

The connector auto-reconnects on transient errors, but we still wrap calls and
recreate the connection on broken-pipe / token-expiry exceptions.
"""
import logging
import os
import threading
from typing import Any, Iterable, Optional

from databricks import sql
from databricks.sdk.core import Config, oauth_service_principal

from .base import Store

log = logging.getLogger("jnj_pkg.uc_delta")


class UCDeltaStore(Store):
    def __init__(self) -> None:
        self._catalog = os.environ["UC_CATALOG"]
        self._schema = os.environ["UC_SCHEMA"]
        self._warehouse_id = os.environ["SQL_WAREHOUSE_ID"]

        host = os.environ.get("DATABRICKS_HOST", "")
        self._host = host.replace("https://", "").replace("http://", "").rstrip("/")
        if not self._host:
            raise RuntimeError("DATABRICKS_HOST is required for UC Delta backend")

        self._http_path = f"/sql/1.0/warehouses/{self._warehouse_id}"
        self._lock = threading.Lock()
        self._conn = None
        self._cfg = Config()  # picks up DATABRICKS_* env vars

    # ---- connection management ---------------------------------------------

    def _credentials_provider(self):
        # Use SDK's M2M OAuth flow when running in Databricks Apps.
        return oauth_service_principal(self._cfg)

    def _new_conn(self):
        return sql.connect(
            server_hostname=self._host,
            http_path=self._http_path,
            credentials_provider=self._credentials_provider,
            _user_agent_entry="jnj-packaging-tracker/2.0",
        )

    def _get_conn(self):
        with self._lock:
            if self._conn is None:
                self._conn = self._new_conn()
            return self._conn

    def _reset_conn(self):
        with self._lock:
            try:
                if self._conn is not None:
                    self._conn.close()
            except Exception:
                pass
            self._conn = None

    # ---- Store interface ----------------------------------------------------

    def table(self, name: str) -> str:
        return f"{self._catalog}.{self._schema}.{name}"

    def query(self, sql_text: str, params: Optional[Iterable[Any]] = None) -> list[dict]:
        return self._run(sql_text, params, fetch=True) or []

    def execute(self, sql_text: str, params: Optional[Iterable[Any]] = None) -> int:
        # Delta + warehouses don't always populate rowcount; return 1 on success.
        rc = self._run(sql_text, params, fetch=False)
        return int(rc if rc is not None else 1)

    def health(self) -> dict:
        try:
            self.query("SELECT 1 AS ok")
            return {"backend": "uc_delta", "host": self._host,
                    "catalog": self._catalog, "schema": self._schema,
                    "warehouse_id": self._warehouse_id, "ok": True}
        except Exception as e:
            return {"backend": "uc_delta", "ok": False, "error": str(e)}

    def close(self) -> None:
        self._reset_conn()

    # ---- internals ----------------------------------------------------------

    def _run(self, sql_text: str, params: Optional[Iterable[Any]], fetch: bool):
        params_list = list(params) if params else None
        for attempt in (1, 2):
            conn = self._get_conn()
            try:
                with conn.cursor() as cur:
                    if params_list:
                        cur.execute(sql_text, params_list)
                    else:
                        cur.execute(sql_text)
                    if fetch:
                        rows = cur.fetchall()
                        cols = [d[0] for d in cur.description] if cur.description else []
                        return [dict(zip(cols, list(r))) for r in rows]
                    try:
                        return cur.rowcount
                    except Exception:
                        return None
            except Exception as e:
                msg = str(e).lower()
                transient = any(s in msg for s in (
                    "broken pipe", "connection", "expired", "unauthorized",
                    "session", "closed",
                ))
                if attempt == 1 and transient:
                    log.warning(f"UC Delta transient error, reconnecting: {e}")
                    self._reset_conn()
                    continue
                log.exception(f"SQL failed: {e}; stmt={sql_text[:160]}")
                raise
