"""Initialize the MySQL database schema and populate demo data."""

from datetime import date, datetime, timedelta
from pathlib import Path
import pymysql
from werkzeug.security import generate_password_hash
from config import Config


def init_database():
    schema_path = Path(__file__).parent / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")

    # Connect without selecting database first so CREATE DATABASE runs cleanly
    conn = pymysql.connect(
        host=Config.MYSQL_HOST,
        port=Config.MYSQL_PORT,
        user=Config.MYSQL_USER,
        password=Config.MYSQL_PASSWORD,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )

    try:
        with conn.cursor() as cur:
            for statement in [s.strip() for s in schema_sql.split(";") if s.strip()]:
                cur.execute(statement)

            cur.execute(f"USE `{Config.MYSQL_DB}`")
            cur.execute("SELECT COUNT(*) AS cnt FROM members")
            if cur.fetchone()["cnt"] > 0:
                print("Database already contains data. Skipping seed.")
                return

            demo_password = generate_password_hash("password123")

            members = [
                ("Rajesh Sharma", "A-101", "9876543210", "Owner", "Admin", demo_password),
                ("Meera Kulkarni", "A-202", "9876543211", "Owner", "Treasurer", demo_password),
                ("Amit Patel", "B-104", "9876543212", "Owner", "Member", demo_password),
                ("Sneha Nair", "B-301", "9876543213", "Tenant", "Member", demo_password),
                ("Ramesh Verma", "Gate-01", "9876543214", "Owner", "Watchman", demo_password),
            ]
            cur.executemany(
                """
                INSERT INTO members (name, flat_no, phone, residency_type, role, password_hash)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                members,
            )

            today = date.today()
            current_month = today.strftime("%Y-%m")
            prev_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
            due_this_month = today.replace(day=10)
            due_prev_month = (today.replace(day=1) - timedelta(days=1)).replace(day=10)

            # Bills for residents (members 1..4)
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
                """
                INSERT INTO bills (member_id, `month`, amount, due_date, status)
                VALUES (%s, %s, %s, %s, %s)
                """,
                bills,
            )

            # Payments for the Paid bills (bill_ids 1, 2, 3, 5)
            payments = [
                (1, due_prev_month, "UPI", f"RCPT-{prev_month.replace('-', '')}-0001"),
                (2, due_prev_month, "Bank Transfer", f"RCPT-{prev_month.replace('-', '')}-0002"),
                (3, due_prev_month + timedelta(days=2), "Cash", f"RCPT-{prev_month.replace('-', '')}-0003"),
                (5, today, "UPI", f"RCPT-{current_month.replace('-', '')}-0005"),
            ]
            cur.executemany(
                """
                INSERT INTO payments (bill_id, `date`, `mode`, receipt_no)
                VALUES (%s, %s, %s, %s)
                """,
                payments,
            )

            # Complaints
            complaints = [
                (
                    3,
                    "Water leakage in B-wing corridor",
                    "Continuous dripping near the B-104 meter box since morning.",
                    "Plumbing",
                    "High",
                    "In Progress",
                    5,
                ),
                (
                    4,
                    "Basement parking light flickering",
                    "Two tube lights near slot B-12 are flickering at night.",
                    "Electrical",
                    "Medium",
                    "Open",
                    5,
                ),
                (
                    3,
                    "Intercom bell not working",
                    "Main gate intercom does not ring inside flat B-104.",
                    "Security",
                    "Low",
                    "Closed",
                    5,
                ),
            ]
            cur.executemany(
                """
                INSERT INTO complaints (member_id, title, description, category, priority, status, assigned_to)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                complaints,
            )

            # Meetings
            meetings = [
                (
                    "Monthly Committee & Maintenance Review",
                    datetime.combine(today + timedelta(days=5), datetime.min.time()).replace(hour=18, minute=30),
                    "Society Clubhouse",
                    "1. Review pending maintenance dues\n2. Monsoon terrace waterproofing quote\n3. CCTV camera upgrade at main gate",
                    "",
                    "Pending",
                    1,
                ),
                (
                    "Annual General Body Meeting (AGM)",
                    datetime.combine(today - timedelta(days=15), datetime.min.time()).replace(hour=11, minute=0),
                    "Society Clubhouse",
                    "1. Approve FY budget\n2. Elect new treasurer\n3. Discuss visitor parking rules",
                    "Budget approved unanimously. Visitor parking passes mandatory after 10 PM.",
                    "Rajesh Sharma (A-101), Meera Kulkarni (A-202), Amit Patel (B-104), Sneha Nair (B-301)",
                    1,
                ),
            ]
            cur.executemany(
                """
                INSERT INTO meetings (title, `date`, location, agenda, minutes, attendance, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                meetings,
            )

            # Notices
            notices = [
                (
                    "Water Tank Cleaning Scheduled",
                    "Overhead water tanks will be cleaned this Sunday from 10:00 AM to 2:00 PM. Please store water in advance.",
                    today,
                    True,
                    1,
                ),
                (
                    "Monthly Maintenance Due Reminder",
                    "Members are requested to clear monthly maintenance dues before the 10th to avoid late fees.",
                    today - timedelta(days=3),
                    False,
                    1,
                ),
            ]
            cur.executemany(
                """
                INSERT INTO notices (title, content, `date`, is_important, posted_by)
                VALUES (%s, %s, %s, %s, %s)
                """,
                notices,
            )

            # Expenses
            expenses = [
                (
                    "Watchman & Housekeeping Salaries",
                    18500.00,
                    today.replace(day=1),
                    "Staff Salary",
                    "Monthly salary payout for security and cleaning staff.",
                    2,
                ),
                (
                    "Common Area Electricity Bill",
                    4200.00,
                    today.replace(day=5),
                    "Utilities",
                    "Lift, corridor, and water pump electricity charges.",
                    2,
                ),
                (
                    "Main Gate CCTV Servicing",
                    1800.00,
                    (today.replace(day=1) - timedelta(days=10)),
                    "Repairs",
                    "Replaced faulty power adapter on gate camera #2.",
                    2,
                ),
            ]
            cur.executemany(
                """
                INSERT INTO expenses (title, amount, `date`, category, notes, recorded_by)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                expenses,
            )

            print("Database initialized and seeded successfully!")
            print("Demo logins (password for all: password123):")
            print("  Admin / Secretary : 9876543210")
            print("  Treasurer         : 9876543211")
            print("  Member (Owner)    : 9876543212")
            print("  Member (Tenant)   : 9876543213")
            print("  Watchman / Staff  : 9876543214")
    finally:
        conn.close()


if __name__ == "__main__":
    init_database()
