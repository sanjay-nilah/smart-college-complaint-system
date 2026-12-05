from flask import Flask, render_template, request, redirect, session, abort, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from email.message import EmailMessage
import mysql.connector
import smtplib
import os
import uuid

try:
    import email_config
except ImportError:  # email_config.py is private and is not on GitHub
    email_config = None

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-to-any-random-text")

app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)  # creates the folder if it is missing
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # max 5 MB
ALLOWED = {"png", "jpg", "jpeg", "gif"}
STATUSES = ["Pending", "Assigned", "In Progress", "Resolved"]


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED


def get_db():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "complaint_db")
    )


def admin_only():
    """Returns a redirect if the user is not a logged-in admin, otherwise None."""
    if "user_id" not in session:
        return redirect("/login")
    if session.get("role") != "admin":
        abort(403)
    return None


email_error = {"text": ""}  # remembers why the last email failed, so the page can show it


def explain_email_error(error):
    """Turns a technical email error into a short sentence a beginner can act on."""
    text = str(error)
    if "535" in text or "Username and Password not accepted" in text or "BadCredentials" in text:
        return "Gmail rejected the login. The App Password in email_config.py is wrong. Create a new one at myaccount.google.com/apppasswords."
    if "Application-specific password required" in text:
        return "Gmail needs an App Password (not your normal password). Create one at myaccount.google.com/apppasswords."
    if "unexpectedly closed" in text or "timed out" in text or "getaddrinfo" in text or "Connection" in text:
        return "Could not reach Gmail. The network may block email. Try a mobile hotspot. (" + text + ")"
    if "Recipient" in text or "550" in text or "553" in text:
        return "Gmail rejected the customer's email address. Check that it is real. (" + text + ")"
    return text


def _send_email(to_email, subject, body):
    """Sends one email through Gmail. Returns True if sent, False if it failed."""
    email_error["text"] = ""
    if email_config is None:
        email_error["text"] = "email_config.py was not found. Put it in the same folder as app.py."
        print("Email not sent:", email_error["text"])
        return False
    if ("PASTE" in email_config.EMAIL_APP_PASSWORD
            or "xxxx" in email_config.EMAIL_APP_PASSWORD
            or not email_config.EMAIL_APP_PASSWORD.strip()):
        email_error["text"] = "The App Password in email_config.py is not filled in yet. Paste your 16-letter code and save the file."
        print("Email not sent:", email_error["text"])
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = email_config.EMAIL_ADDRESS
        msg["To"] = to_email
        msg.set_content(body)

        # Try port 587 (STARTTLS) first. Some networks block it, so fall back to port 465 (SSL).
        try:
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
                server.starttls()
                server.login(email_config.EMAIL_ADDRESS, email_config.EMAIL_APP_PASSWORD)
                server.send_message(msg)
        except (smtplib.SMTPServerDisconnected, OSError) as first_error:
            print("Port 587 failed:", first_error, "- trying port 465...")
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
                server.login(email_config.EMAIL_ADDRESS, email_config.EMAIL_APP_PASSWORD)
                server.send_message(msg)
        return True
    except Exception as error:
        email_error["text"] = explain_email_error(error)
        print("Email could not be sent:", error)
        return False


def send_status_email(to_email, user_name, complaint_id, title, status, department=None):
    """Emails the customer about a status change (Assigned, In Progress or Resolved)."""
    footer = (
        "\n\nThank you,\n"
        "Smart College Complaint & Maintenance Management System"
    )

    if status == "Assigned":
        where = f" to the {department} department" if department else ""
        subject = f"Your complaint #{complaint_id} has been assigned"
        body = (
            f"Hello {user_name},\n\n"
            f"Your complaint \"{title}\" (#{complaint_id}) has been assigned{where}.\n"
            f"The team will start working on it soon. You can track the status after you log in."
            + footer
        )
    elif status == "In Progress":
        subject = f"Work has started on your complaint #{complaint_id}"
        body = (
            f"Hello {user_name},\n\n"
            f"Work has started on your complaint \"{title}\" (#{complaint_id})."
            + footer
        )
    elif status == "Resolved":
        subject = f"Your complaint #{complaint_id} has been resolved"
        body = (
            f"Hello {user_name},\n\n"
            f"Good news! Your complaint \"{title}\" (#{complaint_id}) has been marked as RESOLVED.\n\n"
            f"If the problem still exists, please submit a new complaint."
            + footer
        )
    else:
        return False  # no email for Pending

    return _send_email(to_email, subject, body)


def send_resolved_email(to_email, user_name, complaint_id, title):
    return send_status_email(to_email, user_name, complaint_id, title, "Resolved")


def get_complaint_with_user(cursor, complaint_id):
    cursor.execute(
        "SELECT c.id, c.title, c.status, c.department_id, u.name AS user_name, u.email AS user_email "
        "FROM complaints c JOIN users u ON c.user_id = u.id "
        "WHERE c.id = %s",
        (complaint_id,)
    )
    return cursor.fetchone()


@app.route("/")
def home():
    return redirect("/login")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])
        role = request.form["role"]

        db = get_db()
        cursor = db.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)",
                (name, email, password, role)
            )
            db.commit()
        except mysql.connector.IntegrityError:
            return render_template("register.html", error="This email is already registered.")
        finally:
            cursor.close()
            db.close()
        return redirect("/login")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        db.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            return redirect("/dashboard")
        return render_template("login.html", error="Wrong email or password.")
    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")
    db = get_db()
    cursor = db.cursor(dictionary=True)
    if session["role"] == "admin":
        cursor.execute("SELECT status, COUNT(*) AS total FROM complaints GROUP BY status")
    else:
        cursor.execute(
            "SELECT status, COUNT(*) AS total FROM complaints WHERE user_id = %s GROUP BY status",
            (session["user_id"],)
        )
    counts = {s: 0 for s in STATUSES}
    for row in cursor.fetchall():
        counts[row["status"]] = row["total"]
    cursor.close()
    db.close()

    stats = {
        "total": sum(counts.values()),
        "pending": counts["Pending"],
        "handled": counts["Assigned"] + counts["In Progress"],
        "resolved": counts["Resolved"],
    }
    return render_template("dashboard.html", name=session["name"], role=session["role"], stats=stats)


@app.route("/submit-complaint", methods=["GET", "POST"])
def submit_complaint():
    if "user_id" not in session:
        return redirect("/login")

    if request.method == "POST":
        title = request.form["title"]
        category = request.form["category"]
        description = request.form["description"]

        photo_name = None
        file = request.files.get("photo")
        if file and file.filename != "":
            if not allowed_file(file.filename):
                return "Only png, jpg, jpeg, gif images are allowed."
            photo_name = str(uuid.uuid4()) + "_" + secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], photo_name))

        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "INSERT INTO complaints (user_id, title, category, description, photo) "
            "VALUES (%s, %s, %s, %s, %s)",
            (session["user_id"], title, category, description, photo_name)
        )
        db.commit()
        cursor.close()
        db.close()
        return redirect("/my-complaints")

    return render_template("submit_complaint.html")


@app.route("/my-complaints")
def my_complaints():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        "SELECT c.*, d.name AS department "
        "FROM complaints c LEFT JOIN departments d ON c.department_id = d.id "
        "WHERE c.user_id = %s ORDER BY c.created_at DESC",
        (session["user_id"],)
    )
    complaints = cursor.fetchall()
    cursor.close()
    db.close()
    return render_template("my_complaints.html", complaints=complaints)


# ---------------- ADMIN SIDE ----------------

@app.route("/admin/complaints")
def admin_complaints():
    denied = admin_only()
    if denied:
        return denied

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        "SELECT c.*, u.name AS user_name, d.name AS department "
        "FROM complaints c "
        "JOIN users u ON c.user_id = u.id "
        "LEFT JOIN departments d ON c.department_id = d.id "
        "ORDER BY c.created_at DESC"
    )
    complaints = cursor.fetchall()
    cursor.execute("SELECT * FROM departments ORDER BY name")
    departments = cursor.fetchall()
    cursor.close()
    db.close()
    return render_template(
        "admin_complaints.html",
        complaints=complaints,
        departments=departments,
        statuses=STATUSES
    )


@app.route("/admin/update/<int:complaint_id>", methods=["POST"])
def admin_update(complaint_id):
    denied = admin_only()
    if denied:
        return denied

    department_id = request.form.get("department_id") or None
    status = request.form.get("status")

    if status not in STATUSES:
        abort(400)

    # If a department is chosen while still Pending, move it to Assigned
    if department_id and status == "Pending":
        status = "Assigned"

    db = get_db()
    cursor = db.cursor(dictionary=True)
    complaint = get_complaint_with_user(cursor, complaint_id)
    if complaint is None:
        cursor.close()
        db.close()
        abort(404)

    cursor.execute(
        "UPDATE complaints SET department_id = %s, status = %s WHERE id = %s",
        (department_id, status, complaint_id)
    )
    db.commit()

    department_name = None
    if department_id:
        cursor.execute("SELECT name FROM departments WHERE id = %s", (department_id,))
        row = cursor.fetchone()
        if row:
            department_name = row["name"]

    cursor.close()
    db.close()

    flash(f"Complaint #{complaint_id} updated.", "success")

    # Email the customer when the status changed, or when it was re-assigned to another department
    new_department = int(department_id) if department_id else None
    status_changed = status != complaint["status"]
    reassigned = status == "Assigned" and new_department != complaint["department_id"]

    if (status_changed or reassigned) and status in ("Assigned", "In Progress", "Resolved"):
        if send_status_email(complaint["user_email"], complaint["user_name"],
                             complaint_id, complaint["title"], status, department_name):
            flash(f"Email sent to {complaint['user_email']}.", "success")
        else:
            flash("Saved, but the email could not be sent. Reason: " + email_error["text"], "warning")

    return redirect("/admin/complaints")


@app.route("/admin/resolve/<int:complaint_id>", methods=["POST"])
def admin_resolve(complaint_id):
    denied = admin_only()
    if denied:
        return denied

    db = get_db()
    cursor = db.cursor(dictionary=True)
    complaint = get_complaint_with_user(cursor, complaint_id)
    if complaint is None:
        cursor.close()
        db.close()
        abort(404)

    if complaint["status"] == "Resolved":
        cursor.close()
        db.close()
        flash(f"Complaint #{complaint_id} is already resolved.", "info")
        return redirect("/admin/complaints")

    cursor.execute("UPDATE complaints SET status = 'Resolved' WHERE id = %s", (complaint_id,))
    db.commit()
    cursor.close()
    db.close()

    flash(f"Complaint #{complaint_id} marked as resolved.", "success")

    if send_resolved_email(complaint["user_email"], complaint["user_name"],
                           complaint_id, complaint["title"]):
        flash(f"Email sent to {complaint['user_email']}.", "success")
    else:
        flash("Marked as resolved, but the email could not be sent. Reason: " + email_error["text"], "warning")

    return redirect("/admin/complaints")


@app.route("/admin/reports")
def admin_reports():
    denied = admin_only()
    if denied:
        return denied

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT status, COUNT(*) AS total FROM complaints GROUP BY status")
    status_counts = {s: 0 for s in STATUSES}
    for row in cursor.fetchall():
        status_counts[row["status"]] = row["total"]

    cursor.execute(
        "SELECT d.name, COUNT(c.id) AS total "
        "FROM departments d LEFT JOIN complaints c ON c.department_id = d.id "
        "GROUP BY d.id, d.name ORDER BY d.name"
    )
    by_department = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) AS total FROM complaints WHERE department_id IS NULL")
    unassigned = cursor.fetchone()["total"]

    cursor.close()
    db.close()

    return render_template(
        "reports.html",
        status_counts=status_counts,
        by_department=by_department,
        unassigned=unassigned,
        total=sum(status_counts.values())
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# This must always be the LAST lines of the file
if __name__ == "__main__":
    app.run(debug=True)
