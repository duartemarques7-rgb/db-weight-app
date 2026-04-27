"""Abstract Store interface.

Both LakebaseStore and UCDeltaStore implement this contract. Routes should only
call methods on the Store interface so they remain backend-agnostic.

Placeholder convention:
    Routes write SQL using `?` for bind parameters. Each backend rewrites this
    to its native form (`%s` for psycopg2, `?` left as-is for the Databricks
    SQL connector).
"""
from abc import ABC, abstractmethod
from typing import Any, Iterable, Optional


class Store(ABC):
    @abstractmethod
    def query(self, sql: str, params: Optional[Iterable[Any]] = None) -> list[dict]:
        """Run a SELECT and return rows as a list of dicts."""

    @abstractmethod
    def execute(self, sql: str, params: Optional[Iterable[Any]] = None) -> int:
        """Run an INSERT/UPDATE/DELETE; return rowcount."""

    @abstractmethod
    def table(self, name: str) -> str:
        """Return a fully-qualified table identifier for the configured location."""

    @abstractmethod
    def health(self) -> dict:
        """Return a small dict describing the connection state."""

    @abstractmethod
    def close(self) -> None:
        """Release any pooled connections / clients."""
