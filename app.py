
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, send_from_directory
)
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps

app = Flask(__name__)
app.secret_key = "student_notes_portal_secret_key"

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# Database connection
def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


# Create database tables
def create_tables():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            subject TEXT NOT NULL,
            filename TEXT NOT NULL,
            student_id INTEGER,
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)

    conn.commit()
    conn.close()


# Login required decorator
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "student_id" not in session:
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


# Check PDF extension
def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# Home page
@app.route("/")
def home():
    return redirect(url_for("login"))


# Student registration
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or not email or not password:
            flash("Please fill in all fields.")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        conn = get_db()

        try:
            conn.execute(
                "INSERT INTO students (name, email, password) VALUES (?, ?, ?)",
                (name, email, hashed_password)
            )
            conn.commit()
            flash("Registration successful. Please log in.")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("Email already registered.")

        finally:
            conn.close()

    return render_template("register.html")


# Student login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        conn = get_db()
        student = conn.execute(
            "SELECT * FROM students WHERE email = ?",
            (email,)
        ).fetchone()
        conn.close()

        if student and check_password_hash(student["password"], password):
            session["student_id"] = student["id"]
            session["student_name"] = student["name"]
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.")

    return render_template("login.html")


# Student dashboard and search
@app.route("/dashboard")
@login_required
def dashboard():
    search = request.args.get("search", "").strip()

    conn = get_db()

    if search:
        materials = conn.execute("""
            SELECT materials.*, students.name
            FROM materials
            JOIN students ON materials.student_id = students.id
            WHERE materials.title LIKE ? OR materials.subject LIKE ?
            ORDER BY materials.id DESC
        """, (f"%{search}%", f"%{search}%")).fetchall()
    else:
        materials = conn.execute("""
            SELECT materials.*, students.name
            FROM materials
            JOIN students ON materials.student_id = students.id
            ORDER BY materials.id DESC
        """).fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        materials=materials,
        search=search
    )


# Upload study materials
@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        title = request.form["title"].strip()
        subject = request.form["subject"].strip()
        file = request.files.get("file")

        if not title or not subject or not file or not file.filename:
            flash("Please fill in all fields and select a PDF.")
            return redirect(url_for("upload"))

        if not allowed_file(file.filename):
            flash("Only PDF files are allowed.")
            return redirect(url_for("upload"))

        filename = secure_filename(file.filename)

        if not filename:
            flash("Invalid filename.")
            return redirect(url_for("upload"))

        # Avoid overwriting an existing file
        stored_filename = f"{session['student_id']}_{filename}"
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], stored_filename))

        conn = get_db()
        conn.execute("""
            INSERT INTO materials (title, subject, filename, student_id)
            VALUES (?, ?, ?, ?)
        """, (
            title,
            subject,
            stored_filename,
            session["student_id"]
        ))
        conn.commit()
        conn.close()

        flash("Notes uploaded successfully.")
        return redirect(url_for("dashboard"))

    return render_template("upload.html")


# Download study materials
@app.route("/download/<int:material_id>")
@login_required
def download(material_id):
    conn = get_db()
    material = conn.execute(
        "SELECT filename FROM materials WHERE id = ?",
        (material_id,)
    ).fetchone()
    conn.close()

    if material is None:
        flash("Material not found.")
        return redirect(url_for("dashboard"))

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        material["filename"],
        as_attachment=True
    )


# Student logout
@app.route("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    create_tables()
    app.run(debug=True)
