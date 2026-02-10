from flask import Flask, render_template, request, redirect, url_for, jsonify, session, send_file
import sqlite3, os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

app = Flask(__name__)
# ---------- FILE UPLOAD CONFIG ----------

app.secret_key = "rgv_admission_secret"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
PDF_FOLDER = os.path.join(BASE_DIR, "static", "pdfs")


app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB total
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER



os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PDF_FOLDER, exist_ok=True)

# ---------------- DB ----------------
def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def create_tables():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        application_id TEXT UNIQUE,
        full_name TEXT, gender TEXT, dob TEXT,
        nationality TEXT, aadhaar_number TEXT,
        mobile TEXT, email TEXT, parent_mobile TEXT,
        address TEXT, father_name TEXT, mother_name TEXT,
        annual_income TEXT, branch TEXT,
        status TEXT DEFAULT 'Pending',
        remarks TEXT,
        deleted INTEGER DEFAULT 0,
        applied_date TEXT, last_updated TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS academics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        application_id TEXT,
        ssc_board TEXT, ssc_roll TEXT, ssc_year TEXT,
        inter_board TEXT, inter_roll TEXT, inter_year TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        application_id TEXT,
        photo TEXT, signature TEXT,
        ssc_marks TEXT, inter_marks TEXT, aadhaar TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS admin (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE, password TEXT
    )
    """)

    conn.commit()
    conn.close()

def create_default_admin():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM admin WHERE username='admin'")
    if not cur.fetchone():
        cur.execute("INSERT INTO admin VALUES (NULL,?,?)", ("admin", "admin123"))
        conn.commit()
    conn.close()

def save_file(file, tag, app_id):
    if not file or file.filename == "":
        return None

    filename = file.filename.replace(" ", "_")
    name = f"{app_id}_{tag}_{filename}"
    path = os.path.join(UPLOAD_FOLDER, name)

    try:
        file.save(path)
        return f"/static/uploads/{name}"
    except Exception as e:
        print("File upload error:", e)
        return None

# ---------------- PAGES ----------------
@app.route("/")
def home():
    return render_template("index.html")

@app.route("/admission")
def admission():
    return render_template("admission.html")

@app.route("/apply_for_admission")
def apply_for_admission():
    return render_template("apply_for_admission.html")

@app.route("/application_status")
def application_status():
    return render_template("application_status.html")

@app.route("/contact_us")
def contact():
    return render_template("contact_us.html")

@app.route("/admin_login")
def admin_login():
    return render_template("admin_login.html")

@app.route("/admin_dash")
def admin_dash():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    return render_template("admin_dash.html")

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))

# ---------------- APPLY ----------------
@app.route("/api/apply", methods=["POST"])
def api_apply():
    d = request.form
    f = request.files

    app_id = "RGV" + datetime.now().strftime("%Y%m%d%H%M%S")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
    INSERT INTO applications (
        application_id, full_name, gender, dob, nationality,
        aadhaar_number, mobile, email, parent_mobile, address,
        father_name, mother_name, annual_income, branch,
        status, remarks, deleted, applied_date, last_updated
    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        app_id, d.get("fullName"), d.get("gender"), d.get("dob"),
        d.get("nationality"), d.get("aadhaar"),
        d.get("mobile"), d.get("email"), d.get("parentMobile"),
        d.get("address"), d.get("fatherName"), d.get("motherName"),
        d.get("annualIncome"), d.get("branch"),
        "Pending", "", 0, now, now
    ))

    cur.execute("""
    INSERT INTO academics VALUES (NULL,?,?,?,?,?,?,?)
    """, (
        app_id, d.get("sscBoard"), d.get("sscRollNo"), d.get("sscYear"),
        d.get("interBoard"), d.get("interRollNo"), d.get("interYear")
    ))

    cur.execute("""
    INSERT INTO documents VALUES (NULL,?,?,?,?,?,?)
    """, (
        app_id,
        save_file(f.get("photo"), "photo", app_id),
        save_file(f.get("signature"), "signature", app_id),
        save_file(f.get("sscMarksheet"), "ssc", app_id),
        save_file(f.get("interMarksheet"), "inter", app_id),
        save_file(f.get("aadhaarPdf"), "aadhaar", app_id)
    ))

    conn.commit()
    conn.close()
    return jsonify({"success": True, "application_id": app_id})

# ---------------- ADMIN APIs ----------------
@app.route("/api/admin/login", methods=["POST"])
def admin_login_api():
    d = request.json
    conn = get_db_connection()
    admin = conn.execute(
        "SELECT * FROM admin WHERE username=? AND password=?",
        (d["username"], d["password"])
    ).fetchone()
    conn.close()
    if admin:
        session["admin_logged_in"] = True
        return jsonify({"success": True})
    return jsonify({"success": False})

@app.route("/api/admin/applications")
def admin_applications():
    if not session.get("admin_logged_in"):
        return jsonify([])

    status = request.args.get("status")
    deleted = request.args.get("deleted")
    search = request.args.get("search")

    query = "SELECT * FROM applications WHERE 1=1"
    params = []

    if status:
        query += " AND status=?"
        params.append(status)

    if deleted == "1":
        query += " AND deleted=1"
    else:
        query += " AND deleted=0"

    if search:
        query += " AND (application_id LIKE ? OR mobile LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])

    query += " ORDER BY applied_date DESC"

    conn = get_db_connection()
    rows = conn.execute(query, params).fetchall()
    conn.close()

    return jsonify([dict(r) for r in rows])


@app.route("/api/admin/delete/<app_id>", methods=["POST"])
def delete_application(app_id):
    conn = get_db_connection()
    conn.execute(
        "UPDATE applications SET deleted=1 WHERE application_id=?",
        (app_id,)
    )
    conn.commit()
    conn.close()
    return jsonify({"success": True})

@app.route("/api/admin/application/<app_id>")
def admin_application(app_id):
    conn = get_db_connection()
    s = conn.execute("SELECT * FROM applications WHERE application_id=?", (app_id,)).fetchone()
    a = conn.execute("SELECT * FROM academics WHERE application_id=?", (app_id,)).fetchone()
    d = conn.execute("SELECT * FROM documents WHERE application_id=?", (app_id,)).fetchone()
    conn.close()
    return jsonify({"success": True, "student": dict(s), "academics": dict(a), "documents": dict(d)})

@app.route("/api/admin/update-status", methods=["POST"])
def update_status():
    d = request.json
    conn = get_db_connection()
    conn.execute("""
        UPDATE applications
        SET status=?, remarks=?, last_updated=?
        WHERE application_id=?
    """, (d["status"], d["remarks"],
          datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
          d["application_id"]))
    conn.commit()
    conn.close()
    return jsonify({"success": True})

@app.route("/api/admin/application/<app_id>/pdf")
def download_pdf(app_id):
    conn = get_db_connection()
    s = conn.execute("SELECT * FROM applications WHERE application_id=?", (app_id,)).fetchone()
    a = conn.execute("SELECT * FROM academics WHERE application_id=?", (app_id,)).fetchone()
    conn.close()

    path = os.path.join(PDF_FOLDER, f"{app_id}.pdf")
    c = canvas.Canvas(path, pagesize=A4)
    y = 800

    def draw(text):
        nonlocal y
        c.drawString(40, y, text)
        y -= 18

    draw(f"Application ID: {s['application_id']}")
    draw(f"Name: {s['full_name']}")
    draw(f"Gender: {s['gender']}")
    draw(f"Date Of Birth: {s['dob']}")
    draw(f"Branch: {s['branch']}")
    draw(f"Nationality: {s['nationality']}")
    draw(f"Aadhaar Number: {s['aadhaar_number']}")
    draw(f"Mobile: {s['mobile']}")
    draw(f"Email: {s['email']}")
    draw(f"Father Name: {s['father_name']}")
    draw(f"Mother Name: {s['mother_name']}")
    draw(f"Parent Mobile: {s['parent_mobile']}")
    draw(f"Address: {s['address']}")
    draw(f"Annual Income: {s['annual_income']}")
    draw(f"Applied Date: {s['applied_date']}")
    draw(f"Status: {s['status']}")

    draw(f"Remarks: {s['remarks']}")
    draw("")
    draw("Academic Details")
    draw(f"SSC: {a['ssc_board']} ({a['ssc_year']})")
    draw(f"Inter: {a['inter_board']} ({a['inter_year']})")

    c.save()
    return send_file(path, as_attachment=True)

#i added this for count


@app.route("/api/admin/counts")
def admin_counts():
    if not session.get("admin_logged_in"):
        return jsonify({})

    conn = get_db_connection()
    cur = conn.cursor()

    counts = {}
    for status in ["Pending", "Approved", "Rejected"]:
        cur.execute(
            "SELECT COUNT(*) FROM applications WHERE status=? AND deleted=0",
            (status,)
        )
        counts[status] = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM applications WHERE deleted=1")
    counts["Deleted"] = cur.fetchone()[0]

    conn.close()
    return jsonify(counts)

# i added this for password change

@app.route("/api/admin/change-password", methods=["POST"])
def change_admin_password():
    if not session.get("admin_logged_in"):
        return jsonify({"success": False, "message": "Unauthorized"})

    data = request.json
    old_password = data.get("old_password")
    new_password = data.get("new_password")

    conn = get_db_connection()
    cur = conn.cursor()

    # verify old password
    admin = cur.execute(
        "SELECT * FROM admin WHERE username='admin' AND password=?",
        (old_password,)
    ).fetchone()

    if not admin:
        conn.close()
        return jsonify({"success": False, "message": "Current password is incorrect"})

    # update password
    cur.execute(
        "UPDATE admin SET password=? WHERE username='admin'",
        (new_password,)
    )
    conn.commit()
    conn.close()

    return jsonify({"success": True})


# i added this for delete restoration

#@app.route("/api/admin/restore/<app_id>", methods=["POST"])
#def restore_application(app_id):
#    conn = get_db_connection()
#    conn.execute(
#        "UPDATE applications SET deleted=0 WHERE application_id=?",
#        (app_id,)
#    )
#    conn.commit()
#    conn.close()
#    return jsonify({"success": True})



@app.route("/api/status", methods=["POST"])
def api_status():
    d = request.json
    conn = get_db_connection()
    row = conn.execute("""
        SELECT application_id, full_name, branch,
               applied_date, last_updated, status, remarks
        FROM applications
        WHERE application_id=? AND mobile=? AND deleted=0
    """, (d["applicationId"], d["mobile"])).fetchone()
    conn.close()

    if not row:
        return jsonify({"found": False})

    return jsonify({
        "found": True,
        "application_id": row["application_id"],
        "full_name": row["full_name"],
        "branch": row["branch"],
        "applied_date": row["applied_date"],
        "last_updated": row["last_updated"],
        "remarks": row["remarks"],
        "status": row["status"]
    })

# ---------------- MAIN ----------------
import os

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


