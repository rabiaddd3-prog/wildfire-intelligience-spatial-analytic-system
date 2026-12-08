"""Database access for the Streamlit app.

Every screen talks to the live SQL Server database through this module:
plain T-SQL via SQLAlchemy `text()`, no ORM and no mock data. Database
errors are translated into user-friendly messages using SQL Server's
native error numbers (2627, 2601, 547, 515, 229 and 500xx from our
triggers and procedures).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from contextlib import contextmanager

import pandas as pd
import pyodbc
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError

# Windows authentication against the local default instance.
DEFAULT_URL = (
    "mssql+pyodbc://@localhost/wildfire_db"
    "?driver=ODBC+Driver+18+for+SQL+Server&trusted_connection=yes&TrustServerCertificate=yes"
)
# Database user whose permissions the app runs with (sql/00_app_user.sql).
# Set WILDFIRE_DB_APP_USER to an empty string to run with your own rights.
APP_USER = os.environ.get("WILDFIRE_DB_APP_USER", "wildfire_app")

# ODBC-level pooling would reset a connection while it is impersonating
# wildfire_app, which SQL Server refuses (error 18059). SQLAlchemy keeps
# its own pool, so the driver manager's pool is not needed.
pyodbc.pooling = False

_engine: Engine | None = None


def engine() -> Engine:
    global _engine
    if _engine is None:
        url = os.environ.get("WILDFIRE_DB_URL", DEFAULT_URL)
        _engine = create_engine(url, pool_pre_ping=True, fast_executemany=True)

        @event.listens_for(_engine, "connect")
        def _restrict(dbapi_conn, _record):
            # From here on this session has only wildfire_app_role's permissions.
            # No parameter marker here: a parameterized statement runs inside
            # sp_executesql, and the context switch would end with it.
            if APP_USER:
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", APP_USER):
                    raise ValueError(f"invalid WILDFIRE_DB_APP_USER: {APP_USER!r}")
                cur = dbapi_conn.cursor()
                cur.execute(f"EXECUTE AS USER = '{APP_USER}'")
                cur.close()
    return _engine


# ----------------------------------------------------------------------
# Query helpers
# ----------------------------------------------------------------------

def df(sql: str, **params) -> pd.DataFrame:
    """Run a SELECT and return a DataFrame."""
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def one(sql: str, **params):
    with engine().connect() as conn:
        return conn.execute(text(sql), params).mappings().first()


def execute(sql: str, **params) -> int:
    """Run one INSERT/UPDATE/DELETE in its own transaction; return rowcount."""
    with engine().begin() as conn:
        return conn.execute(text(sql), params).rowcount


def insert_returning_id(conn, sql: str, **params) -> int:
    """INSERT and return the new IDENTITY value.

    SCOPE_IDENTITY() must run in the same batch as the INSERT (a separate
    execute is a new scope). OUTPUT INSERTED.* is not used because the
    tables have triggers, and OUTPUT without INTO is not allowed then.
    """
    batch = f"SET NOCOUNT ON; {sql}; SELECT CAST(SCOPE_IDENTITY() AS BIGINT) AS new_id;"
    return conn.execute(text(batch), params).scalar_one()


def call(proc_sql: str, **params) -> None:
    """EXEC a stored procedure. The procedures own their transaction
    (BEGIN TRANSACTION ... COMMIT), so the connection runs in autocommit."""
    with engine().connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(proc_sql), params)


@contextmanager
def transaction():
    """Multi-statement transaction: commits on success, rolls back on error."""
    with engine().begin() as conn:
        yield conn


# ----------------------------------------------------------------------
# Error translation
# ----------------------------------------------------------------------

# pyodbc message: "[Microsoft][ODBC Driver 18 for SQL Server][SQL Server]<text> (<number>) (SQLExecDirectW)"
_NATIVE = re.compile(r"\[SQL Server\](?P<msg>.*?) \((?P<num>\d+)\)", re.S)


def _native(exc: Exception) -> tuple[int | None, str]:
    if isinstance(exc, DBAPIError) and exc.orig is not None:
        raw = " ".join(str(a) for a in getattr(exc.orig, "args", ()))
        m = _NATIVE.search(raw)
        if m:
            return int(m.group("num")), m.group("msg").strip()
        return None, raw
    return None, str(exc)


def error_code(exc: Exception) -> int | None:
    return _native(exc)[0]


def friendly_error(exc: Exception) -> str:
    code, detail = _native(exc)
    if code is None:
        return f"Database error: {detail}"
    if 50000 <= code <= 50099:          # THROW 500xx 'BR-xx: ...' from triggers / procedures
        message = detail
    elif code in (2627, 2601):
        message = f"This value already exists (duplicate). {detail}"
    elif code == 547 and "REFERENCE constraint" in detail:
        message = ("This record is still used by other records, so it cannot be deleted. "
                   f"Deactivate or archive it instead. {detail}")
    elif code == 547 and "FOREIGN KEY constraint" in detail:
        message = f"The referenced record does not exist. {detail}"
    elif code == 547:
        message = f"A value breaks a database rule (CHECK constraint). {detail}"
    elif code == 515:
        message = f"A required field is empty. {detail}"
    elif code == 229:
        message = f"The application account is not allowed to do this. {detail}"
    else:
        message = detail
    return f"SQL Server error {code}: {message}"


# ----------------------------------------------------------------------
# Passwords (PBKDF2-SHA256, same format as scripts/build_seed.py)
# ----------------------------------------------------------------------

def hash_password(password: str, iterations: int = 260_000) -> str:
    salt = base64.b16encode(os.urandom(8)).decode().lower()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, expected = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations))
    return hmac.compare_digest(base64.b64encode(digest).decode(), expected)


def authenticate(email: str, password: str):
    user = one("SELECT user_id, full_name, email, role, is_active, password_hash "
               "FROM dbo.users WHERE email = :e", e=email.strip().lower())
    if user and user["is_active"] and verify_password(password, user["password_hash"]):
        return {k: user[k] for k in ("user_id", "full_name", "email", "role")}
    return None
