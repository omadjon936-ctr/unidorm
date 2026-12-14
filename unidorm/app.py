import os
import random
from datetime import date
from functools import wraps

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    if os.path.exists(".env"):
        with open(".env", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

from flask import (
    Flask, render_template, request, redirect, url_for, flash, jsonify
)
from flask_login import (
    LoginManager, login_user, logout_user, login_required, current_user
)
from werkzeug.security import generate_password_hash
from database import get_db, close_db, init_db, get_user_by_id, get_user_by_login
from vacancy_service import (
    get_rooms_with_occupancy,
    find_best_available_rooms,
    get_dormitory_summary,
    get_universities_with_stats,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "unidorm-multitenant-key")
app.teardown_appcontext(close_db)

login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message = "Tizimdan foydalanish uchun shaxsiy hisobingizga kiring."
login_manager.login_message_category = "warning"
login_manager.init_app(app)


@login_manager.user_loader
def load_user(user_id):
    return get_user_by_id(int(user_id))


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ("superadmin", "uni_admin"):
            flash("Ushbu bo'limga faqat OTM yoki tizim administratori kira oladi.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return decorated_function


def superadmin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "superadmin":
            flash("Bu amal faqat Respublika Platforma Administratori uchun ruxsat etilgan.", "danger")
            return redirect(url_for("admin_dashboard"))
        return f(*args, **kwargs)
    return decorated_function


# ==================== KIRISH VA RO'YXATDAN O'TISH ====================

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    universities = get_universities_with_stats()
    selected_uni = request.args.get("uni_id", type=int)

    if request.method == "POST":
        login_type = request.form.get("login_type", "student")  # 'student', 'uni_admin', 'superadmin'
        university_id = request.form.get("university_id", type=int)
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password", "")

        if login_type == "superadmin":
            user = get_user_by_login(login_id, role="superadmin")
            if user and user.check_password(password):
                login_user(user)
                return redirect(url_for("admin_dashboard"))
            flash("Super Admin logini yoki paroli noto'g'ri.", "danger")

        elif login_type == "uni_admin":
            if not university_id:
                flash("Iltimos, o'z universitetingizni tanlang.", "warning")
                return render_template("login.html", universities=universities, selected_uni=selected_uni)
            user = get_user_by_login(login_id, university_id=university_id, role="uni_admin")
            if user and user.check_password(password):
                login_user(user)
                return redirect(url_for("admin_dashboard"))
            flash("Tanlangan OTM bo'yicha Admin logini yoki paroli noto'g'ri.", "danger")
            selected_uni = university_id

        else:
            if not university_id:
                flash("Iltimos, avval o'z oliy ta'lim muassasangizni (OTM) tanlang.", "warning")
                return render_template("login.html", universities=universities, selected_uni=selected_uni)
            user = get_user_by_login(login_id, university_id=university_id, role="student")
            if user and user.check_password(password):
                login_user(user)
                return redirect(url_for("student_dashboard"))
            flash("Tanlangan OTM bo'yicha Talaba ID/Email yoki parol noto'g'ri.", "danger")
            selected_uni = university_id

    return render_template("login.html", universities=universities, selected_uni=selected_uni)


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    universities = get_universities_with_stats()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        student_code = request.form.get("student_code", "").strip() or f"39126{random.randint(1000000, 9999999)}"
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        university_id = request.form.get("university_id", type=int)
        faculty = request.form.get("faculty", "").strip()
        group_name = request.form.get("group_name", "").strip()
        course = request.form.get("course", type=int) or 1
        gender = request.form.get("gender", "erkak")

        if not full_name or not email or not password or not university_id:
            flash("Barcha majburiy maydonlarni to'ldiring.", "danger")
            return render_template("register.html", universities=universities)

        if len(password) < 6:
            flash("Parol kamida 6 ta belgidan iborat bo'lishi shart.", "danger")
            return render_template("register.html", universities=universities)

        if get_user_by_login(email) or get_user_by_login(student_code):
            flash("Ushbu Email yoki Talaba ID raqami tizimda allaqachon ro'yxatdan o'tgan.", "warning")
            return render_template("register.html", universities=universities)

        db = get_db()
        cur = db.cursor()
        cur.execute(
            '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, faculty, group_name, course, gender, university_id)
               VALUES (?, ?, ?, ?, ?, 'student', ?, ?, ?, ?, ?)''',
            (student_code, full_name, email, phone, generate_password_hash(password), faculty, group_name, course, gender, university_id),
        )
        db.commit()

        new_user = get_user_by_id(cur.lastrowid)
        login_user(new_user)
        flash("Talaba shaxsiy kabineti muvaffaqiyatli yaratildi.", "success")
        return redirect(url_for("student_dashboard"))

    return render_template("register.html", universities=universities)


@app.route("/universities-directory")
def public_universities():
    universities = get_universities_with_stats()
    selected_id = request.args.get("id", type=int)
    selected_uni = None
    rooms = []
    if selected_id:
        selected_uni = next((u for u in universities if u["id"] == selected_id), None)
        if selected_uni:
            rooms = get_rooms_with_occupancy(university_id=selected_id)
    return render_template(
        "universities_directory.html",
        universities=universities,
        selected_uni=selected_uni,
        rooms=rooms,
    )


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Tizimdan xavfsiz chiqdingiz.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    if current_user.role in ("superadmin", "uni_admin"):
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("student_dashboard"))


# ==================== TALABA SHAXSIY KABINETI ====================

@app.route("/student")
@login_required
def student_dashboard():
    if current_user.role != "student":
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    universities = get_universities_with_stats()
    my_uni = next((u for u in universities if u["id"] == current_user.university_id), None)

    available_rooms = find_best_available_rooms(
        university_id=current_user.university_id,
        gender=current_user.gender,
    )
    my_assignments = db.execute(
        '''
        SELECT a.*, r.building, r.room_number, r.floor, r.monthly_price, uni.short_name AS university_short
        FROM assignments a
        JOIN rooms r ON a.room_id = r.id
        JOIN universities uni ON r.university_id = uni.id
        WHERE a.student_id = ?
        ORDER BY a.created_at DESC
        ''',
        (current_user.id,),
    ).fetchall()

    active_assignment = next((a for a in my_assignments if a["status"] == "faol"), None)

    my_payments = db.execute(
        "SELECT * FROM payments WHERE student_id = ? ORDER BY paid_at DESC",
        (current_user.id,),
    ).fetchall()
    total_paid = sum(p["amount"] for p in my_payments if p["status"] == "tolangan")

    return render_template(
        "student_dashboard.html",
        universities=universities,
        my_uni=my_uni,
        available_rooms=available_rooms,
        my_assignments=my_assignments,
        active_assignment=active_assignment,
        my_payments=my_payments,
        total_paid=total_paid,
    )


@app.route("/student/university/<int:uni_id>")
@login_required
def student_university_detail(uni_id):
    if current_user.role != "student":
        return redirect(url_for("admin_dashboard"))

    universities = get_universities_with_stats()
    uni = next((u for u in universities if u["id"] == uni_id), None)
    if not uni:
        flash("Universitet topilmadi.", "danger")
        return redirect(url_for("student_dashboard"))

    gender_filter = request.args.get("gender", "")
    rooms = get_rooms_with_occupancy(university_id=uni_id, gender=gender_filter)
    return render_template(
        "student_university.html",
        uni=uni,
        rooms=rooms,
        gender_filter=gender_filter,
    )


@app.route("/student/apply/<int:room_id>", methods=["POST"])
@login_required
def apply_room(room_id):
    if current_user.role != "student":
        return redirect(url_for("dashboard"))

    db = get_db()
    existing = db.execute(
        "SELECT id FROM assignments WHERE student_id = ? AND status IN ('faol', 'kutilmoqda')",
        (current_user.id,),
    ).fetchone()
    if existing:
        flash("Sizda allaqachon faol order yoki ko'rib chiqilayotgan ariza mavjud.", "warning")
        return redirect(url_for("student_dashboard"))

    rooms = get_rooms_with_occupancy()
    room = next((r for r in rooms if r["id"] == room_id), None)
    if not room or not room["is_available"]:
        flash("Tanlangan xonada bo'sh o'rin mavjud emas.", "danger")
        return redirect(url_for("student_dashboard"))

    if room["university_id"] != current_user.university_id:
        flash("Siz faqat o'zingiz tahsil olayotgan OTM yotoqxonasiga ariza yubora olasiz.", "warning")
        return redirect(url_for("student_dashboard"))

    note = request.form.get("note", "").strip() or "Talaba shaxsiy kabineti orqali elektron ariza"
    db.execute(
        "INSERT INTO assignments (student_id, room_id, check_in_date, status, note) VALUES (?, ?, ?, 'kutilmoqda', ?)",
        (current_user.id, room_id, date.today().isoformat(), note),
    )
    db.commit()
    flash(f"Ariza qabul qilindi: {room['university_short']}, {room['building']}, {room['room_number']}-xona.", "success")
    return redirect(url_for("student_dashboard"))


@app.route("/student/auto-assign", methods=["POST"])
@login_required
def student_auto_assign():
    db = get_db()
    existing = db.execute(
        "SELECT id FROM assignments WHERE student_id = ? AND status IN ('faol', 'kutilmoqda')",
        (current_user.id,),
    ).fetchone()
    if existing:
        flash("Sizda allaqachon faol order yoki ko'rib chiqilayotgan ariza mavjud.", "warning")
        return redirect(url_for("student_dashboard"))

    best_rooms = find_best_available_rooms(
        university_id=current_user.university_id,
        gender=current_user.gender,
    )
    if not best_rooms:
        flash("Hozircha OTMingizda mos bo'sh o'rinlar mavjud emas.", "danger")
        return redirect(url_for("student_dashboard"))

    best = best_rooms[0]
    db.execute(
        "INSERT INTO assignments (student_id, room_id, check_in_date, status, note) VALUES (?, ?, ?, 'kutilmoqda', ?)",
        (current_user.id, best["room_id"], date.today().isoformat(), "Bo'sh joylarni avtomatik taqsimlash moduli orqali"),
    )
    db.commit()
    flash(
        f"Avtomatik tizim eng maqbul xonani biriktirdi: {best['building']}, {best['room_number']}-xona "
        f"({best['monthly_price']:,} so'm/oy). Ma'muriyat tasdig'i kutilmoqda.",
        "success",
    )
    return redirect(url_for("student_dashboard"))


@app.route("/student/pay", methods=["POST"])
@login_required
def student_pay():
    amount = request.form.get("amount", type=int)
    month_label = request.form.get("month_label", "").strip()
    payment_method = request.form.get("payment_method", "Payme").strip()

    if not amount or amount <= 0 or not month_label:
        flash("To'lov summasi va hisob davrini kiriting.", "danger")
        return redirect(url_for("student_dashboard"))

    prefix = {"Payme": "PM", "Click": "CL", "Uzum Bank": "UZ"}.get(payment_method, "TX")
    txn_id = f"{prefix}-{random.randint(10000000, 99999999)}"

    db = get_db()
    db.execute(
        "INSERT INTO payments (student_id, amount, month_label, payment_method, transaction_id, status) VALUES (?, ?, ?, ?, ?, 'tolangan')",
        (current_user.id, amount, month_label, payment_method, txn_id),
    )
    db.commit()
    flash(f"To'lov muvaffaqiyatli amalga oshirildi. Chek raqami: {txn_id}", "success")
    return redirect(url_for("student_dashboard"))


# ==================== MULTI-TENANT ADMIN PANEL ====================

@app.route("/admin")
@login_required
@admin_required
def admin_dashboard():
    db = get_db()
    q = request.args.get("q", "").strip()

    # Agar uni_admin bo'lsa, faqat o'z universitetini ko'radi va boshqaradi!
    if current_user.role == "uni_admin":
        effective_uni_id = current_user.university_id
    else:
        effective_uni_id = request.args.get("university_id", type=int)

    all_universities = get_universities_with_stats()
    if current_user.role == "uni_admin":
        universities = [u for u in all_universities if u["id"] == current_user.university_id]
    else:
        universities = all_universities

    rooms = get_rooms_with_occupancy(university_id=effective_uni_id, search=q)

    # Students filtered by university
    student_sql = '''
        SELECT u.*, uni.short_name AS university_short,
               (SELECT r.building || ', ' || r.room_number || '-xona'
                FROM assignments a JOIN rooms r ON a.room_id = r.id
                WHERE a.student_id = u.id AND a.status = 'faol' LIMIT 1) AS active_room
        FROM users u
        LEFT JOIN universities uni ON u.university_id = uni.id
        WHERE u.role = 'student'
    '''
    s_params = []
    if effective_uni_id:
        student_sql += " AND u.university_id = ?"
        s_params.append(effective_uni_id)
    if q:
        student_sql += " AND (u.full_name LIKE ? OR u.email LIKE ? OR u.student_code LIKE ?)"
        s_params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    student_sql += " ORDER BY u.created_at DESC"
    students = db.execute(student_sql, s_params).fetchall()

    # Assignments filtered by university
    assign_sql = '''
        SELECT a.*, u.full_name AS student_name, u.student_code, u.email AS student_email,
               r.building, r.room_number, uni.short_name AS university_short
        FROM assignments a
        JOIN users u ON a.student_id = u.id
        JOIN rooms r ON a.room_id = r.id
        JOIN universities uni ON r.university_id = uni.id
        WHERE 1=1
    '''
    a_params = []
    if effective_uni_id:
        assign_sql += " AND r.university_id = ?"
        a_params.append(effective_uni_id)
    assign_sql += " ORDER BY CASE WHEN a.status = 'kutilmoqda' THEN 0 ELSE 1 END, a.created_at DESC"
    assignments = db.execute(assign_sql, a_params).fetchall()

    # Payments filtered by university
    pay_sql = '''
        SELECT p.*, u.full_name AS student_name, u.student_code, uni.short_name AS university_short
        FROM payments p
        JOIN users u ON p.student_id = u.id
        LEFT JOIN universities uni ON u.university_id = uni.id
        WHERE 1=1
    '''
    p_params = []
    if effective_uni_id:
        pay_sql += " AND u.university_id = ?"
        p_params.append(effective_uni_id)
    pay_sql += " ORDER BY p.paid_at DESC"
    payments = db.execute(pay_sql, p_params).fetchall()

    # OTM Adminlari ro'yxati (SuperAdmin uchun)
    uni_admins = []
    if current_user.role == "superadmin":
        uni_admins = db.execute(
            '''
            SELECT u.*, uni.short_name AS university_short, uni.name AS university_name
            FROM users u
            LEFT JOIN universities uni ON u.university_id = uni.id
            WHERE u.role = 'uni_admin'
            ORDER BY uni.name
            '''
        ).fetchall()

    summary = get_dormitory_summary(effective_uni_id)
    total_revenue = sum(p["amount"] for p in payments if p["status"] == "tolangan")
    pending_count = sum(1 for a in assignments if a["status"] == "kutilmoqda")

    return render_template(
        "admin_dashboard.html",
        universities=universities,
        all_universities=all_universities,
        uni_admins=uni_admins,
        rooms=rooms,
        students=students,
        assignments=assignments,
        payments=payments,
        summary=summary,
        total_revenue=total_revenue,
        pending_count=pending_count,
        q=q,
        selected_uni=effective_uni_id,
    )


# --- OTM ADMINLARINI YARATISH / O'CHIRISH (SUPERADMIN) ---
@app.route("/admin/uni-admins/add", methods=["POST"])
@login_required
@superadmin_required
def add_uni_admin():
    university_id = request.form.get("university_id", type=int)
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "").strip()

    if not university_id or not full_name or not email or len(password) < 6:
        flash("OTM, F.I.O, email va kamida 6 belgili parolni kiriting.", "danger")
        return redirect(url_for("admin_dashboard"))

    if get_user_by_login(email):
        flash("Bu email tizimda band.", "warning")
        return redirect(url_for("admin_dashboard"))

    code = f"ADM-{random.randint(1000, 9999)}"
    db = get_db()
    db.execute(
        '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, gender, university_id)
           VALUES (?, ?, ?, ?, ?, 'uni_admin', 'erkak', ?)''',
        (code, full_name, email, phone, generate_password_hash(password), university_id),
    )
    db.commit()
    flash(f"OTM administratori ({email}) muvaffaqiyatli yaratildi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/uni-admins/delete/<int:user_id>", methods=["POST"])
@login_required
@superadmin_required
def delete_uni_admin(user_id):
    db = get_db()
    db.execute("DELETE FROM users WHERE id = ? AND role = 'uni_admin'", (user_id,))
    db.commit()
    flash("OTM administratori o'chirildi.", "info")
    return redirect(url_for("admin_dashboard"))


# --- UNIVERSITETLAR CRUD (QO'SHISH VA TAHRIRLASH) ---
@app.route("/admin/universities/add", methods=["POST"])
@login_required
@superadmin_required
def add_university():
    name = request.form.get("name", "").strip()
    short_name = request.form.get("short_name", "").strip()
    city = request.form.get("city", "").strip()
    address = request.form.get("address", "").strip()
    department = request.form.get("department", "").strip() or "Talabalar turar joylari direksiyasi"
    phone = request.form.get("phone", "").strip() or "+998 71 200-00-00"

    if not name or not short_name or not city:
        flash("OTMning asosiy rekvizitlarini kiriting.", "danger")
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    if db.execute("SELECT id FROM universities WHERE name = ?", (name,)).fetchone():
        flash("Ushbu OTM tizimda mavjud.", "warning")
        return redirect(url_for("admin_dashboard"))

    db.execute(
        "INSERT INTO universities (name, short_name, city, address, department, phone) VALUES (?, ?, ?, ?, ?, ?)",
        (name, short_name, city, address or city, department, phone),
    )
    db.commit()
    flash(f"{short_name} reyestrga kiritildi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/universities/edit/<int:uni_id>", methods=["POST"])
@login_required
@admin_required
def edit_university(uni_id):
    # OTM admin faqat o'z universiteti ma'lumotlarini tahrirlay oladi!
    if current_user.role == "uni_admin" and current_user.university_id != uni_id:
        flash("Siz faqat o'z universitetingiz ma'lumotlarini tahrirlay olasiz.", "danger")
        return redirect(url_for("admin_dashboard"))

    name = request.form.get("name", "").strip()
    short_name = request.form.get("short_name", "").strip()
    city = request.form.get("city", "").strip()
    address = request.form.get("address", "").strip()
    department = request.form.get("department", "").strip()
    phone = request.form.get("phone", "").strip()

    db = get_db()
    db.execute(
        '''UPDATE universities SET name=?, short_name=?, city=?, address=?, department=?, phone=?
           WHERE id=?''',
        (name, short_name, city, address, department, phone, uni_id),
    )
    db.commit()
    flash(f"{short_name} ma'lumotlari muvaffaqiyatli yangilandi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/universities/delete/<int:uni_id>", methods=["POST"])
@login_required
@superadmin_required
def delete_university(uni_id):
    db = get_db()
    db.execute("DELETE FROM universities WHERE id = ?", (uni_id,))
    db.commit()
    flash("OTM reyestrdan o'chirildi.", "info")
    return redirect(url_for("admin_dashboard"))


# --- XONALAR CRUD (QO'SHISH, TAHRIRLASH, O'CHIRISH) ---
@app.route("/admin/rooms/add", methods=["POST"])
@login_required
@admin_required
def add_room():
    university_id = current_user.university_id if current_user.role == "uni_admin" else request.form.get("university_id", type=int)
    building = request.form.get("building", "").strip()
    room_number = request.form.get("room_number", "").strip()
    floor = request.form.get("floor", type=int) or 1
    capacity = request.form.get("capacity", type=int) or 4
    gender_type = request.form.get("gender_type", "erkak")
    monthly_price = request.form.get("monthly_price", type=int) or 250000
    description = request.form.get("description", "").strip()

    if not university_id or not building or not room_number:
        flash("Xona ma'lumotlarini to'liq kiriting.", "danger")
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    db.execute(
        '''INSERT INTO rooms (university_id, building, room_number, floor, capacity, gender_type, monthly_price, description)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (university_id, building, room_number, floor, capacity, gender_type, monthly_price, description),
    )
    db.commit()
    flash(f"{building}, {room_number}-xona fondga qo'shildi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/rooms/edit/<int:room_id>", methods=["POST"])
@login_required
@admin_required
def edit_room(room_id):
    db = get_db()
    existing = db.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if not existing:
        flash("Xona topilmadi.", "danger")
        return redirect(url_for("admin_dashboard"))

    if current_user.role == "uni_admin" and existing["university_id"] != current_user.university_id:
        flash("Boshqa OTM xonasini tahrirlash taqiqlangan.", "danger")
        return redirect(url_for("admin_dashboard"))

    building = request.form.get("building", "").strip()
    room_number = request.form.get("room_number", "").strip()
    floor = request.form.get("floor", type=int) or 1
    capacity = request.form.get("capacity", type=int) or 4
    gender_type = request.form.get("gender_type", "erkak")
    monthly_price = request.form.get("monthly_price", type=int) or 250000
    description = request.form.get("description", "").strip()

    db.execute(
        '''UPDATE rooms SET building=?, room_number=?, floor=?, capacity=?, gender_type=?, monthly_price=?, description=?
           WHERE id=?''',
        (building, room_number, floor, capacity, gender_type, monthly_price, description, room_id),
    )
    db.commit()
    flash(f"{building}, {room_number}-xona ma'lumotlari yangilandi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/rooms/delete/<int:room_id>", methods=["POST"])
@login_required
@admin_required
def delete_room(room_id):
    db = get_db()
    existing = db.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if existing and (current_user.role == "superadmin" or existing["university_id"] == current_user.university_id):
        db.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
        db.commit()
        flash("Xona o'chirildi.", "info")
    return redirect(url_for("admin_dashboard"))


# --- TALABA MA'LUMOTLARINI TAHRIRLASH ---
@app.route("/admin/students/edit/<int:student_id>", methods=["POST"])
@login_required
@admin_required
def edit_student(student_id):
    db = get_db()
    st = db.execute("SELECT * FROM users WHERE id = ? AND role = 'student'", (student_id,)).fetchone()
    if not st:
        flash("Talaba topilmadi.", "danger")
        return redirect(url_for("admin_dashboard"))

    if current_user.role == "uni_admin" and st["university_id"] != current_user.university_id:
        flash("Boshqa OTM talabasini tahrirlash taqiqlangan.", "danger")
        return redirect(url_for("admin_dashboard"))

    full_name = request.form.get("full_name", st["full_name"]).strip()
    phone = request.form.get("phone", st["phone"] or "").strip()
    faculty = request.form.get("faculty", st["faculty"] or "").strip()
    group_name = request.form.get("group_name", st["group_name"] or "").strip()
    course = request.form.get("course", type=int) or st["course"]

    db.execute(
        "UPDATE users SET full_name=?, phone=?, faculty=?, group_name=?, course=? WHERE id=?",
        (full_name, phone, faculty, group_name, course, student_id),
    )
    db.commit()
    flash("Talaba ma'lumotlari yangilandi.", "success")
    return redirect(url_for("admin_dashboard"))


# --- JOYLASHTIRISH (ARIZALAR VA ORDERLAR) ---
@app.route("/admin/assignments/add", methods=["POST"])
@login_required
@admin_required
def add_assignment():
    student_id = request.form.get("student_id", type=int)
    room_id = request.form.get("room_id", type=int)
    note = request.form.get("note", "").strip()

    rooms = get_rooms_with_occupancy()
    room = next((r for r in rooms if r["id"] == room_id), None)
    if not room or not room["is_available"]:
        flash("Tanlangan xonada bo'sh o'rin mavjud emas.", "danger")
        return redirect(url_for("admin_dashboard"))

    if current_user.role == "uni_admin" and room["university_id"] != current_user.university_id:
        flash("Boshqa OTM xonasiga order berish taqiqlangan.", "danger")
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    db.execute(
        "INSERT INTO assignments (student_id, room_id, check_in_date, status, note) VALUES (?, ?, ?, 'faol', ?)",
        (student_id, room_id, date.today().isoformat(), note or "Ma'muriyat qarori asosida order berildi"),
    )
    db.commit()
    flash("Talaba uchun xona orderi rasmiylashtirildi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/assignments/status/<int:assign_id>/<string:new_status>", methods=["POST"])
@login_required
@admin_required
def update_assignment_status(assign_id, new_status):
    db = get_db()
    assignment = db.execute(
        "SELECT a.*, r.university_id FROM assignments a JOIN rooms r ON a.room_id = r.id WHERE a.id = ?",
        (assign_id,),
    ).fetchone()
    if not assignment:
        flash("Ariza topilmadi.", "danger")
        return redirect(url_for("admin_dashboard"))

    if current_user.role == "uni_admin" and assignment["university_id"] != current_user.university_id:
        flash("Boshqa OTM arizasini boshqarish taqiqlangan.", "danger")
        return redirect(url_for("admin_dashboard"))

    if new_status == "faol" and assignment["status"] != "faol":
        rooms = get_rooms_with_occupancy()
        room = next((r for r in rooms if r["id"] == assignment["room_id"]), None)
        if not room or not room["is_available"]:
            flash("Xonada bo'sh joy qolmaganligi sababli tasdiqlab bo'lmaydi.", "danger")
            return redirect(url_for("admin_dashboard"))

    if new_status in ("faol", "rad_etilgan", "chiqarilgan"):
        db.execute("UPDATE assignments SET status = ? WHERE id = ?", (new_status, assign_id))
        db.commit()
        flash("Order holati yangilandi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/assignments/delete/<int:assign_id>", methods=["POST"])
@login_required
@admin_required
def delete_assignment(assign_id):
    db = get_db()
    db.execute("DELETE FROM assignments WHERE id = ?", (assign_id,))
    db.commit()
    flash("Yozuv o'chirildi.", "info")
    return redirect(url_for("admin_dashboard"))


# --- TO'LOVLAR ---
@app.route("/admin/payments/add", methods=["POST"])
@login_required
@admin_required
def add_payment():
    student_id = request.form.get("student_id", type=int)
    amount = request.form.get("amount", type=int)
    month_label = request.form.get("month_label", "").strip()
    payment_method = request.form.get("payment_method", "Bank kvitansiyasi").strip()

    if not student_id or not amount or not month_label:
        flash("To'lov ma'lumotlarini kiriting.", "danger")
        return redirect(url_for("admin_dashboard"))

    txn_id = f"ADM-{random.randint(10000000, 99999999)}"
    db = get_db()
    db.execute(
        "INSERT INTO payments (student_id, amount, month_label, payment_method, transaction_id, status) VALUES (?, ?, ?, ?, ?, 'tolangan')",
        (student_id, amount, month_label, payment_method, txn_id),
    )
    db.commit()
    flash("To'lov reyestrga kiritildi.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/payments/delete/<int:pay_id>", methods=["POST"])
@login_required
@admin_required
def delete_payment(pay_id):
    db = get_db()
    db.execute("DELETE FROM payments WHERE id = ?", (pay_id,))
    db.commit()
    flash("To'lov yozuvi o'chirildi.", "info")
    return redirect(url_for("admin_dashboard"))


# ==================== REST API ====================

@app.route("/api/vacancies", methods=["GET"])
def api_vacancies():
    uni_id = request.args.get("university_id", type=int)
    gender = request.args.get("gender")
    max_price = request.args.get("max_price", type=int)

    rooms = find_best_available_rooms(university_id=uni_id, gender=gender, max_price=max_price)
    summary = get_dormitory_summary(university_id=uni_id)
    return jsonify({"status": "ok", "summary": summary, "available_rooms": rooms})


@app.route("/health")
def health():
    return jsonify({"status": "healthy", "service": "UniDorm Multi-University SaaS"})


init_db()


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
