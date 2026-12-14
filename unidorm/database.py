import os
import sqlite3
from flask import g
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash


def get_db_path():
    return os.getenv("DATABASE_PATH", "unidorm.db")


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(get_db_path())
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


class UserObj(UserMixin):
    def __init__(self, row):
        self.id = row["id"]
        self.student_code = row["student_code"]
        self.full_name = row["full_name"]
        self.email = row["email"]
        self.phone = row["phone"]
        self.password_hash = row["password_hash"]
        self.role = row["role"]  # 'superadmin', 'uni_admin', 'student'
        self.faculty = row["faculty"]
        self.group_name = row["group_name"]
        self.course = row["course"]
        self.gender = row["gender"]
        self.university_id = row["university_id"]
        self.university_name = row["university_name"] if "university_name" in row.keys() else None
        self.university_short = row["university_short"] if "university_short" in row.keys() else None
        self.university_city = row["university_city"] if "university_city" in row.keys() else None

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_any_admin(self):
        return self.role in ("superadmin", "uni_admin")


def get_user_by_id(user_id):
    db = get_db()
    row = db.execute(
        '''
        SELECT u.*, uni.name AS university_name, uni.short_name AS university_short, uni.city AS university_city
        FROM users u
        LEFT JOIN universities uni ON u.university_id = uni.id
        WHERE u.id = ?
        ''',
        (user_id,),
    ).fetchone()
    return UserObj(row) if row else None


def get_user_by_login(login_str, university_id=None, role=None):
    db = get_db()
    sql = '''
        SELECT u.*, uni.name AS university_name, uni.short_name AS university_short, uni.city AS university_city
        FROM users u
        LEFT JOIN universities uni ON u.university_id = uni.id
        WHERE (LOWER(u.email) = LOWER(?) OR u.student_code = ?)
    '''
    params = [login_str, login_str]
    if role:
        sql += " AND u.role = ?"
        params.append(role)
    if university_id and role in ("student", "uni_admin"):
        sql += " AND u.university_id = ?"
        params.append(university_id)
    row = db.execute(sql, params).fetchone()
    return UserObj(row) if row else None


def init_db():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    conn.executescript(
        '''
        CREATE TABLE IF NOT EXISTS universities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            short_name TEXT NOT NULL,
            city TEXT NOT NULL,
            address TEXT NOT NULL,
            department TEXT NOT NULL DEFAULT 'Talabalar turar joylari direksiyasi',
            phone TEXT NOT NULL DEFAULT '+998 71 200-00-00',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_code TEXT UNIQUE,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            phone TEXT,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student',
            faculty TEXT,
            group_name TEXT,
            course INTEGER DEFAULT 1,
            gender TEXT NOT NULL DEFAULT 'erkak',
            university_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (university_id) REFERENCES universities(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            university_id INTEGER NOT NULL,
            building TEXT NOT NULL DEFAULT '1-TTJ',
            room_number TEXT NOT NULL,
            floor INTEGER NOT NULL DEFAULT 1,
            capacity INTEGER NOT NULL DEFAULT 4,
            gender_type TEXT NOT NULL DEFAULT 'erkak',
            monthly_price INTEGER NOT NULL DEFAULT 250000,
            description TEXT,
            FOREIGN KEY (university_id) REFERENCES universities(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            room_id INTEGER NOT NULL,
            check_in_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'kutilmoqda',
            note TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            month_label TEXT NOT NULL,
            payment_method TEXT NOT NULL DEFAULT 'Payme',
            transaction_id TEXT NOT NULL DEFAULT 'TXN-20260001',
            status TEXT NOT NULL DEFAULT 'tolangan',
            paid_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
        );
        '''
    )

    existing = conn.execute("SELECT COUNT(*) AS cnt FROM universities").fetchone()["cnt"]
    if existing == 0:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO universities (name, short_name, city, address, department, phone) VALUES (?, ?, ?, ?, ?, ?)",
            ("Samarqand davlat universiteti", "SamDU", "Samarqand", "Universitet xiyoboni, 15-uy", "TTJ va talabalarni ijtimoiy qo'llab-quvvatlash bo'limi", "+998 66 239-11-40"),
        )
        samdu_id = cur.lastrowid

        cur.execute(
            "INSERT INTO universities (name, short_name, city, address, department, phone) VALUES (?, ?, ?, ?, ?, ?)",
            ("Toshkent axborot texnologiyalari universiteti", "TATU", "Toshkent", "Amir Temur shoh ko'chasi, 108-uy", "Talabalar turar joylari direksiyasi", "+998 71 238-64-15"),
        )
        tatu_id = cur.lastrowid

        cur.execute(
            "INSERT INTO universities (name, short_name, city, address, department, phone) VALUES (?, ?, ?, ?, ?, ?)",
            ("O'zbekiston Milliy universiteti", "O'zMU", "Toshkent", "Talabalar shaharchasi, 4-uy", "Yoshlar bilan ishlash va TTJ boshqarmasi", "+998 71 246-02-24"),
        )
        uzmu_id = cur.lastrowid

        cur.execute(
            "INSERT INTO universities (name, short_name, city, address, department, phone) VALUES (?, ?, ?, ?, ?, ?)",
            ("Toshkent davlat texnika universiteti", "TDTU", "Toshkent", "Universitet ko'chasi, 2-uy", "Talabalar shaharchasi ma'muriyati", "+998 71 246-46-00"),
        )
        tdtu_id = cur.lastrowid

        # 1. Super Admin (Platforma egasi / Vazirlik darajasi)
        cur.execute(
            '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, gender, university_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            ("SUP-0001", "Respublika Platforma Administratori", "superadmin@unidorm.uz", "+998 71 200-00-01", generate_password_hash("super123"), "superadmin", "erkak", None),
        )

        # 2. Har bir universitetning o'z alohida OTM Adminlari
        cur.execute(
            '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, gender, university_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            ("ADM-SAMDU", "Rahimov Akmal (SamDU TTJ mudiri)", "admin@samdu.uz", "+998 90 220-11-01", generate_password_hash("samdu123"), "uni_admin", "erkak", samdu_id),
        )
        cur.execute(
            '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, gender, university_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            ("ADM-TATU", "Tursunov Bobur (TATU TTJ direktori)", "admin@tatu.uz", "+998 90 330-22-02", generate_password_hash("tatu123"), "uni_admin", "erkak", tatu_id),
        )
        cur.execute(
            '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, gender, university_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            ("ADM-UZMU", "Qodirova Nilufar (O'zMU TTJ boshlig'i)", "admin@uzmu.uz", "+998 90 440-33-03", generate_password_hash("uzmu123"), "uni_admin", "ayol", uzmu_id),
        )

        # 3. Talabalar
        cur.execute(
            '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, faculty, group_name, course, gender, university_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            ("391241100452", "Aliyev Sardorbek Baxtiyor o'g'li", "sardor@student.uz", "+998 91 555-11-22", generate_password_hash("student123"), "student", "Intellektual tizimlar va kompyuter texnologiyalari", "DI-302", 3, "erkak", samdu_id),
        )
        student1_id = cur.lastrowid

        cur.execute(
            '''INSERT INTO users (student_code, full_name, email, phone, password_hash, role, faculty, group_name, course, gender, university_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            ("312241100819", "Karimova Madina Rustam qizi", "madina@student.uz", "+998 93 777-33-44", generate_password_hash("student123"), "student", "Dasturiy injiniring", "214-23", 2, "ayol", tatu_id),
        )
        student2_id = cur.lastrowid

        rooms_data = [
            (samdu_id, "1-TTJ", "101", 1, 4, "erkak", 220000, "O'quv stoli, kiyim javoni, markaziy isitish, Wi-Fi"),
            (samdu_id, "1-TTJ", "102", 1, 3, "erkak", 260000, "Kengaytirilgan xona, muzlatkich, Wi-Fi"),
            (samdu_id, "2-TTJ", "205", 2, 4, "ayol", 220000, "Qizlar korpusi, kir yuvish va oshxona qavatda"),
            (samdu_id, "3-TTJ", "312", 3, 4, "erkak", 200000, "Standart talabalar turar joyi xonasi"),
            (tatu_id, "1-TTJ", "304", 3, 4, "erkak", 250000, "Optik internet, yangi mebel to'plami"),
            (tatu_id, "2-TTJ", "210", 2, 3, "ayol", 280000, "Yaxshilangan sharoit, o'quv zali yonida"),
            (uzmu_id, "5-TTJ", "408", 4, 4, "erkak", 210000, "Talabalar shaharchasi asosiy korpusi"),
            (uzmu_id, "6-TTJ", "115", 1, 4, "ayol", 210000, "1-qavat, tibbiyot punkti va kutubxonaga yaqin"),
            (tdtu_id, "4-TTJ", "208", 2, 4, "erkak", 230000, "Muhandislik fakulteti talabalari korpusi"),
        ]
        room_ids = []
        for r in rooms_data:
            cur.execute(
                '''INSERT INTO rooms (university_id, building, room_number, floor, capacity, gender_type, monthly_price, description)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                r,
            )
            room_ids.append(cur.lastrowid)

        cur.execute(
            "INSERT INTO assignments (student_id, room_id, check_in_date, status, note) VALUES (?, ?, ?, ?, ?)",
            (student1_id, room_ids[0], "2026-09-05", "faol", "2026-2027 o'quv yili uchun 142-sonli order asosida"),
        )
        cur.execute(
            "INSERT INTO assignments (student_id, room_id, check_in_date, status, note) VALUES (?, ?, ?, ?, ?)",
            (student2_id, room_ids[5], "2026-09-10", "faol", "Shartnoma va order tasdiqlangan"),
        )

        cur.execute(
            "INSERT INTO payments (student_id, amount, month_label, payment_method, transaction_id, status) VALUES (?, ?, ?, ?, ?, ?)",
            (student1_id, 220000, "Sentyabr 2026", "Payme", "PM-90481273", "tolangan"),
        )
        cur.execute(
            "INSERT INTO payments (student_id, amount, month_label, payment_method, transaction_id, status) VALUES (?, ?, ?, ?, ?, ?)",
            (student1_id, 220000, "Oktyabr 2026", "Click", "CL-77319402", "tolangan"),
        )
        cur.execute(
            "INSERT INTO payments (student_id, amount, month_label, payment_method, transaction_id, status) VALUES (?, ?, ?, ?, ?, ?)",
            (student2_id, 280000, "Sentyabr 2026", "Uzum Bank", "UZ-55102938", "tolangan"),
        )

    conn.commit()
    conn.close()
