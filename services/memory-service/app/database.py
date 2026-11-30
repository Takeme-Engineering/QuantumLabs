import os

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import sessionmaker


def _database_url():
    error = "DATABASE_URL must be a postgresql+psycopg DSN with an injected password"
    try:
        url = make_url(os.environ.get("DATABASE_URL", ""))
    except (ArgumentError, ValueError):
        raise RuntimeError(error) from None
    if url.drivername != "postgresql+psycopg" or not url.password:
        raise RuntimeError(error)
    return url


engine = create_engine(_database_url())

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)
