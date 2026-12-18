# CCMS – College Student Complaint Management System (Mobile Web)

This is a mobile-friendly web conversion of the supplied CustomTkinter desktop CCMS project.
It uses Python Flask + SQLite + HTML/CSS and runs in Chrome on phones and computers.

## Features
- Student registration and login
- Student/admin dashboards
- Submit complaints with category, department, priority and optional attachment
- Anonymous display option in admin complaint lists and CSV reports
- Student complaint history and tracking ID lookup
- Admin complaint management, status/priority updates, staff assignment and admin notes
- Complaint follow-up messages
- Student list, category/status reports and CSV export
- Responsive mobile layout

## Run locally
1. Install Python 3.10 or newer.
2. Open this folder in VS Code / terminal.
3. Run:
   ```bash
   python -m venv .venv
   ```
4. Activate the environment:
   - Windows: `.venv\\Scripts\\activate`
   - macOS/Linux: `source .venv/bin/activate`
5. Install packages:
   ```bash
   pip install -r requirements.txt
   ```
6. Start:
   ```bash
   python app.py
   ```
7. Open `http://127.0.0.1:5000` in Chrome.

## First-run admin login
- Email: `admin@college.local`
- Password: `Admin@123`

Change the default admin password before deploying this project publicly. Also set a strong
`SECRET_KEY` environment variable for deployment. The included SQLite database and uploads
are stored in `data/`; keep persistent storage enabled on your hosting provider.

## GitHub
Upload the contents of this folder to a new GitHub repository. GitHub Pages alone cannot run
this Flask/Python backend. To make it accessible online, deploy the Flask app to a Python
hosting service that supports persistent storage, or migrate the database/uploads to managed
services. Do not commit real student personal information or uploaded complaint documents.
