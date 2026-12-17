"""Database helper for Streamlit app.

Uses MySQL when configured (via Streamlit secrets or environment variables),
and falls back to local SQLite so Streamlit Community Cloud demos work out of the box.
"""

from contextlib import contextmanager
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import sqlite3

from dotenv import load_dotenv
import pymysql
import streamlit as st
from werkzeug.security import generate_password_hash

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

SQLITE_PATH = Path(__file__).resolve().parent / "building_committee.db"

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    member_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    flat_no TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    residency_type TEXT NOT NULL DEFAULT 'Owner',
    role TEXT NOT NULL DEFAULT 'Member',
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bills (
    bill_id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL,
    month TEXT NOT NULL,
    amount REAL NOT NULL,
    due_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (member_id) REFERENCES members(member_id) ON DELETE CASCADE,
    UNIQUE (member_id, month)
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id INTEGER NOT NULL UNIQUE,
    date TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'UPI',
    receipt_no TEXT NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (bill_id) REFERENCES bills(bill_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS complaints (
    complaint_id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL DEFAULT 'Other',
    priority TEXT NOT NULL DEFAULT 'Medium',
    status TEXT NOT NULL DEFAULT 'Open',
    assigned_to INTEGER NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (member_id) REFERENCES members(member_id) ON DELETE CASCADE,
    FOREIGN KEY (assigned_to) REFERENCES members(member_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS meetings (
    meeting_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    date TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT 'Society Clubhouse',
    agenda TEXT NOT NULL,
    minutes TEXT,
    attendance TEXT,
    created_by INTEGER NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES members(member_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS notices (
    notice_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    date TEXT NOT NULL,
    is_important INTEGER NOT NULL DEFAULT 0,
    posted_by INTEGER NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (posted_by) REFERENCES members(member_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS expenses (
    expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    amount REAL NOT NULL,
    date TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Maintenance',
    notes TEXT,
    recorded_by INTEGER NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (recorded_by) REFERENCES members(member_id) ON DELETE SET NULL
);
"""


def get_mysql_config():
    """Return MySQL config dict if explicitly configured for remote/local MySQL, else None."""
    try:
        if "mysql" in st.secrets:
            sec = st.secrets["mysql"]
            host = sec.get("host", "").strip()
            if host:
                return {
                    "host": host,
                    "port": int(sec.get("port", 3306)),
                    "user": sec.get("user", "root"),
                    "password": sec.get("password", ""),
                    "database": sec.get("database", "building_committee"),
                }
    except Exception:
        pass

    host = os.getenv("MYSQL_HOST", "").strip()
    pw = os.getenv("MYSQL_PASSWORD", "")
    # Only auto-select MySQL from env if a non-empty host or password was explicitly configured
    if host and (host not in ("localhost", "127.0.0.1") or pw != ""):
        return {
            "host": host,
            "port": int(os.getenv("MYSQL_PORT", "3306")),
            "user": os.getenv("MYSQL_USER", "root"),
            "password": pw,
            "database": os.getenv("MYSQL_DB", "building_committee"),
        }
    return None


def get_backend_name():
    """Return 'mysql' or 'sqlite'."""
    if get_mysql_config():
        try:
            cfg = get_mysql_config()
            conn = pymysql.connect(
                host=cfg["host"],
                port=cfg["port"],
                user=cfg["user"],
                password=cfg["password"],
                database=cfg["database"],
                charset="utf8mb4",
                connect_timeout=3,
            )
            conn.close()
            return "mysql"
        except Exception:
            return "sqlite"
    return "sqlite"


def _adapt_sql(sql, backend):
    """Convert %s placeholders to ? when executing against SQLite."""
    if backend == "sqlite":
        return sql.replace("%s", "?")
    return sql


@contextmanager
def get_conn():
    """Yield (conn, backend_name) and close cleanly."""
    backend = get_backend_name()
    if backend == "mysql":
        cfg = get_mysql_config()
        conn = pymysql.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["user"],
            password=cfg["password"],
            database=cfg["database"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
        try:
            yield conn, "mysql"
        finally:
            conn.close()
    else:
        conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn, "sqlite"
        finally:
            conn.close()


def query_all(sql, params=None):
    """Execute a SELECT query and return a list of dicts."""
    with get_conn() as (conn, backend):
        adapted = _adapt_sql(sql, backend)
        cur = conn.cursor()
        cur.execute(adapted, params if params else ())
        rows = cur.fetchall()
        return [dict(r) for r in rows]


def query_one(sql, params=None):
    """Execute a SELECT query and return a single dict or None."""
    with get_conn() as (conn, backend):
        adapted = _adapt_sql(sql, backend)
        cur = conn.cursor()
        cur.execute(adapted, params if params else ())
        row = cur.fetchone()
        return dict(row) if row is not None else None


def execute_commit(sql, params=None):
    """Execute an INSERT/UPDATE/DELETE statement and commit."""
    with get_conn() as (conn, backend):
        adapted = _adapt_sql(sql, backend)
        cur = conn.cursor()
        cur.execute(adapted, params if params else ())
        conn.commit()
        return cur.lastrowid


def ensure_initialized():
    """Ensure tables exist and seed demo data if members table is empty."""
    with get_conn() as (conn, backend):
        cur = conn.cursor()
        if backend == "sqlite":
            for stmt in [s.strip() for s in SQLITE_SCHEMA.split(";") if s.strip()]:
                cur.execute(stmt)
            conn.commit()
        else:
            schema_file = Path(__file__).resolve().parent / "schema.sql"
            if schema_file.exists():
                raw_sql = schema_file.read_text(encoding="utf-8")
                for stmt in [s.strip() for s in raw_sql.split(";") if s.strip()]:
                    upper = stmt.upper()
                    if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
                        continue
                    cur.execute(stmt)
                conn.commit()

        cur.execute("SELECT COUNT(*) AS cnt FROM members")
        row = dict(cur.fetchone())
        if row["cnt"] > 0:
            return backend

        demo_password = generate_password_hash("password123")
        members = [
            ("Rajesh Sharma", "A-101", "9876543210", "Owner", "Admin", demo_password),
            ("Meera Kulkarni", "A-202", "9876543211", "Owner", "Treasurer", demo_password),
            ("Amit Patel", "B-104", "9876543212", "Owner", "Member", demo_password),
            ("Sneha Nair", "B-301", "9876543213", "Tenant", "Member", demo_password),
            ("Ramesh Verma", "Gate-01", "9876543214", "Owner", "Watchman", demo_password),
        ]
        cur.executemany(
            _adapt_sql(
                "INSERT INTO members (name, flat_no, phone, residency_type, role, password_hash) VALUES (%s, %s, %s, %s, %s, %s)",
                backend,
            ),
            members,
        )

        today = date.today()
        current_month = today.strftime("%Y-%m")
        prev_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        due_this_month = today.replace(day=10).isoformat()
        due_prev_month = (today.replace(day=1) - timedelta(days=1)).replace(day=10).isoformat()

        bills = [
            (1, prev_month, 2500.00, due_prev_month, "Paid"),
            (2, prev_month, 2500.00, due_prev_month, "Paid"),
            (3, prev_month, 2500.00, due_prev_month, "Paid"),
            (4, prev_month, 2800.00, due_prev_month, "Pending"),
            (1, current_month, 2500.00, due_this_month, "Paid"),
            (2, current_month, 2500.00, due_this_month, "Pending"),
            (3, current_month, 2500.00, due_this_month, "Pending"),
            (4, current_month, 2800.00, due_this_month, "Pending"),
        ]
        cur.executemany(
            _adapt_sql(
                "INSERT INTO bills (member_id, month, amount, due_date, status) VALUES (%s, %s, %s, %s, %s)",
                backend,
            ),
            bills,
        )

        prev_paid_date = ((today.replace(day=1) - timedelta(days=1)).replace(day=10) + timedelta(days=2)).isoformat()
        payments = [
            (1, due_prev_month, "UPI", f"RCPT-{prev_month.replace('-', '')}-0001"),
            (2, due_prev_month, "Bank Transfer", f"RCPT-{prev_month.replace('-', '')}-0002"),
            (3, prev_paid_date, "Cash", f"RCPT-{prev_month.replace('-', '')}-0003"),
            (5, today.isoformat(), "UPI", f"RCPT-{current_month.replace('-', '')}-0005"),
        ]
        cur.executemany(
            _adapt_sql(
                "INSERT INTO payments (bill_id, date, mode, receipt_no) VALUES (%s, %s, %s, %s)",
                backend,
            ),
            payments,
        )

        complaints = [
            (3, "Water leakage in B-wing corridor", "Continuous dripping near the B-104 meter box since morning.", "Plumbing", "High", "In Progress", 5),
            (4, "Basement parking light flickering", "Two tube lights near slot B-12 are flickering at night.", "Electrical", "Medium", "Open", 5),
            (3, "Intercom bell not working", "Main gate intercom does not ring inside flat B-104.", "Security", "Low", "Closed", 5),
        ]
        cur.executemany(
            _adapt_sql(
                "INSERT INTO complaints (member_id, title, description, category, priority, status, assigned_to) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                backend,
            ),
            complaints,
        )

        meetings = [
            (
                "Monthly Committee & Maintenance Review",
                datetime.combine(today + timedelta(days=5), datetime.min.time()).replace(hour=18, minute=30).strftime("%Y-%m-%d %H:%M:%S"),
                "Society Clubhouse",
                "1. Review pending maintenance dues\n2. Monsoon terrace waterproofing quote\n3. CCTV camera upgrade at main gate",
                "",
                "Pending",
                1,
            ),
            (
                "Annual General Body Meeting (AGM)",
                datetime.combine(today - timedelta(days=15), datetime.min.time()).replace(hour=11, minute=0).strftime("%Y-%m-%d %H:%M:%S"),
                "Society Clubhouse",
                "1. Approve FY budget\n2. Elect new treasurer\n3. Discuss visitor parking rules",
                "Budget approved unanimously. Visitor parking passes mandatory after 10 PM.",
                "Rajesh Sharma (A-101), Meera Kulkarni (A-202), Amit Patel (B-104), Sneha Nair (B-301)",
                1,
            ),
        ]
        cur.executemany(
            _adapt_sql(
                "INSERT INTO meetings (title, date, location, agenda, minutes, attendance, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                backend,
            ),
            meetings,
        )

        notices = [
            ("Water Tank Cleaning Scheduled", "Overhead water tanks will be cleaned this Sunday from 10:00 AM to 2:00 PM. Please store water in advance.", today.isoformat(), 1, 1),
            ("Monthly Maintenance Due Reminder", "Members are requested to clear monthly maintenance dues before the 10th to avoid late fees.", (today - timedelta(days=3)).isoformat(), 0, 1),
        ]
        cur.executemany(
            _adapt_sql(
                "INSERT INTO notices (title, content, date, is_important, posted_by) VALUES (%s, %s, %s, %s, %s)",
                backend,
            ),
            notices,
        )

        expenses = [
            ("Watchman & Housekeeping Salaries", 18500.00, today.replace(day=1).isoformat(), "Staff Salary", "Monthly salary payout for security and cleaning staff.", 2),
            ("Common Area Electricity Bill", 4200.00, today.replace(day=5).isoformat(), "Utilities", "Lift, corridor, and water pump electricity charges.", 2),
            ("Main Gate CCTV Servicing", 1800.00, (today.replace(day=1) - timedelta(days=10)).isoformat(), "Repairs", "Replaced faulty power adapter on gate camera #2.", 2),
        ]
        cur.executemany(
            _adapt_sql(
                "INSERT INTO expenses (title, amount, date, category, notes, recorded_by) VALUES (%s, %s, %s, %s, %s, %s)",
                backend,
            ),
            expenses,
        )

        conn.commit()
        return backend
