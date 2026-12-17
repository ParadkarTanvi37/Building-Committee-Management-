"""Building Committee Management System - Flask Application."""

from datetime import date, datetime
from functools import wraps
from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
import pymysql
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import close_db, execute_commit, get_db, query_all, query_one

app = Flask(__name__)
app.config.from_object(Config)
app.teardown_appcontext(close_db)

VALID_ROLES = ("Admin", "Treasurer", "Member", "Watchman")
RESIDENCY_TYPES = ("Owner", "Tenant")
PAYMENT_MODES = ("UPI", "Bank Transfer", "Cash", "Cheque", "Card")
COMPLAINT_CATEGORIES = (
    "Plumbing",
    "Electrical",
    "Security",
    "Cleanliness",
    "Lift/Common Area",
    "Other",
)
COMPLAINT_PRIORITIES = ("Low", "Medium", "High", "Urgent")
COMPLAINT_STATUSES = ("Open", "In Progress", "Closed")
EXPENSE_CATEGORIES = (
    "Maintenance",
    "Utilities",
    "Staff Salary",
    "Security",
    "Repairs",
    "Events",
    "Other",
)


@app.before_request
def load_logged_in_user():
    """Load the logged-in member from session on each request."""
    member_id = session.get("member_id")
    g.user = None
    if member_id is not None and request.endpoint != "static":
        try:
            g.user = query_one(
                "SELECT member_id, name, flat_no, phone, residency_type, role FROM members WHERE member_id = %s",
                (member_id,),
            )
            if g.user is None:
                session.clear()
        except pymysql.MySQLError:
            g.user = None


@app.context_processor
def inject_globals():
    """Make common values available to all Jinja2 templates."""
    return {
        "current_user": g.user,
        "society_name": Config.SOCIETY_NAME,
        "today_iso": date.today().isoformat(),
        "current_month": date.today().strftime("%Y-%m"),
    }


def login_required(view):
    """Require an authenticated member."""
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def roles_required(*allowed_roles):
    """Restrict access to specific user roles."""
    def decorator(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login"))
            if g.user["role"] not in allowed_roles:
                flash("You do not have permission to perform that action.", "danger")
                return redirect(url_for("dashboard"))
            return view(**kwargs)

        return wrapped_view

    return decorator


@app.errorhandler(pymysql.MySQLError)
def handle_mysql_error(err):
    """Show a helpful error page if MySQL is unreachable or uninitialized."""
    return (
        render_template(
            "db_error.html",
            error_message=str(err),
            mysql_host=Config.MYSQL_HOST,
            mysql_port=Config.MYSQL_PORT,
            mysql_db=Config.MYSQL_DB,
        ),
        500,
    )


# ---------------------------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        user = query_one(
            "SELECT member_id, name, role, password_hash FROM members WHERE phone = %s",
            (phone,),
        )
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["member_id"] = user["member_id"]
            flash(f"Welcome back, {user['name']} ({user['role']})!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid phone number or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current_pw = request.form.get("current_password", "")
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")

        user = query_one(
            "SELECT password_hash FROM members WHERE member_id = %s",
            (g.user["member_id"],),
        )
        if not user or not check_password_hash(user["password_hash"], current_pw):
            flash("Current password is incorrect.", "danger")
        elif len(new_pw) < 6:
            flash("New password must be at least 6 characters long.", "danger")
        elif new_pw != confirm_pw:
            flash("New passwords do not match.", "danger")
        else:
            execute_commit(
                "UPDATE members SET password_hash = %s WHERE member_id = %s",
                (generate_password_hash(new_pw), g.user["member_id"]),
            )
            flash("Password updated successfully.", "success")
            return redirect(url_for("dashboard"))

    return render_template("change_password.html")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.route("/")
@login_required
def dashboard():
    stats = {
        "total_members": query_one("SELECT COUNT(*) AS cnt FROM members")["cnt"],
        "collected_dues": float(
            query_one("SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE status = 'Paid'")["total"]
        ),
        "pending_dues": float(
            query_one("SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE status = 'Pending'")["total"]
        ),
        "open_complaints": query_one(
            "SELECT COUNT(*) AS cnt FROM complaints WHERE status IN ('Open', 'In Progress')"
        )["cnt"],
    }

    my_pending_bills = []
    assigned_complaints = []

    if g.user["role"] == "Member":
        my_pending_bills = query_all(
            """
            SELECT bill_id, `month`, amount, due_date, status
            FROM bills
            WHERE member_id = %s AND status = 'Pending'
            ORDER BY due_date ASC
            """,
            (g.user["member_id"],),
        )
    elif g.user["role"] == "Watchman":
        assigned_complaints = query_all(
            """
            SELECT c.complaint_id, c.title, c.category, c.priority, c.status,
                   m.name AS member_name, m.flat_no
            FROM complaints c
            JOIN members m ON c.member_id = m.member_id
            WHERE c.assigned_to = %s AND c.status != 'Closed'
            ORDER BY FIELD(c.priority, 'Urgent', 'High', 'Medium', 'Low'), c.created_at DESC
            """,
            (g.user["member_id"],),
        )

    recent_notices = query_all(
        """
        SELECT n.notice_id, n.title, n.content, n.`date`, n.is_important,
               m.name AS posted_by_name
        FROM notices n
        LEFT JOIN members m ON n.posted_by = m.member_id
        ORDER BY n.is_important DESC, n.`date` DESC, n.notice_id DESC
        LIMIT 4
        """
    )

    upcoming_meetings = query_all(
        """
        SELECT meeting_id, title, `date`, location
        FROM meetings
        WHERE `date` >= NOW()
        ORDER BY `date` ASC
        LIMIT 3
        """
    )

    return render_template(
        "dashboard.html",
        stats=stats,
        my_pending_bills=my_pending_bills,
        assigned_complaints=assigned_complaints,
        recent_notices=recent_notices,
        upcoming_meetings=upcoming_meetings,
    )


# ---------------------------------------------------------------------------
# Member Management
# ---------------------------------------------------------------------------

@app.route("/members")
@login_required
def members_list():
    search = request.args.get("q", "").strip()
    role_filter = request.args.get("role", "").strip()

    sql = "SELECT member_id, name, flat_no, phone, residency_type, role, created_at FROM members WHERE 1=1"
    params = []

    if search:
        sql += " AND (name LIKE %s OR flat_no LIKE %s OR phone LIKE %s)"
        like = f"%{search}%"
        params.extend([like, like, like])

    if role_filter in VALID_ROLES:
        sql += " AND role = %s"
        params.append(role_filter)

    sql += " ORDER BY flat_no ASC, name ASC"
    members = query_all(sql, tuple(params))

    return render_template(
        "members.html",
        members=members,
        search=search,
        role_filter=role_filter,
        roles=VALID_ROLES,
        residency_types=RESIDENCY_TYPES,
    )


@app.route("/members/add", methods=["POST"])
@roles_required("Admin")
def member_add():
    name = request.form.get("name", "").strip()
    flat_no = request.form.get("flat_no", "").strip()
    phone = request.form.get("phone", "").strip()
    residency_type = request.form.get("residency_type", "Owner")
    role = request.form.get("role", "Member")
    password = request.form.get("password", "").strip() or "password123"

    if not name or not flat_no or not phone:
        flash("Name, Flat No, and Phone are required.", "danger")
        return redirect(url_for("members_list"))

    if residency_type not in RESIDENCY_TYPES or role not in VALID_ROLES:
        flash("Invalid residency type or role selected.", "danger")
        return redirect(url_for("members_list"))

    existing = query_one("SELECT member_id FROM members WHERE phone = %s", (phone,))
    if existing:
        flash(f"Phone number {phone} is already registered.", "danger")
        return redirect(url_for("members_list"))

    execute_commit(
        """
        INSERT INTO members (name, flat_no, phone, residency_type, role, password_hash)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (name, flat_no, phone, residency_type, role, generate_password_hash(password)),
    )
    flash(f"Member {name} ({flat_no}) added successfully.", "success")
    return redirect(url_for("members_list"))


@app.route("/members/<int:member_id>/edit", methods=["GET", "POST"])
@roles_required("Admin")
def member_edit(member_id):
    member = query_one(
        "SELECT member_id, name, flat_no, phone, residency_type, role FROM members WHERE member_id = %s",
        (member_id,),
    )
    if member is None:
        abort(404)

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        flat_no = request.form.get("flat_no", "").strip()
        phone = request.form.get("phone", "").strip()
        residency_type = request.form.get("residency_type", "Owner")
        role = request.form.get("role", "Member")
        new_password = request.form.get("new_password", "").strip()

        if not name or not flat_no or not phone:
            flash("Name, Flat No, and Phone are required.", "danger")
            return render_template(
                "member_edit.html",
                member=member,
                roles=VALID_ROLES,
                residency_types=RESIDENCY_TYPES,
            )

        if residency_type not in RESIDENCY_TYPES or role not in VALID_ROLES:
            flash("Invalid residency type or role selected.", "danger")
            return render_template(
                "member_edit.html",
                member=member,
                roles=VALID_ROLES,
                residency_types=RESIDENCY_TYPES,
            )

        dup = query_one(
            "SELECT member_id FROM members WHERE phone = %s AND member_id != %s",
            (phone, member_id),
        )
        if dup:
            flash(f"Phone number {phone} belongs to another member.", "danger")
            return render_template(
                "member_edit.html",
                member=member,
                roles=VALID_ROLES,
                residency_types=RESIDENCY_TYPES,
            )

        if new_password:
            execute_commit(
                """
                UPDATE members
                SET name = %s, flat_no = %s, phone = %s, residency_type = %s, role = %s, password_hash = %s
                WHERE member_id = %s
                """,
                (name, flat_no, phone, residency_type, role, generate_password_hash(new_password), member_id),
            )
        else:
            execute_commit(
                """
                UPDATE members
                SET name = %s, flat_no = %s, phone = %s, residency_type = %s, role = %s
                WHERE member_id = %s
                """,
                (name, flat_no, phone, residency_type, role, member_id),
            )

        flash(f"Member {name} updated successfully.", "success")
        return redirect(url_for("members_list"))

    return render_template(
        "member_edit.html",
        member=member,
        roles=VALID_ROLES,
        residency_types=RESIDENCY_TYPES,
    )


@app.route("/members/<int:member_id>/delete", methods=["POST"])
@roles_required("Admin")
def member_delete(member_id):
    if member_id == g.user["member_id"]:
        flash("You cannot delete your own logged-in account.", "danger")
        return redirect(url_for("members_list"))

    execute_commit("DELETE FROM members WHERE member_id = %s", (member_id,))
    flash("Member removed.", "info")
    return redirect(url_for("members_list"))


# ---------------------------------------------------------------------------
# Billing & Payments
# ---------------------------------------------------------------------------

@app.route("/bills")
@roles_required("Admin", "Treasurer", "Member")
def bills_list():
    month_filter = request.args.get("month", "").strip()
    status_filter = request.args.get("status", "").strip()

    sql = """
        SELECT b.bill_id, b.member_id, b.`month`, b.amount, b.due_date, b.status,
               m.name AS member_name, m.flat_no, m.residency_type,
               p.payment_id, p.`date` AS payment_date, p.`mode` AS payment_mode, p.receipt_no
        FROM bills b
        JOIN members m ON b.member_id = m.member_id
        LEFT JOIN payments p ON b.bill_id = p.bill_id
        WHERE 1=1
    """
    params = []

    if g.user["role"] == "Member":
        sql += " AND b.member_id = %s"
        params.append(g.user["member_id"])

    if month_filter:
        sql += " AND b.`month` = %s"
        params.append(month_filter)

    if status_filter in ("Pending", "Paid"):
        sql += " AND b.status = %s"
        params.append(status_filter)

    sql += " ORDER BY b.`month` DESC, m.flat_no ASC"
    bills = query_all(sql, tuple(params))

    total_paid = sum(float(b["amount"]) for b in bills if b["status"] == "Paid")
    total_pending = sum(float(b["amount"]) for b in bills if b["status"] == "Pending")

    residents = []
    if g.user["role"] in ("Admin", "Treasurer"):
        residents = query_all(
            "SELECT member_id, name, flat_no, role FROM members WHERE role != 'Watchman' ORDER BY flat_no ASC"
        )

    return render_template(
        "bills.html",
        bills=bills,
        residents=residents,
        month_filter=month_filter,
        status_filter=status_filter,
        total_paid=total_paid,
        total_pending=total_pending,
        payment_modes=PAYMENT_MODES,
    )


@app.route("/bills/generate", methods=["POST"])
@roles_required("Admin", "Treasurer")
def bills_generate():
    month = request.form.get("month", "").strip()
    amount_raw = request.form.get("amount", "").strip()
    due_date = request.form.get("due_date", "").strip()
    target = request.form.get("target", "all").strip()

    try:
        amount = float(amount_raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        flash("Please enter a valid positive maintenance amount.", "danger")
        return redirect(url_for("bills_list"))

    if not month or not due_date:
        flash("Billing month and due date are required.", "danger")
        return redirect(url_for("bills_list"))

    if target == "all":
        members = query_all("SELECT member_id FROM members WHERE role != 'Watchman'")
        target_ids = [m["member_id"] for m in members]
    else:
        try:
            target_ids = [int(target)]
        except ValueError:
            flash("Invalid member selection.", "danger")
            return redirect(url_for("bills_list"))

    created_count = 0
    skipped_count = 0
    db = get_db()
    with db.cursor() as cur:
        for mid in target_ids:
            cur.execute(
                "SELECT bill_id FROM bills WHERE member_id = %s AND `month` = %s",
                (mid, month),
            )
            if cur.fetchone():
                skipped_count += 1
                continue
            cur.execute(
                """
                INSERT INTO bills (member_id, `month`, amount, due_date, status)
                VALUES (%s, %s, %s, %s, 'Pending')
                """,
                (mid, month, amount, due_date),
            )
            created_count += 1
    db.commit()

    flash(
        f"Generated {created_count} bill(s) for {month}."
        + (f" Skipped {skipped_count} already billed." if skipped_count else ""),
        "success" if created_count else "info",
    )
    return redirect(url_for("bills_list", month=month))


@app.route("/bills/<int:bill_id>/pay", methods=["POST"])
@roles_required("Admin", "Treasurer", "Member")
def bill_pay(bill_id):
    bill = query_one(
        "SELECT bill_id, member_id, `month`, amount, status FROM bills WHERE bill_id = %s",
        (bill_id,),
    )
    if bill is None:
        abort(404)

    if g.user["role"] == "Member" and bill["member_id"] != g.user["member_id"]:
        flash("You can only pay your own bills.", "danger")
        return redirect(url_for("bills_list"))

    if bill["status"] == "Paid":
        flash("This bill is already paid.", "info")
        return redirect(url_for("bills_list"))

    mode = request.form.get("mode", "UPI")
    if mode not in PAYMENT_MODES:
        mode = "UPI"

    payment_date = request.form.get("payment_date", "").strip() or date.today().isoformat()
    if g.user["role"] == "Member":
        payment_date = date.today().isoformat()

    receipt_no = f"RCPT-{bill['month'].replace('-', '')}-{bill_id:04d}"

    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "UPDATE bills SET status = 'Paid' WHERE bill_id = %s AND status = 'Pending'",
            (bill_id,),
        )
        if cur.rowcount == 0:
            db.rollback()
            flash("Bill was already paid.", "info")
            return redirect(url_for("bills_list"))

        cur.execute(
            """
            INSERT INTO payments (bill_id, `date`, `mode`, receipt_no)
            VALUES (%s, %s, %s, %s)
            """,
            (bill_id, payment_date, mode, receipt_no),
        )
    db.commit()

    flash(f"Payment recorded! Receipt {receipt_no} generated.", "success")
    return redirect(url_for("bill_receipt", bill_id=bill_id))


@app.route("/bills/<int:bill_id>/receipt")
@roles_required("Admin", "Treasurer", "Member")
def bill_receipt(bill_id):
    record = query_one(
        """
        SELECT b.bill_id, b.member_id, b.`month`, b.amount, b.due_date, b.status,
               m.name AS member_name, m.flat_no, m.phone, m.residency_type,
               p.payment_id, p.`date` AS payment_date, p.`mode` AS payment_mode, p.receipt_no
        FROM bills b
        JOIN members m ON b.member_id = m.member_id
        JOIN payments p ON b.bill_id = p.bill_id
        WHERE b.bill_id = %s
        """,
        (bill_id,),
    )
    if record is None:
        flash("Receipt not found for this bill.", "warning")
        return redirect(url_for("bills_list"))

    if g.user["role"] == "Member" and record["member_id"] != g.user["member_id"]:
        flash("You do not have permission to view this receipt.", "danger")
        return redirect(url_for("bills_list"))

    return render_template("receipt.html", record=record)


# ---------------------------------------------------------------------------
# Complaint Management
# ---------------------------------------------------------------------------

@app.route("/complaints")
@login_required
def complaints_list():
    status_filter = request.args.get("status", "").strip()
    priority_filter = request.args.get("priority", "").strip()

    sql = """
        SELECT c.complaint_id, c.member_id, c.title, c.description, c.category,
               c.priority, c.status, c.assigned_to, c.created_at, c.updated_at,
               m.name AS member_name, m.flat_no,
               staff.name AS assigned_name, staff.role AS assigned_role
        FROM complaints c
        JOIN members m ON c.member_id = m.member_id
        LEFT JOIN members staff ON c.assigned_to = staff.member_id
        WHERE 1=1
    """
    params = []

    if g.user["role"] == "Member":
        sql += " AND c.member_id = %s"
        params.append(g.user["member_id"])
    elif g.user["role"] == "Watchman":
        sql += " AND c.assigned_to = %s"
        params.append(g.user["member_id"])

    if status_filter in COMPLAINT_STATUSES:
        sql += " AND c.status = %s"
        params.append(status_filter)

    if priority_filter in COMPLAINT_PRIORITIES:
        sql += " AND c.priority = %s"
        params.append(priority_filter)

    sql += " ORDER BY FIELD(c.status, 'Open', 'In Progress', 'Closed'), FIELD(c.priority, 'Urgent', 'High', 'Medium', 'Low'), c.created_at DESC"
    complaints = query_all(sql, tuple(params))

    staff_members = []
    if g.user["role"] == "Admin":
        staff_members = query_all(
            "SELECT member_id, name, role, flat_no FROM members WHERE role IN ('Watchman', 'Admin') ORDER BY role DESC, name ASC"
        )

    return render_template(
        "complaints.html",
        complaints=complaints,
        staff_members=staff_members,
        status_filter=status_filter,
        priority_filter=priority_filter,
        categories=COMPLAINT_CATEGORIES,
        priorities=COMPLAINT_PRIORITIES,
        statuses=COMPLAINT_STATUSES,
    )


@app.route("/complaints/add", methods=["POST"])
@roles_required("Admin", "Treasurer", "Member")
def complaint_add():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "Other")
    priority = request.form.get("priority", "Medium")

    if not title:
        flash("Complaint title is required.", "danger")
        return redirect(url_for("complaints_list"))

    if category not in COMPLAINT_CATEGORIES:
        category = "Other"
    if priority not in COMPLAINT_PRIORITIES:
        priority = "Medium"

    execute_commit(
        """
        INSERT INTO complaints (member_id, title, description, category, priority, status)
        VALUES (%s, %s, %s, %s, %s, 'Open')
        """,
        (g.user["member_id"], title, description, category, priority),
    )
    flash("Complaint submitted successfully.", "success")
    return redirect(url_for("complaints_list"))


@app.route("/complaints/<int:complaint_id>/update", methods=["POST"])
@roles_required("Admin", "Watchman")
def complaint_update(complaint_id):
    complaint = query_one(
        "SELECT complaint_id, assigned_to FROM complaints WHERE complaint_id = %s",
        (complaint_id,),
    )
    if complaint is None:
        abort(404)

    if g.user["role"] == "Watchman" and complaint["assigned_to"] != g.user["member_id"]:
        flash("You can only update complaints assigned to you.", "danger")
        return redirect(url_for("complaints_list"))

    status = request.form.get("status", "Open")
    if status not in COMPLAINT_STATUSES:
        flash("Invalid complaint status.", "danger")
        return redirect(url_for("complaints_list"))

    if g.user["role"] == "Admin":
        assigned_raw = request.form.get("assigned_to", "").strip()
        assigned_to = int(assigned_raw) if assigned_raw.isdigit() else None
        execute_commit(
            "UPDATE complaints SET status = %s, assigned_to = %s WHERE complaint_id = %s",
            (status, assigned_to, complaint_id),
        )
    else:
        execute_commit(
            "UPDATE complaints SET status = %s WHERE complaint_id = %s",
            (status, complaint_id),
        )

    flash(f"Complaint #{complaint_id} updated.", "success")
    return redirect(url_for("complaints_list"))


# ---------------------------------------------------------------------------
# Meeting Management
# ---------------------------------------------------------------------------

@app.route("/meetings")
@login_required
def meetings_list():
    meetings = query_all(
        """
        SELECT mt.meeting_id, mt.title, mt.`date`, mt.location, mt.agenda,
               mt.minutes, mt.attendance, m.name AS created_by_name
        FROM meetings mt
        LEFT JOIN members m ON mt.created_by = m.member_id
        ORDER BY mt.`date` DESC
        """
    )

    all_members = []
    if g.user["role"] == "Admin":
        all_members = query_all(
            "SELECT member_id, name, flat_no FROM members WHERE role != 'Watchman' ORDER BY flat_no ASC"
        )

    return render_template("meetings.html", meetings=meetings, all_members=all_members)


@app.route("/meetings/add", methods=["POST"])
@roles_required("Admin")
def meeting_add():
    title = request.form.get("title", "").strip()
    date_raw = request.form.get("date", "").strip()
    location = request.form.get("location", "").strip() or "Society Clubhouse"
    agenda = request.form.get("agenda", "").strip()

    if not title or not date_raw or not agenda:
        flash("Title, date/time, and agenda are required.", "danger")
        return redirect(url_for("meetings_list"))

    try:
        meeting_dt = datetime.fromisoformat(date_raw)
    except ValueError:
        flash("Invalid meeting date/time format.", "danger")
        return redirect(url_for("meetings_list"))

    execute_commit(
        """
        INSERT INTO meetings (title, `date`, location, agenda, attendance, created_by)
        VALUES (%s, %s, %s, %s, 'Pending', %s)
        """,
        (title, meeting_dt, location, agenda, g.user["member_id"]),
    )
    flash("Meeting scheduled successfully.", "success")
    return redirect(url_for("meetings_list"))


@app.route("/meetings/<int:meeting_id>/update", methods=["POST"])
@roles_required("Admin")
def meeting_update(meeting_id):
    minutes = request.form.get("minutes", "").strip()
    selected_attendees = request.form.getlist("attendees")
    attendance_text = request.form.get("attendance_text", "").strip()

    parts = []
    if selected_attendees:
        parts.append(", ".join(selected_attendees))
    if attendance_text:
        parts.append(attendance_text)
    attendance = " | ".join(parts) if parts else "Pending"

    execute_commit(
        "UPDATE meetings SET minutes = %s, attendance = %s WHERE meeting_id = %s",
        (minutes, attendance, meeting_id),
    )
    flash("Meeting minutes and attendance saved.", "success")
    return redirect(url_for("meetings_list"))


# ---------------------------------------------------------------------------
# Notice Board
# ---------------------------------------------------------------------------

@app.route("/notices")
@login_required
def notices_list():
    notices = query_all(
        """
        SELECT n.notice_id, n.title, n.content, n.`date`, n.is_important,
               m.name AS posted_by_name, m.role AS posted_by_role
        FROM notices n
        LEFT JOIN members m ON n.posted_by = m.member_id
        ORDER BY n.is_important DESC, n.`date` DESC, n.notice_id DESC
        """
    )
    return render_template("notices.html", notices=notices)


@app.route("/notices/add", methods=["POST"])
@roles_required("Admin")
def notice_add():
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    notice_date = request.form.get("date", "").strip() or date.today().isoformat()
    is_important = 1 if request.form.get("is_important") == "on" else 0

    if not title or not content:
        flash("Notice title and message are required.", "danger")
        return redirect(url_for("notices_list"))

    execute_commit(
        """
        INSERT INTO notices (title, content, `date`, is_important, posted_by)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (title, content, notice_date, is_important, g.user["member_id"]),
    )
    flash("Notice posted to the Notice Board.", "success")
    return redirect(url_for("notices_list"))


@app.route("/notices/<int:notice_id>/delete", methods=["POST"])
@roles_required("Admin")
def notice_delete(notice_id):
    execute_commit("DELETE FROM notices WHERE notice_id = %s", (notice_id,))
    flash("Notice deleted.", "info")
    return redirect(url_for("notices_list"))


# ---------------------------------------------------------------------------
# Expense & Fund Management + Monthly Income-Expense Reports
# ---------------------------------------------------------------------------

@app.route("/expenses")
@login_required
def expenses_list():
    month_filter = request.args.get("month", "").strip()
    category_filter = request.args.get("category", "").strip()

    sql = """
        SELECT e.expense_id, e.title, e.amount, e.`date`, e.category, e.notes,
               m.name AS recorded_by_name
        FROM expenses e
        LEFT JOIN members m ON e.recorded_by = m.member_id
        WHERE 1=1
    """
    params = []

    if month_filter:
        sql += " AND DATE_FORMAT(e.`date`, '%%Y-%%m') = %s"
        params.append(month_filter)

    if category_filter in EXPENSE_CATEGORIES:
        sql += " AND e.category = %s"
        params.append(category_filter)

    sql += " ORDER BY e.`date` DESC, e.expense_id DESC"
    expenses = query_all(sql, tuple(params))
    filtered_expense_total = sum(float(e["amount"]) for e in expenses)

    # Monthly Income vs Expense report
    income_rows = query_all(
        """
        SELECT DATE_FORMAT(p.`date`, '%Y-%m') AS ym, COALESCE(SUM(b.amount), 0) AS income
        FROM payments p
        JOIN bills b ON p.bill_id = b.bill_id
        GROUP BY ym
        """
    )
    expense_rows = query_all(
        """
        SELECT DATE_FORMAT(`date`, '%Y-%m') AS ym, COALESCE(SUM(amount), 0) AS expense
        FROM expenses
        GROUP BY ym
        """
    )

    income_map = {r["ym"]: float(r["income"]) for r in income_rows if r["ym"]}
    expense_map = {r["ym"]: float(r["expense"]) for r in expense_rows if r["ym"]}
    all_months = sorted(set(income_map.keys()) | set(expense_map.keys()), reverse=True)

    monthly_report = []
    for ym in all_months:
        inc = income_map.get(ym, 0.0)
        exp = expense_map.get(ym, 0.0)
        monthly_report.append(
            {
                "month": ym,
                "income": inc,
                "expense": exp,
                "net": inc - exp,
            }
        )

    total_income = sum(income_map.values())
    total_expense = sum(expense_map.values())
    fund_balance = total_income - total_expense

    category_breakdown = query_all(
        """
        SELECT category, COALESCE(SUM(amount), 0) AS total
        FROM expenses
        GROUP BY category
        ORDER BY total DESC
        """
    )

    return render_template(
        "expenses.html",
        expenses=expenses,
        filtered_expense_total=filtered_expense_total,
        monthly_report=monthly_report,
        category_breakdown=category_breakdown,
        total_income=total_income,
        total_expense=total_expense,
        fund_balance=fund_balance,
        month_filter=month_filter,
        category_filter=category_filter,
        categories=EXPENSE_CATEGORIES,
    )


@app.route("/expenses/add", methods=["POST"])
@roles_required("Admin", "Treasurer")
def expense_add():
    title = request.form.get("title", "").strip()
    amount_raw = request.form.get("amount", "").strip()
    expense_date = request.form.get("date", "").strip() or date.today().isoformat()
    category = request.form.get("category", "Maintenance")
    notes = request.form.get("notes", "").strip()

    if not title:
        flash("Expense title is required.", "danger")
        return redirect(url_for("expenses_list"))

    try:
        amount = float(amount_raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        flash("Please enter a valid positive amount.", "danger")
        return redirect(url_for("expenses_list"))

    if category not in EXPENSE_CATEGORIES:
        category = "Other"

    execute_commit(
        """
        INSERT INTO expenses (title, amount, `date`, category, notes, recorded_by)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (title, amount, expense_date, category, notes, g.user["member_id"]),
    )
    flash("Expense recorded successfully.", "success")
    return redirect(url_for("expenses_list"))


@app.route("/expenses/<int:expense_id>/delete", methods=["POST"])
@roles_required("Admin", "Treasurer")
def expense_delete(expense_id):
    execute_commit("DELETE FROM expenses WHERE expense_id = %s", (expense_id,))
    flash("Expense entry deleted.", "info")
    return redirect(url_for("expenses_list"))


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
