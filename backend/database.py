from sqlite3 import Connection

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase


DATABASE_URL = "sqlite:///restaurants.sqlite3"
SQLITE_INTEGER_MIN = -(2**63)
SQLITE_INTEGER_MAX = 2**63 - 1


class Base(DeclarativeBase):
    pass


def _enable_sqlite_foreign_keys(connection: Connection, _: object) -> None:
    connection.execute("PRAGMA foreign_keys=ON").close()


def create_database_engine(database_url: str) -> Engine:
    engine = create_engine(database_url)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine
