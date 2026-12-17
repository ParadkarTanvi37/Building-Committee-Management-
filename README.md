# Building Committee Management System

A full-stack web application for managing housing society members, monthly maintenance billing & payments, complaints, committee meetings, notices, and society expenses/reports.

**Tech Stack:** HTML, CSS, Python Flask, MySQL (`PyMySQL`)

## Project Structure

- `app.py` — Flask routes, session authentication, and role-based access control
- `config.py` — Environment-based MySQL and app configuration
- `db.py` — Per-request MySQL connection and query helpers
- `schema.sql` — MySQL tables (`members`, `bills`, `payments`, `complaints`, `meetings`, `notices`, `expenses`)
- `init_db.py` — Creates the database/tables from `schema.sql` and seeds demo users and sample records
- `templates/` — Jinja2 HTML templates for all modules
- `static/style.css` — Responsive UI and print-friendly receipt styles
- `.env.example` — Sample MySQL environment configuration

## Setup & Run Instructions

### 1. Install Python Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure MySQL Connection
Copy `.env.example` to `.env` and update your MySQL credentials if needed:
```bash
copy .env.example .env
```
Edit `.env` to set `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_HOST`, `MYSQL_PORT`, and `MYSQL_DB`.

### 3. Initialize the Database & Seed Sample Data
Make sure your MySQL server is running, then run:
```bash
python init_db.py
```
This executes `schema.sql` and populates sample members, bills, payments, complaints, meetings, notices, and expenses.

### 4. Start the Flask Server
```bash
python app.py
```
Open http://127.0.0.1:5000 in your browser.

---

## Streamlit Version (Public Phone Link via Streamlit Community Cloud)

A Streamlit version (`streamlit_app.py` + `streamlit_db.py`) is also included so you can publish a shareable `https://...streamlit.app` link and use it on any phone.

### Run Streamlit Locally
```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```
- When local `.env` MySQL credentials are configured, Streamlit uses your **MySQL** database.
- When deployed without external MySQL credentials, it automatically initializes a local **SQLite** demo database (`building_committee.db`) so it runs immediately.

### Get a Public Link on Streamlit Community Cloud
1. Push this project folder to a **GitHub** repository (`.gitignore` already excludes `.env` and `building_committee.db`).
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **New app**, choose your repository and branch, and set **Main file path** to `streamlit_app.py`.
4. *(Optional)* To persist data in a cloud MySQL database instead of SQLite, add `[mysql]` credentials in **App Settings → Secrets** (see `.streamlit/secrets.toml.example`).
5. Click **Deploy** — you'll get a public `https://<your-app>.streamlit.app` link you can open on your phone!

## Demo Login Credentials

Default password for all seeded accounts: `password123`

| Role | Name | Flat No | Phone (Login ID) |
| --- | --- | --- | --- |
| Admin / Secretary | Rajesh Sharma | A-101 | `9876543210` |
| Treasurer | Meera Kulkarni | A-202 | `9876543211` |
| Member (Owner) | Amit Patel | B-104 | `9876543212` |
| Member (Tenant) | Sneha Nair | B-301 | `9876543213` |
| Watchman / Staff | Ramesh Verma | Gate-01 | `9876543214` |

## Role Permissions Summary

- **Admin / Secretary:** Full access across all modules (add/edit/delete members, generate bills & record payments, assign/update complaints, schedule meetings & record minutes/attendance, post/delete notices, add/delete expenses).
- **Treasurer:** Generate maintenance bills, mark bills paid, view receipts, add/delete expenses, and view financial reports.
- **Member:** View personal bills, pay pending bills and print receipts, raise and track own complaints, view notices, meetings, and society financial transparency reports.
- **Watchman / Staff:** View and update status (`Open` / `In Progress` / `Closed`) of complaints assigned to them, and view notices and meeting schedules.
