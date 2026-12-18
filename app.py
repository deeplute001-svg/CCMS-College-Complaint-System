import os, sqlite3, secrets, csv, io
from pathlib import Path
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
UPLOADS = DATA / "attachments"
DATA.mkdir(exist_ok=True)
UPLOADS.mkdir(exist_ok=True)
DB = DATA / "ccms.db"

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = str(UPLOADS)

STATUSES = ["Pending", "In Progress", "Resolved", "Rejected"]
PRIORITIES = ["Low", "Medium", "High", "Urgent"]
CATEGORIES = ["Classroom", "Library", "Laboratory", "Washroom", "Cleanliness", "Water",
              "Electricity", "Wi-Fi / Internet", "Ragging / Safety", "Other"]
DEPARTMENTS = ["Administration", "Information Technology", "Computer Engineering", "AIML",
               "Mechanical", "Civil", "Electrical", "Campus Facilities", "Other"]
ALLOWED = {".png", ".jpg", ".jpeg", ".pdf"}

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, roll_no TEXT UNIQUE,
            email TEXT NOT NULL UNIQUE, department TEXT NOT NULL, password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('student','admin')), created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS complaints(
            id INTEGER PRIMARY KEY AUTOINCREMENT, tracking_id TEXT NOT NULL UNIQUE,
            student_id INTEGER NOT NULL, title TEXT NOT NULL, category TEXT NOT NULL,
            department TEXT NOT NULL, priority TEXT NOT NULL, description TEXT NOT NULL,
            anonymous INTEGER NOT NULL DEFAULT 0, attachment TEXT, status TEXT NOT NULL DEFAULT 'Pending',
            assigned_to TEXT, admin_note TEXT, feedback INTEGER, feedback_text TEXT,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL, resolved_at TEXT,
            FOREIGN KEY(student_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT, complaint_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL,
            FOREIGN KEY(complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);
        CREATE INDEX IF NOT EXISTS idx_complaints_tracking ON complaints(tracking_id);
        """)
        admin = con.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
        if not admin:
            con.execute("""INSERT INTO users(name,roll_no,email,department,password_hash,role,created_at)
                           VALUES(?,?,?,?,?,?,?)""",
                        ("System Admin", None, "admin@college.local",
                         "Administration", generate_password_hash("Admin@123"), "admin", now()))

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to continue.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

def tracking_code():
    return "CCMS-" + datetime.now().strftime("%y%m%d") + "-" + secrets.token_hex(3).upper()

def get_complaint(cid):
    with db() as con:
        row = con.execute("""SELECT c.*,u.name student_name,u.roll_no FROM complaints c
                             JOIN users u ON u.id=c.student_id WHERE c.id=?""", (cid,)).fetchone()
    if not row:
        abort(404)
    if session.get("role") == "student" and row["student_id"] != session.get("user_id"):
        abort(403)
    return row

@app.context_processor
def common():
    return {"STATUSES": STATUSES, "PRIORITIES": PRIORITIES,
            "CATEGORIES": CATEGORIES, "DEPARTMENTS": DEPARTMENTS}

@app.route("/")
def index():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll = request.form.get("roll_no", "").strip()
        email = request.form.get("email", "").strip().lower()
        dept = request.form.get("department", "")
        password = request.form.get("password", "")
        if not all([name, roll, email, dept, password]) or "@" not in email or len(password) < 8:
            flash("Fill all fields. Enter a valid email and password of at least 8 characters.", "danger")
        else:
            try:
                with db() as con:
                    con.execute("""INSERT INTO users(name,roll_no,email,department,password_hash,role,created_at)
                                   VALUES(?,?,?,?,?,'student',?)""",
                                (name, roll, email, dept, generate_password_hash(password), now()))
                flash("Account created. Please login.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("This email or roll number is already registered.", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    with db() as con:
        if session["role"] == "student":
            where, args = "WHERE student_id=?", (session["user_id"],)
        else:
            where, args = "", ()
        total = con.execute(f"SELECT COUNT(*) n FROM complaints {where}", args).fetchone()["n"]
        rows = con.execute(f"SELECT status,COUNT(*) n FROM complaints {where} GROUP BY status", args).fetchall()
        recent = con.execute(f"""SELECT c.*,u.name student_name FROM complaints c
                                 JOIN users u ON u.id=c.student_id {where}
                                 ORDER BY c.created_at DESC LIMIT 6""", args).fetchall()
    counts = {r["status"]: r["n"] for r in rows}
    return render_template("dashboard.html", total=total, counts=counts, recent=recent)

@app.route("/complaints/new", methods=["GET", "POST"])
@login_required
def new_complaint():
    if session["role"] != "student":
        abort(403)
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        if not title or not description:
            flash("Complaint title and description are required.", "danger")
            return render_template("new_complaint.html")
        attachment = request.files.get("attachment")
        saved = None
        if attachment and attachment.filename:
            ext = Path(secure_filename(attachment.filename)).suffix.lower()
            if ext not in ALLOWED:
                flash("Only PNG, JPG, JPEG and PDF files are allowed.", "danger")
                return render_template("new_complaint.html")
            saved = secrets.token_hex(12) + ext
            attachment.save(UPLOADS / saved)
        code = tracking_code()
        with db() as con:
            con.execute("""INSERT INTO complaints
                (tracking_id,student_id,title,category,department,priority,description,anonymous,attachment,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,'Pending',?,?)""",
                (code, session["user_id"], title, request.form.get("category", CATEGORIES[0]),
                 request.form.get("department", DEPARTMENTS[0]), request.form.get("priority", "Medium"),
                 description, 1 if request.form.get("anonymous") else 0, saved, now(), now()))
        flash(f"Complaint submitted. Your Tracking ID is {code}", "success")
        return redirect(url_for("my_complaints"))
    return render_template("new_complaint.html")

def complaint_query(student_only=False, search=""):
    sql = """SELECT c.*,u.name student_name,u.roll_no FROM complaints c
             JOIN users u ON u.id=c.student_id WHERE 1=1"""
    args = []
    if student_only:
        sql += " AND c.student_id=?"
        args.append(session["user_id"])
    if search:
        like = f"%{search}%"
        sql += " AND (c.tracking_id LIKE ? OR c.title LIKE ? OR u.name LIKE ? OR u.roll_no LIKE ?)"
        args.extend([like] * 4)
    sql += """ ORDER BY CASE c.priority WHEN 'Urgent' THEN 1 WHEN 'High' THEN 2
               WHEN 'Medium' THEN 3 ELSE 4 END, c.created_at DESC"""
    with db() as con:
        return con.execute(sql, args).fetchall()

@app.route("/complaints")
@login_required
def my_complaints():
    if session["role"] != "student":
        abort(403)
    rows = complaint_query(True, request.args.get("q", "").strip())
    return render_template("complaints.html", rows=rows, heading="My Complaints", is_admin=False)

@app.route("/admin/complaints")
@admin_required
def all_complaints():
    rows = complaint_query(False, request.args.get("q", "").strip())
    return render_template("complaints.html", rows=rows, heading="All Complaints", is_admin=True)

@app.route("/complaints/<int:cid>", methods=["GET", "POST"])
@login_required
def complaint_detail(cid):
    row = get_complaint(cid)
    if request.method == "POST":
        message = request.form.get("message", "").strip()
        if message:
            with db() as con:
                con.execute("INSERT INTO messages(complaint_id,user_id,message,created_at) VALUES(?,?,?,?)",
                            (cid, session["user_id"], message, now()))
            flash("Message sent.", "success")
        return redirect(url_for("complaint_detail", cid=cid))
    with db() as con:
        messages = con.execute("""SELECT m.*,u.name,u.role FROM messages m JOIN users u ON u.id=m.user_id
                                  WHERE m.complaint_id=? ORDER BY m.id""", (cid,)).fetchall()
    return render_template("detail.html", row=row, messages=messages)

@app.route("/admin/complaints/<int:cid>/update", methods=["POST"])
@admin_required
def update_complaint(cid):
    row = get_complaint(cid)
    status = request.form.get("status")
    priority = request.form.get("priority")
    if status not in STATUSES or priority not in PRIORITIES:
        abort(400)
    resolved = now() if status == "Resolved" else None
    with db() as con:
        con.execute("""UPDATE complaints SET status=?,priority=?,assigned_to=?,admin_note=?,
                       updated_at=?,resolved_at=? WHERE id=?""",
                    (status, priority, request.form.get("assigned_to", "").strip(),
                     request.form.get("admin_note", "").strip(), now(), resolved, cid))
    flash("Complaint updated successfully.", "success")
    return redirect(url_for("complaint_detail", cid=cid))

@app.route("/track", methods=["GET", "POST"])
@login_required
def track():
    result = None
    if request.method == "POST":
        code = request.form.get("tracking_id", "").strip().upper()
        with db() as con:
            result = con.execute("SELECT * FROM complaints WHERE tracking_id=?", (code,)).fetchone()
        if result and session["role"] == "student" and result["student_id"] != session["user_id"]:
            result = None
            flash("This complaint does not belong to your account.", "danger")
        elif not result:
            flash("Complaint not found. Please check the Tracking ID.", "warning")
    return render_template("track.html", result=result)

@app.route("/admin/students")
@admin_required
def students():
    with db() as con:
        rows = con.execute("SELECT name,roll_no,email,department,created_at FROM users WHERE role='student' ORDER BY name").fetchall()
    return render_template("students.html", rows=rows)

@app.route("/admin/reports")
@admin_required
def reports():
    with db() as con:
        total = con.execute("SELECT COUNT(*) n FROM complaints").fetchone()["n"]
        statuses = con.execute("SELECT status,COUNT(*) n FROM complaints GROUP BY status").fetchall()
        categories = con.execute("SELECT category,COUNT(*) n FROM complaints GROUP BY category ORDER BY n DESC").fetchall()
    return render_template("reports.html", total=total, statuses=statuses, categories=categories)

@app.route("/admin/export")
@admin_required
def export_csv():
    with db() as con:
        rows = con.execute("""SELECT c.*,u.name student_name,u.roll_no FROM complaints c
                              JOIN users u ON u.id=c.student_id ORDER BY c.created_at DESC""").fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Tracking ID","Title","Student","Roll No","Category","Department","Priority","Status",
                     "Description","Assigned To","Created","Updated"])
    for r in rows:
        writer.writerow([r["tracking_id"], r["title"], "Hidden" if r["anonymous"] else r["student_name"],
                         "Hidden" if r["anonymous"] else r["roll_no"], r["category"], r["department"],
                         r["priority"], r["status"], r["description"], r["assigned_to"], r["created_at"], r["updated_at"]])
    mem = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    mem.seek(0)
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name="CCMS_Complaints_Report.csv")

@app.route("/uploads/<filename>")
@login_required
def uploaded_file(filename):
    row = None
    with db() as con:
        row = con.execute("SELECT student_id FROM complaints WHERE attachment=?", (filename,)).fetchone()
    if not row:
        abort(404)
    if session["role"] == "student" and row["student_id"] != session["user_id"]:
        abort(403)
    from flask import send_from_directory
    return send_from_directory(UPLOADS, filename)

@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, message="You do not have permission to view this page."), 403

@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="The requested page or complaint was not found."), 404

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
