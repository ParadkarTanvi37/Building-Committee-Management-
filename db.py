"""MySQL database helper utilities using PyMySQL."""

import pymysql
from flask import g
from config import Config


def get_db():
    """Return a per-request MySQL connection with DictCursor."""
    if "db" not in g:
        g.db = pymysql.connect(
            host=Config.MYSQL_HOST,
            port=Config.MYSQL_PORT,
            user=Config.MYSQL_USER,
            password=Config.MYSQL_PASSWORD,
            database=Config.MYSQL_DB,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(exception=None):
    """Close the per-request MySQL connection."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_all(sql, params=None):
    """Execute a SELECT query and return all matching rows."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, params if params else None)
        return cur.fetchall()


def query_one(sql, params=None):
    """Execute a SELECT query and return a single row or None."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, params if params else None)
        return cur.fetchone()


def execute_commit(sql, params=None):
    """Execute an INSERT/UPDATE/DELETE query and commit."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, params if params else None)
        last_id = cur.lastrowid
    db.commit()
    return last_id
