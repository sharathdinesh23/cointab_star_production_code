import os
import time

import pandas as pd
import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql

from logger_config import logger

load_dotenv()

PG_HOST = os.getenv("PG_HOST") or os.getenv("DB_HOST")
PG_PORT = int(os.getenv("PG_PORT") or os.getenv("DB_PORT") or 5432)
PG_DATABASE = os.getenv("PG_DATABASE") or os.getenv("DB_NAME")
PG_USER = os.getenv("PG_USER") or os.getenv("DB_USER")
PG_PASSWORD = os.getenv("PG_PASSWORD") or os.getenv("DB_PASSWORD")


def get_postgres_connection(connect_timeout: int = 5):
    """Create and return a new PostgreSQL connection from environment settings."""
    return psycopg2.connect(
        host=PG_HOST,
        port=PG_PORT,
        database=PG_DATABASE,
        user=PG_USER,
        password=PG_PASSWORD,
        connect_timeout=connect_timeout,
    )


def check_schema_exists(conn, schema_name: str) -> bool:
    """Return True if the given PostgreSQL schema exists."""
    query = """
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.schemata
            WHERE schema_name = %s
        );
    """
    with conn.cursor() as cursor:
        cursor.execute(query, (schema_name,))
        return bool(cursor.fetchone()[0])


def check_table_exists(conn, schema_name: str, table_name: str) -> bool:
    """Return True if the given table exists inside schema_name."""
    query = """
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = %s AND table_name = %s
        );
    """
    with conn.cursor() as cursor:
        cursor.execute(query, (schema_name, table_name))
        return bool(cursor.fetchone()[0])


def get_existing_columns(conn, schema_name: str, table_name: str) -> set[str]:
    """Return existing column names for schema_name.table_name."""
    query = """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s;
    """
    with conn.cursor() as cursor:
        cursor.execute(query, (schema_name, table_name))
        return {row[0] for row in cursor.fetchall()}


def get_table_upload_stats(conn, schema_name: str, table_name: str) -> list[dict]:
    """Return row counts grouped by source_name for an existing table."""
    if not check_table_exists(conn, schema_name, table_name):
        return []
    query = sql.SQL(
        "SELECT source_name, COUNT(*) AS row_count "
        "FROM {}.{} "
        "GROUP BY source_name "
        "ORDER BY source_name"
    ).format(sql.Identifier(schema_name), sql.Identifier(table_name))
    with conn.cursor() as cursor:
        cursor.execute(query)
        return [
            {"source_name": row[0], "row_count": int(row[1])}
            for row in cursor.fetchall()
        ]


def execute_query_to_dataframe(conn, query: str) -> pd.DataFrame:
    """Execute a SQL query on a psycopg2 connection and return a DataFrame."""
    start = time.perf_counter()
    with conn.cursor() as cursor:
        cursor.execute(query)
        if cursor.description is None:
            return pd.DataFrame()
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
    elapsed = time.perf_counter() - start
    logger.debug(f"Query returned {len(rows):,} row(s) in {elapsed:.2f}s")
    return pd.DataFrame(rows, columns=columns)
