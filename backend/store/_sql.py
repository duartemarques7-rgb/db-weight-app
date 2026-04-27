"""Tiny SQL helpers shared by all stores.

We standardize on `?` placeholders in route SQL. Stores rewrite as needed.
"""
import re

_PLACEHOLDER_OUTSIDE_STRING = re.compile(r"\?(?=(?:[^']*'[^']*')*[^']*$)")


def to_pyformat(sql: str) -> str:
    """Rewrite `?` -> `%s` for psycopg2 (positional pyformat)."""
    return _PLACEHOLDER_OUTSIDE_STRING.sub("%s", sql)
