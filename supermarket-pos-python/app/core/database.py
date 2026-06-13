from contextlib import contextmanager
from typing import Any, Iterator

# pyrefly: ignore [missing-import]
import mysql.connector
# pyrefly: ignore [missing-import]
from mysql.connector import Error
# pyrefly: ignore [missing-import]
from mysql.connector.connection import MySQLConnection

from config import settings


class DatabaseError(RuntimeError):
    """Raised when database connection or query execution fails."""


class Database:
    @staticmethod
    def get_connection() -> MySQLConnection:
        try:
            return mysql.connector.connect(
                host=settings.DB_HOST,
                user=settings.DB_USER,
                password=settings.DB_PASSWORD,
                database=settings.DB_NAME,
                port=settings.DB_PORT,
                autocommit=False,
            )
        except Error as exc:
            raise DatabaseError(f"Cannot connect to MySQL: {exc}") from exc

    @staticmethod
    @contextmanager
    def connection() -> Iterator[MySQLConnection]:
        conn = Database.get_connection()
        try:
            yield conn
        finally:
            if conn.is_connected():
                conn.close()

    @staticmethod
    @contextmanager
    def cursor(dictionary: bool = True) -> Iterator[Any]:
        with Database.connection() as conn:
            cursor = conn.cursor(dictionary=dictionary)
            try:
                yield cursor
                conn.commit()
            except Error as exc:
                conn.rollback()
                raise DatabaseError(f"Database query failed: {exc}") from exc
            finally:
                cursor.close()

    @staticmethod
    @contextmanager
    def transaction() -> Iterator[MySQLConnection]:
        conn = Database.get_connection()
        try:
            conn.start_transaction()
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if conn.is_connected():
                conn.close()
