"""Building Committee Management System — Streamlit Web App."""

from datetime import date, datetime, time
import streamlit as st
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from streamlit_db import (
    ensure_initialized,
    execute_commit,
    get_conn,
    query_all,
    query_one,
)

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

st.set_page_config(
    page_title=Config.SOCIETY_NAME,
    page_icon="🏢",
    layout="wide",
)

BACKEND = ensure_initialized()


def fmt_date(val):
    if val is None:
        return ""
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    return str(val)[:10]


def fmt_datetime(val):
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.strftime("%d %b %Y, %I:%M %p")
    try:
        dt = datetime.fromisoformat(str(val).replace(" ", "T")[:19])
        return dt.strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return str(val)


def pay_bill_transaction(bill_id, payment_date_str, mode):
    """Mark a pending bill as Paid and insert its Payment receipt."""
    bill = query_one(
        "SELECT bill_id, `month`, status FROM bills WHERE bill_id = %s",
        (bill_id,),
    )
    if not bill or bill["status"] == "Paid":
        return None

    receipt_no = f"RCPT-{bill['month'].replace('-', '')}-{bill_id:04d}"
    with get_conn() as (conn, backend):
        cur = conn.cursor()
        sql_upd = "UPDATE bills SET status = 'Paid' WHERE bill_id = %s AND status = 'Pending'"
        sql_ins = "INSERT INTO payments (bill_id, `date`, `mode`, receipt_no) VALUES (%s, %s, %s, %s)"
        if backend == "sqlite":
            sql_upd = sql_upd.replace("%s", "?")
            sql_ins = sql_ins.replace("%s", "?")

        cur.execute(sql_upd, (bill_id,))
        if cur.rowcount == 0:
            conn.rollback()
            return None
        cur.execute(sql_ins, (bill_id, payment_date_str, mode, receipt_no))
        conn.commit()
    return receipt_no


def build_receipt_html(rec):
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>Receipt {rec['receipt_no']}</title>
<style>
  body {{ font-family: Arial, sans-serif; padding: 24px; color: #1e293b; }}
  .box {{ max-width: 640px; margin: auto; border: 2px solid #cbd5e1; border-radius: 10px; padding: 24px; }}
  h2 {{ margin: 0 0 4px; text-align: center; }}
  .sub {{ text-align: center; color: #64748b; margin-bottom: 18px; border-bottom: 2px dashed #cbd5e1; padding-bottom: 12px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  td {{ padding: 8px 4px; border-bottom: 1px solid #e2e8f0; }}
  .label {{ color: #64748b; font-size: 13px; }}
  .val {{ font-weight: bold; text-align: right; }}
</style>
</head>
<body>
  <div class="box">
    <h2>{Config.SOCIETY_NAME}</h2>
    <div class="sub">OFFICIAL MAINTENANCE PAYMENT RECEIPT</div>
    <table>
      <tr><td class="label">Receipt Number</td><td class="val">{rec['receipt_no']}</td></tr>
      <tr><td class="label">Payment Date</td><td class="val">{fmt_date(rec['payment_date'])}</td></tr>
      <tr><td class="label">Member Name</td><td class="val">{rec['member_name']}</td></tr>
      <tr><td class="label">Flat No &amp; Type</td><td class="val">{rec['flat_no']} ({rec['residency_type']})</td></tr>
      <tr><td class="label">Billing Month</td><td class="val">{rec['month']}</td></tr>
      <tr><td class="label">Payment Mode</td><td class="val">{rec['payment_mode']}</td></tr>
      <tr><td class="label">Amount Paid</td><td class="val">&#8377;{float(rec['amount']):.2f}</td></tr>
      <tr><td class="label">Status</td><td class="val">PAID IN FULL</td></tr>
    </table>
  </div>
</body>
</html>"""


def render_login():
    st.title("🏢 Building Committee Management System")
    st.caption(Config.SOCIETY_NAME)

    col1, col2 = st.columns([1, 1], gap="large")
    with col1:
        st.subheader("Sign In")
        with st.form("login_form"):
            phone = st.text_input("Registered Phone Number", placeholder="e.g. 9876543210")
            password = st.text_input("Password", type="password", placeholder="Enter password")
            submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

        if submitted:
            user = query_one(
                "SELECT member_id, name, flat_no, phone, residency_type, role, password_hash FROM members WHERE phone = %s",
                (phone.strip(),),
            )
            if user and check_password_hash(user["password_hash"], password):
                st.session_state["member_id"] = user["member_id"]
                st.rerun()
            else:
                st.error("Invalid phone number or password.")

    with col2:
        st.subheader("Demo Login Accounts")
        st.info("Default password for all demo accounts: **`password123`**")
        st.table(
            [
                {"Role": "Admin / Secretary", "Name": "Rajesh Sharma", "Flat": "A-101", "Phone": "9876543210"},
                {"Role": "Treasurer", "Name": "Meera Kulkarni", "Flat": "A-202", "Phone": "9876543211"},
                {"Role": "Member (Owner)", "Name": "Amit Patel", "Flat": "B-104", "Phone": "9876543212"},
                {"Role": "Member (Tenant)", "Name": "Sneha Nair", "Flat": "B-301", "Phone": "9876543213"},
                {"Role": "Watchman / Staff", "Name": "Ramesh Verma", "Flat": "Gate-01", "Phone": "9876543214"},
            ]
        )


def render_dashboard(user):
    st.title("📊 Society Dashboard")
    st.caption(f"Welcome, **{user['name']}** · Flat {user['flat_no']} ({user['role']})")

    total_members = query_one("SELECT COUNT(*) AS cnt FROM members")["cnt"]
    collected_dues = float(
        query_one("SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE status = 'Paid'")["total"]
    )
    pending_dues = float(
        query_one("SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE status = 'Pending'")["total"]
    )
    active_complaints = query_one(
        "SELECT COUNT(*) AS cnt FROM complaints WHERE status IN ('Open', 'In Progress')"
    )["cnt"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Members", total_members)
    c2.metric("Collected Dues", f"₹{collected_dues:,.2f}")
    c3.metric("Pending Dues", f"₹{pending_dues:,.2f}")
    c4.metric("Active Complaints", active_complaints)

    if user["role"] == "Member":
        st.subheader("Your Pending Maintenance Bills")
        my_bills = query_all(
            "SELECT bill_id, `month`, amount, due_date FROM bills WHERE member_id = %s AND status = 'Pending' ORDER BY due_date ASC",
            (user["member_id"],),
        )
        if my_bills:
            for b in my_bills:
                with st.container(border=True):
                    b1, b2, b3, b4 = st.columns([2, 2, 2, 2])
                    b1.write(f"**Month:** {b['month']}")
                    b2.write(f"**Amount:** ₹{float(b['amount']):,.2f}")
                    b3.write(f"**Due:** {fmt_date(b['due_date'])}")
                    mode = b4.selectbox("Mode", PAYMENT_MODES, key=f"dash_mode_{b['bill_id']}")
                    if b4.button("Pay Now", key=f"dash_pay_{b['bill_id']}", type="primary"):
                        rcpt = pay_bill_transaction(b["bill_id"], date.today().isoformat(), mode)
                        if rcpt:
                            st.success(f"Paid! Receipt: {rcpt}")
                            st.rerun()
        else:
            st.success("You have no pending maintenance bills.")

    if user["role"] == "Watchman":
        st.subheader("Complaints Assigned to You")
        assigned = query_all(
            """
            SELECT c.complaint_id, c.title, c.category, c.priority, c.status, m.name AS member_name, m.flat_no
            FROM complaints c
            JOIN members m ON c.member_id = m.member_id
            WHERE c.assigned_to = %s AND c.status != 'Closed'
            """,
            (user["member_id"],),
        )
        if assigned:
            for comp in assigned:
                with st.container(border=True):
                    st.write(f"**#{comp['complaint_id']} {comp['title']}** · Flat {comp['flat_no']} ({comp['member_name']})")
                    st.caption(f"Category: {comp['category']} | Priority: {comp['priority']} | Status: {comp['status']}")
                    new_status = st.selectbox(
                        "Update Status",
                        COMPLAINT_STATUSES,
                        index=COMPLAINT_STATUSES.index(comp["status"]),
                        key=f"dash_comp_st_{comp['complaint_id']}",
                    )
                    if st.button("Save Status", key=f"dash_comp_save_{comp['complaint_id']}"):
                        execute_commit(
                            "UPDATE complaints SET status = %s WHERE complaint_id = %s",
                            (new_status, comp["complaint_id"]),
                        )
                        st.success("Complaint status updated.")
                        st.rerun()
        else:
            st.info("No active complaints assigned to you.")

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("📌 Recent Notice Board")
        notices = query_all(
            """
            SELECT n.title, n.content, n.`date`, n.is_important, m.name AS posted_by_name
            FROM notices n
            LEFT JOIN members m ON n.posted_by = m.member_id
            ORDER BY n.is_important DESC, n.`date` DESC, n.notice_id DESC
            LIMIT 4
            """
        )
        if notices:
            for n in notices:
                badge = "🔴 **IMPORTANT** · " if n["is_important"] else ""
                with st.container(border=True):
                    st.markdown(f"{badge}**{n['title']}**")
                    st.caption(f"{fmt_date(n['date'])} · By {n['posted_by_name'] or 'Committee'}")
                    st.write(n["content"])
        else:
            st.info("No notices posted yet.")

    with right:
        st.subheader("📅 Upcoming Meetings")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        meetings = query_all("SELECT title, `date`, location FROM meetings ORDER BY `date` ASC")
        upcoming = [mt for mt in meetings if str(mt["date"])[:19] >= now_str][:3]
        if upcoming:
            for mt in upcoming:
                with st.container(border=True):
                    st.write(f"**{mt['title']}**")
                    st.caption(f"{fmt_datetime(mt['date'])} · {mt['location']}")
        else:
            st.info("No upcoming meetings scheduled.")


def render_members(user):
    st.title("👥 Member Management")

    if user["role"] == "Admin":
        with st.expander("➕ Add New Member / Staff"):
            with st.form("add_member_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                name = c1.text_input("Full Name")
                flat_no = c2.text_input("Flat / Unit No")
                phone = c3.text_input("Phone (Login ID)")
                c4, c5, c6 = st.columns(3)
                residency = c4.selectbox("Owner / Tenant", RESIDENCY_TYPES)
                role = c5.selectbox("Role", VALID_ROLES, index=2)
                pw = c6.text_input("Initial Password", type="password", placeholder="Default: password123")
                if st.form_submit_button("Add Member", type="primary"):
                    if not name.strip() or not flat_no.strip() or not phone.strip():
                        st.error("Name, Flat No, and Phone are required.")
                    elif query_one("SELECT member_id FROM members WHERE phone = %s", (phone.strip(),)):
                        st.error(f"Phone {phone.strip()} is already registered.")
                    else:
                        execute_commit(
                            "INSERT INTO members (name, flat_no, phone, residency_type, role, password_hash) VALUES (%s, %s, %s, %s, %s, %s)",
                            (
                                name.strip(),
                                flat_no.strip(),
                                phone.strip(),
                                residency,
                                role,
                                generate_password_hash(pw.strip() or "password123"),
                            ),
                        )
                        st.success(f"Added {name.strip()} ({flat_no.strip()}).")
                        st.rerun()

    f1, f2 = st.columns([2, 1])
    search = f1.text_input("Search by Name, Flat No, or Phone", "")
    role_filter = f2.selectbox("Filter by Role", ("All",) + VALID_ROLES)

    members = query_all("SELECT member_id, name, flat_no, phone, residency_type, role FROM members ORDER BY flat_no ASC, name ASC")
    if search.strip():
        q = search.strip().lower()
        members = [m for m in members if q in m["name"].lower() or q in m["flat_no"].lower() or q in m["phone"].lower()]
    if role_filter != "All":
        members = [m for m in members if m["role"] == role_filter]

    st.subheader(f"Society Directory ({len(members)})")
    if members:
        st.dataframe(
            [
                {
                    "Flat No": m["flat_no"],
                    "Name": m["name"],
                    "Phone": m["phone"],
                    "Type": m["residency_type"],
                    "Role": m["role"],
                }
                for m in members
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No members match your filter.")

    if user["role"] == "Admin" and members:
        with st.expander("✏️ Edit or Delete Member"):
            options = {f"{m['flat_no']} — {m['name']} ({m['role']})": m for m in members}
            chosen_label = st.selectbox("Select Member", list(options.keys()))
            m = options[chosen_label]
            with st.form("edit_member_form"):
                c1, c2, c3 = st.columns(3)
                e_name = c1.text_input("Full Name", value=m["name"])
                e_flat = c2.text_input("Flat No", value=m["flat_no"])
                e_phone = c3.text_input("Phone", value=m["phone"])
                c4, c5, c6 = st.columns(3)
                e_res = c4.selectbox("Owner / Tenant", RESIDENCY_TYPES, index=RESIDENCY_TYPES.index(m["residency_type"]))
                e_role = c5.selectbox("Role", VALID_ROLES, index=VALID_ROLES.index(m["role"]))
                e_pw = c6.text_input("Reset Password (optional)", type="password")
                b1, b2 = st.columns(2)
                save_btn = b1.form_submit_button("Save Changes", type="primary")
                del_btn = b2.form_submit_button("Delete Member")

            if save_btn:
                dup = query_one(
                    "SELECT member_id FROM members WHERE phone = %s AND member_id != %s",
                    (e_phone.strip(), m["member_id"]),
                )
                if dup:
                    st.error("That phone number belongs to another member.")
                else:
                    if e_pw.strip():
                        execute_commit(
                            "UPDATE members SET name=%s, flat_no=%s, phone=%s, residency_type=%s, role=%s, password_hash=%s WHERE member_id=%s",
                            (e_name.strip(), e_flat.strip(), e_phone.strip(), e_res, e_role, generate_password_hash(e_pw.strip()), m["member_id"]),
                        )
                    else:
                        execute_commit(
                            "UPDATE members SET name=%s, flat_no=%s, phone=%s, residency_type=%s, role=%s WHERE member_id=%s",
                            (e_name.strip(), e_flat.strip(), e_phone.strip(), e_res, e_role, m["member_id"]),
                        )
                    st.success("Member updated.")
                    st.rerun()

            if del_btn:
                if m["member_id"] == user["member_id"]:
                    st.error("You cannot delete your own logged-in account.")
                else:
                    execute_commit("DELETE FROM members WHERE member_id = %s", (m["member_id"],))
                    st.success("Member deleted.")
                    st.rerun()


def render_bills(user):
    st.title("💳 Maintenance Billing & Payments")

    if user["role"] in ("Admin", "Treasurer"):
        with st.expander("🧾 Generate Monthly Maintenance Bills"):
            residents = query_all("SELECT member_id, name, flat_no FROM members WHERE role != 'Watchman' ORDER BY flat_no ASC")
            with st.form("gen_bills_form"):
                c1, c2, c3, c4 = st.columns(4)
                bill_month = c1.text_input("Billing Month (YYYY-MM)", value=date.today().strftime("%Y-%m"))
                bill_amount = c2.number_input("Amount (₹)", min_value=1.0, value=2500.0, step=100.0)
                bill_due = c3.date_input("Due Date", value=date.today())
                target_opts = {"All Residents": "all"}
                for r in residents:
                    target_opts[f"{r['flat_no']} — {r['name']}"] = r["member_id"]
                target_lbl = c4.selectbox("Bill To", list(target_opts.keys()))

                if st.form_submit_button("Generate Bills", type="primary"):
                    target_val = target_opts[target_lbl]
                    target_ids = [r["member_id"] for r in residents] if target_val == "all" else [target_val]
                    created = 0
                    skipped = 0
                    for mid in target_ids:
                        exists = query_one(
                            "SELECT bill_id FROM bills WHERE member_id = %s AND `month` = %s",
                            (mid, bill_month.strip()),
                        )
                        if exists:
                            skipped += 1
                        else:
                            execute_commit(
                                "INSERT INTO bills (member_id, `month`, amount, due_date, status) VALUES (%s, %s, %s, %s, 'Pending')",
                                (mid, bill_month.strip(), float(bill_amount), bill_due.isoformat()),
                            )
                            created += 1
                    st.success(f"Generated {created} bill(s). Skipped {skipped} existing.")
                    st.rerun()

    sql = """
        SELECT b.bill_id, b.member_id, b.`month`, b.amount, b.due_date, b.status,
               m.name AS member_name, m.flat_no, m.residency_type,
               p.`date` AS payment_date, p.`mode` AS payment_mode, p.receipt_no
        FROM bills b
        JOIN members m ON b.member_id = m.member_id
        LEFT JOIN payments p ON b.bill_id = p.bill_id
    """
    params = None
    if user["role"] == "Member":
        sql += " WHERE b.member_id = %s"
        params = (user["member_id"],)
    sql += " ORDER BY b.`month` DESC, m.flat_no ASC"
    bills = query_all(sql, params)

    months = sorted({b["month"] for b in bills}, reverse=True)
    f1, f2 = st.columns(2)
    month_sel = f1.selectbox("Filter by Month", ["All"] + months)
    status_sel = f2.selectbox("Filter by Status", ["All", "Pending", "Paid"])

    filtered = [
        b
        for b in bills
        if (month_sel == "All" or b["month"] == month_sel)
        and (status_sel == "All" or b["status"] == status_sel)
    ]

    paid_sum = sum(float(b["amount"]) for b in filtered if b["status"] == "Paid")
    pend_sum = sum(float(b["amount"]) for b in filtered if b["status"] == "Pending")
    s1, s2 = st.columns(2)
    s1.metric("Collected (Filtered)", f"₹{paid_sum:,.2f}")
    s2.metric("Pending (Filtered)", f"₹{pend_sum:,.2f}")

    if not filtered:
        st.info("No bills found for the selected filter.")
        return

    for b in filtered:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([2.5, 1.5, 1.5, 2.5])
            c1.write(f"**#{b['bill_id']} · {b['flat_no']} — {b['member_name']}** ({b['residency_type']})")
            c2.write(f"Month: **{b['month']}**\n\nDue: {fmt_date(b['due_date'])}")
            c3.write(f"Amount: **₹{float(b['amount']):,.2f}**\n\nStatus: **{'🟢 Paid' if b['status'] == 'Paid' else '🟠 Pending'}**")

            with c4:
                if b["status"] == "Paid":
                    st.caption(f"{b['payment_mode']} on {fmt_date(b['payment_date'])}")
                    st.download_button(
                        f"Download Receipt ({b['receipt_no']})",
                        data=build_receipt_html(b),
                        file_name=f"{b['receipt_no']}.html",
                        mime="text/html",
                        key=f"dl_{b['bill_id']}",
                    )
                else:
                    mode = st.selectbox("Mode", PAYMENT_MODES, key=f"mode_{b['bill_id']}")
                    pay_date = date.today()
                    if user["role"] in ("Admin", "Treasurer"):
                        pay_date = st.date_input("Payment Date", value=date.today(), key=f"pdate_{b['bill_id']}")
                    btn_label = "Mark Paid" if user["role"] in ("Admin", "Treasurer") else "Pay Now"
                    if st.button(btn_label, key=f"pay_{b['bill_id']}", type="primary"):
                        rcpt = pay_bill_transaction(b["bill_id"], pay_date.isoformat(), mode)
                        if rcpt:
                            st.success(f"Payment recorded! Receipt {rcpt}")
                            st.rerun()


def render_complaints(user):
    st.title("🛠️ Complaint Management")

    if user["role"] in ("Admin", "Treasurer", "Member"):
        with st.expander("➕ Raise a New Complaint"):
            with st.form("add_complaint_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                title = c1.text_input("Complaint Title")
                category = c2.selectbox("Category", COMPLAINT_CATEGORIES)
                priority = c3.selectbox("Priority", COMPLAINT_PRIORITIES, index=1)
                description = st.text_area("Details / Location")
                if st.form_submit_button("Submit Complaint", type="primary"):
                    if not title.strip():
                        st.error("Complaint title is required.")
                    else:
                        execute_commit(
                            "INSERT INTO complaints (member_id, title, description, category, priority, status) VALUES (%s, %s, %s, %s, %s, 'Open')",
                            (user["member_id"], title.strip(), description.strip(), category, priority),
                        )
                        st.success("Complaint submitted.")
                        st.rerun()

    sql = """
        SELECT c.complaint_id, c.member_id, c.title, c.description, c.category,
               c.priority, c.status, c.assigned_to, c.created_at,
               m.name AS member_name, m.flat_no,
               staff.name AS assigned_name, staff.role AS assigned_role
        FROM complaints c
        JOIN members m ON c.member_id = m.member_id
        LEFT JOIN members staff ON c.assigned_to = staff.member_id
    """
    params = None
    if user["role"] == "Member":
        sql += " WHERE c.member_id = %s"
        params = (user["member_id"],)
    elif user["role"] == "Watchman":
        sql += " WHERE c.assigned_to = %s"
        params = (user["member_id"],)
    sql += " ORDER BY c.complaint_id DESC"
    complaints = query_all(sql, params)

    f1, f2 = st.columns(2)
    st_filter = f1.selectbox("Filter by Status", ("All",) + COMPLAINT_STATUSES)
    pri_filter = f2.selectbox("Filter by Priority", ("All",) + COMPLAINT_PRIORITIES)

    filtered = [
        c
        for c in complaints
        if (st_filter == "All" or c["status"] == st_filter)
        and (pri_filter == "All" or c["priority"] == pri_filter)
    ]

    staff_list = []
    if user["role"] == "Admin":
        staff_list = query_all(
            "SELECT member_id, name, role FROM members WHERE role IN ('Watchman', 'Admin') ORDER BY role DESC, name ASC"
        )

    if not filtered:
        st.info("No complaints found.")
        return

    for c in filtered:
        with st.container(border=True):
            st.write(f"**#{c['complaint_id']} {c['title']}** · Flat {c['flat_no']} ({c['member_name']})")
            st.caption(
                f"Category: {c['category']} | Priority: {c['priority']} | Status: {c['status']} | "
                f"Assigned to: {c['assigned_name'] + ' (' + c['assigned_role'] + ')' if c['assigned_name'] else 'Unassigned'}"
            )
            if c["description"]:
                st.write(c["description"])

            if user["role"] in ("Admin", "Watchman"):
                u1, u2, u3 = st.columns([2, 2, 1])
                new_status = u1.selectbox(
                    "Status",
                    COMPLAINT_STATUSES,
                    index=COMPLAINT_STATUSES.index(c["status"]),
                    key=f"cst_{c['complaint_id']}",
                )
                new_assigned = c["assigned_to"]
                if user["role"] == "Admin":
                    staff_opts = {"Unassigned": None}
                    for s in staff_list:
                        staff_opts[f"{s['name']} ({s['role']})"] = s["member_id"]
                    cur_idx = 0
                    labels = list(staff_opts.keys())
                    for idx, lbl in enumerate(labels):
                        if staff_opts[lbl] == c["assigned_to"]:
                            cur_idx = idx
                            break
                    chosen = u2.selectbox("Assign To", labels, index=cur_idx, key=f"casn_{c['complaint_id']}")
                    new_assigned = staff_opts[chosen]

                if u3.button("Update", key=f"cupd_{c['complaint_id']}", type="primary"):
                    if user["role"] == "Admin":
                        execute_commit(
                            "UPDATE complaints SET status = %s, assigned_to = %s WHERE complaint_id = %s",
                            (new_status, new_assigned, c["complaint_id"]),
                        )
                    else:
                        execute_commit(
                            "UPDATE complaints SET status = %s WHERE complaint_id = %s",
                            (new_status, c["complaint_id"]),
                        )
                    st.success("Complaint updated.")
                    st.rerun()


def render_meetings(user):
    st.title("📅 Meeting Management")

    if user["role"] == "Admin":
        with st.expander("➕ Schedule New Meeting"):
            with st.form("add_meeting_form", clear_on_submit=True):
                c1, c2, c3, c4 = st.columns(4)
                title = c1.text_input("Meeting Title")
                mt_date = c2.date_input("Date", value=date.today())
                mt_time = c3.time_input("Time", value=time(18, 30))
                location = c4.text_input("Location", value="Society Clubhouse")
                agenda = st.text_area("Agenda")
                if st.form_submit_button("Schedule Meeting", type="primary"):
                    if not title.strip() or not agenda.strip():
                        st.error("Title and agenda are required.")
                    else:
                        dt_str = datetime.combine(mt_date, mt_time).strftime("%Y-%m-%d %H:%M:%S")
                        execute_commit(
                            "INSERT INTO meetings (title, `date`, location, agenda, attendance, created_by) VALUES (%s, %s, %s, %s, 'Pending', %s)",
                            (title.strip(), dt_str, location.strip() or "Society Clubhouse", agenda.strip(), user["member_id"]),
                        )
                        st.success("Meeting scheduled.")
                        st.rerun()

    meetings = query_all(
        """
        SELECT mt.meeting_id, mt.title, mt.`date`, mt.location, mt.agenda, mt.minutes, mt.attendance, m.name AS created_by_name
        FROM meetings mt
        LEFT JOIN members m ON mt.created_by = m.member_id
        ORDER BY mt.`date` DESC
        """
    )

    all_residents = []
    if user["role"] == "Admin":
        all_residents = query_all("SELECT name, flat_no FROM members WHERE role != 'Watchman' ORDER BY flat_no ASC")

    if not meetings:
        st.info("No meetings scheduled yet.")
        return

    for mt in meetings:
        with st.container(border=True):
            st.subheader(mt["title"])
            st.caption(f"{fmt_datetime(mt['date'])} · {mt['location']}")
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Agenda**")
                st.text(mt["agenda"])
            with c2:
                st.markdown("**Minutes & Attendance**")
                st.write(mt["minutes"] or "Minutes not recorded yet.")
                st.write(f"**Attendance:** {mt['attendance'] or 'Pending'}")

            if user["role"] == "Admin":
                with st.expander("Update Minutes & Attendance"):
                    with st.form(f"upd_mt_{mt['meeting_id']}"):
                        minutes = st.text_area("Meeting Minutes", value=mt["minutes"] or "")
                        labels = [f"{r['name']} ({r['flat_no']})" for r in all_residents]
                        defaults = [lbl for lbl in labels if mt["attendance"] and lbl in mt["attendance"]]
                        selected = st.multiselect("Present Members", labels, default=defaults)
                        extra_note = st.text_input("Additional Attendance Notes (optional)")
                        if st.form_submit_button("Save Minutes & Attendance", type="primary"):
                            parts = []
                            if selected:
                                parts.append(", ".join(selected))
                            if extra_note.strip():
                                parts.append(extra_note.strip())
                            att = " | ".join(parts) if parts else "Pending"
                            execute_commit(
                                "UPDATE meetings SET minutes = %s, attendance = %s WHERE meeting_id = %s",
                                (minutes.strip(), att, mt["meeting_id"]),
                            )
                            st.success("Meeting updated.")
                            st.rerun()


def render_notices(user):
    st.title("📢 Society Notice Board")

    if user["role"] == "Admin":
        with st.expander("➕ Post New Notice"):
            with st.form("add_notice_form", clear_on_submit=True):
                c1, c2, c3 = st.columns([2, 1, 1])
                title = c1.text_input("Notice Title")
                n_date = c2.date_input("Date", value=date.today())
                is_imp = c3.checkbox("Important Announcement")
                content = st.text_area("Announcement Details")
                if st.form_submit_button("Post Notice", type="primary"):
                    if not title.strip() or not content.strip():
                        st.error("Title and details are required.")
                    else:
                        execute_commit(
                            "INSERT INTO notices (title, content, `date`, is_important, posted_by) VALUES (%s, %s, %s, %s, %s)",
                            (title.strip(), content.strip(), n_date.isoformat(), 1 if is_imp else 0, user["member_id"]),
                        )
                        st.success("Notice posted.")
                        st.rerun()

    notices = query_all(
        """
        SELECT n.notice_id, n.title, n.content, n.`date`, n.is_important, m.name AS posted_by_name, m.role AS posted_by_role
        FROM notices n
        LEFT JOIN members m ON n.posted_by = m.member_id
        ORDER BY n.is_important DESC, n.`date` DESC, n.notice_id DESC
        """
    )

    if not notices:
        st.info("No notices posted yet.")
        return

    for n in notices:
        with st.container(border=True):
            prefix = "🔴 **IMPORTANT ANNOUNCEMENT** · " if n["is_important"] else ""
            st.markdown(f"{prefix}### {n['title']}")
            st.caption(f"{fmt_date(n['date'])} · Posted by {n['posted_by_name'] or 'Committee'}")
            st.write(n["content"])
            if user["role"] == "Admin":
                if st.button("Delete Notice", key=f"del_not_{n['notice_id']}"):
                    execute_commit("DELETE FROM notices WHERE notice_id = %s", (n["notice_id"],))
                    st.success("Notice deleted.")
                    st.rerun()


def render_expenses(user):
    st.title("💰 Expense & Fund Management")

    paid_rows = query_all(
        "SELECT p.`date` AS pay_date, b.amount FROM payments p JOIN bills b ON p.bill_id = b.bill_id"
    )
    all_expenses = query_all(
        """
        SELECT e.expense_id, e.title, e.amount, e.`date`, e.category, e.notes, m.name AS recorded_by_name
        FROM expenses e
        LEFT JOIN members m ON e.recorded_by = m.member_id
        ORDER BY e.`date` DESC, e.expense_id DESC
        """
    )

    income_map = {}
    for r in paid_rows:
        ym = fmt_date(r["pay_date"])[:7]
        income_map[ym] = income_map.get(ym, 0.0) + float(r["amount"])

    expense_map = {}
    cat_map = {}
    for e in all_expenses:
        ym = fmt_date(e["date"])[:7]
        amt = float(e["amount"])
        expense_map[ym] = expense_map.get(ym, 0.0) + amt
        cat_map[e["category"]] = cat_map.get(e["category"], 0.0) + amt

    total_income = sum(income_map.values())
    total_expense = sum(expense_map.values())
    fund_balance = total_income - total_expense

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Dues Collected", f"₹{total_income:,.2f}")
    m2.metric("Total Society Expenses", f"₹{total_expense:,.2f}")
    m3.metric("Net Fund Balance", f"₹{fund_balance:,.2f}")

    c_left, c_right = st.columns(2, gap="large")
    with c_left:
        st.subheader("Monthly Income – Expense Report")
        months = sorted(set(income_map.keys()) | set(expense_map.keys()), reverse=True)
        if months:
            st.dataframe(
                [
                    {
                        "Month": ym,
                        "Collections (₹)": round(income_map.get(ym, 0.0), 2),
                        "Expenses (₹)": round(expense_map.get(ym, 0.0), 2),
                        "Net Surplus (₹)": round(income_map.get(ym, 0.0) - expense_map.get(ym, 0.0), 2),
                    }
                    for ym in months
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No transactions yet.")

    with c_right:
        st.subheader("Expenses by Category")
        if cat_map:
            sorted_cats = sorted(cat_map.items(), key=lambda x: x[1], reverse=True)
            st.dataframe(
                [{"Category": k, "Total Spent (₹)": round(v, 2)} for k, v in sorted_cats],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No expenses recorded yet.")

    if user["role"] in ("Admin", "Treasurer"):
        with st.expander("➕ Record New Expense"):
            with st.form("add_expense_form", clear_on_submit=True):
                c1, c2, c3, c4 = st.columns(4)
                title = c1.text_input("Expense Title")
                amount = c2.number_input("Amount (₹)", min_value=1.0, step=50.0)
                e_date = c3.date_input("Date", value=date.today())
                category = c4.selectbox("Category", EXPENSE_CATEGORIES)
                notes = st.text_input("Notes / Vendor (optional)")
                if st.form_submit_button("Add Expense", type="primary"):
                    if not title.strip():
                        st.error("Expense title is required.")
                    else:
                        execute_commit(
                            "INSERT INTO expenses (title, amount, `date`, category, notes, recorded_by) VALUES (%s, %s, %s, %s, %s, %s)",
                            (title.strip(), float(amount), e_date.isoformat(), category, notes.strip(), user["member_id"]),
                        )
                        st.success("Expense recorded.")
                        st.rerun()

    st.subheader("Expense Ledger")
    exp_months = sorted({fmt_date(e["date"])[:7] for e in all_expenses}, reverse=True)
    f1, f2 = st.columns(2)
    m_filter = f1.selectbox("Filter Month", ["All"] + exp_months)
    cat_filter = f2.selectbox("Filter Category", ("All",) + EXPENSE_CATEGORIES)

    filtered = [
        e
        for e in all_expenses
        if (m_filter == "All" or fmt_date(e["date"])[:7] == m_filter)
        and (cat_filter == "All" or e["category"] == cat_filter)
    ]

    if not filtered:
        st.info("No expenses found.")
        return

    for e in filtered:
        with st.container(border=True):
            col1, col2, col3 = st.columns([3, 1.5, 1])
            col1.write(f"**{e['title']}** · `{e['category']}`")
            col1.caption(f"{fmt_date(e['date'])} · Recorded by {e['recorded_by_name'] or 'Committee'}" + (f" · {e['notes']}" if e["notes"] else ""))
            col2.write(f"**₹{float(e['amount']):,.2f}**")
            if user["role"] in ("Admin", "Treasurer"):
                if col3.button("Delete", key=f"del_exp_{e['expense_id']}"):
                    execute_commit("DELETE FROM expenses WHERE expense_id = %s", (e["expense_id"],))
                    st.success("Expense deleted.")
                    st.rerun()


def main():
    member_id = st.session_state.get("member_id")
    user = None
    if member_id is not None:
        user = query_one(
            "SELECT member_id, name, flat_no, phone, residency_type, role FROM members WHERE member_id = %s",
            (member_id,),
        )
        if user is None:
            st.session_state.clear()

    if user is None:
        render_login()
        return

    with st.sidebar:
        st.markdown(f"### 🏢 {Config.SOCIETY_NAME}")
        st.write(f"**{user['name']}**")
        st.caption(f"Flat {user['flat_no']} · Role: **{user['role']}**")
        st.caption(f"Database: `{BACKEND.upper()}`")
        st.divider()

        pages = ["Dashboard", "Members"]
        if user["role"] in ("Admin", "Treasurer", "Member"):
            pages.append("Bills & Payments")
        pages.extend(["Complaints", "Meetings", "Notice Board", "Expenses & Reports"])

        selected_page = st.radio("Navigation", pages)
        st.divider()

        with st.expander("Change Password"):
            with st.form("change_pw_form", clear_on_submit=True):
                cur_pw = st.text_input("Current Password", type="password")
                new_pw = st.text_input("New Password", type="password")
                cfm_pw = st.text_input("Confirm Password", type="password")
                if st.form_submit_button("Update"):
                    row = query_one("SELECT password_hash FROM members WHERE member_id = %s", (user["member_id"],))
                    if not row or not check_password_hash(row["password_hash"], cur_pw):
                        st.error("Current password is wrong.")
                    elif len(new_pw) < 6:
                        st.error("Min 6 characters required.")
                    elif new_pw != cfm_pw:
                        st.error("Passwords do not match.")
                    else:
                        execute_commit(
                            "UPDATE members SET password_hash = %s WHERE member_id = %s",
                            (generate_password_hash(new_pw), user["member_id"]),
                        )
                        st.success("Password updated.")

        if st.button("Logout", use_container_width=True):
            st.session_state.clear()
            st.rerun()

    if selected_page == "Dashboard":
        render_dashboard(user)
    elif selected_page == "Members":
        render_members(user)
    elif selected_page == "Bills & Payments":
        render_bills(user)
    elif selected_page == "Complaints":
        render_complaints(user)
    elif selected_page == "Meetings":
        render_meetings(user)
    elif selected_page == "Notice Board":
        render_notices(user)
    elif selected_page == "Expenses & Reports":
        render_expenses(user)


if __name__ == "__main__":
    main()
