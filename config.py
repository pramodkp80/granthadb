"""
GranthaDB Configuration
=======================
Database connection and application settings.
Default: SQLite (zero-config, local file).
Switch DB_TYPE to 'postgresql' for a server-based setup.
"""

import os
from pathlib import Path

# -------------------------------------------------------------------
# Database backend: 'sqlite' or 'postgresql'
# -------------------------------------------------------------------
DB_TYPE = os.getenv("GRANTHADB_TYPE", "sqlite")

# SQLite settings (used when DB_TYPE == 'sqlite')
SQLITE_PATH = Path(__file__).parent / "granthadb.sqlite"

# PostgreSQL settings (used when DB_TYPE == 'postgresql')
PG_HOST     = os.getenv("PGHOST",     "localhost")
PG_PORT     = os.getenv("PGPORT",     "5432")
PG_DB       = os.getenv("PGDATABASE", "granthadb")
PG_USER     = os.getenv("PGUSER",     "postgres")
PG_PASSWORD = os.getenv("PGPASSWORD", "")


def get_db_url() -> str:
    if DB_TYPE == "postgresql":
        return f"postgresql+psycopg2://{PG_USER}:{PG_PASSWORD}@{PG_HOST}:{PG_PORT}/{PG_DB}"
    return f"sqlite:///{SQLITE_PATH}"
