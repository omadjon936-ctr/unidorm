# Bo'sh joylarni avtomatik aniqlash moduli.
# 1-bosqichda monolit ichida ishlaydi, 3-bosqichda esa alohida Microservice / Serverless
# servisga ajratish uchun alohida fayl sifatida loyihalangan.

from database import get_db


def get_rooms_with_occupancy(university_id=None, gender=None, search=None, max_price=None):
    db = get_db()
    sql = '''
        SELECT
            r.*,
            u.short_name AS university_short,
            u.name AS university_full,
            u.city AS university_city,
            COALESCE(SUM(CASE WHEN a.status = 'faol' THEN 1 ELSE 0 END), 0) AS occupied_count
        FROM rooms r
        JOIN universities u ON r.university_id = u.id
        LEFT JOIN assignments a ON a.room_id = r.id
        WHERE 1=1
    '''
    params = []

    if university_id:
        sql += " AND r.university_id = ?"
        params.append(university_id)
    if gender in ("erkak", "ayol"):
        sql += " AND r.gender_type = ?"
        params.append(gender)
    if max_price:
        sql += " AND r.monthly_price <= ?"
        params.append(max_price)
    if search:
        sql += " AND (r.room_number LIKE ? OR r.building LIKE ? OR COALESCE(r.description, '') LIKE ?)"
        like_term = f"%{search}%"
        params.extend([like_term, like_term, like_term])

    sql += " GROUP BY r.id ORDER BY r.university_id, r.building, r.room_number"
    rows = db.execute(sql, params).fetchall()

    result = []
    for row in rows:
        occupied = row["occupied_count"]
        free_beds = max(0, row["capacity"] - occupied)
        result.append({
            "id": row["id"],
            "room_id": row["id"],
            "university_id": row["university_id"],
            "university_short": row["university_short"],
            "university_full": row["university_full"],
            "university_city": row["university_city"],
            "building": row["building"],
            "room_number": row["room_number"],
            "floor": row["floor"],
            "capacity": row["capacity"],
            "occupied_count": occupied,
            "free_beds": free_beds,
            "is_available": free_beds > 0,
            "gender_type": row["gender_type"],
            "monthly_price": row["monthly_price"],
            "description": row["description"] or "",
        })
    return result


def find_best_available_rooms(university_id=None, gender=None, max_price=None):
    rooms = get_rooms_with_occupancy(university_id=university_id, gender=gender, max_price=max_price)
    available = [r for r in rooms if r["free_beds"] > 0]
    available.sort(key=lambda r: (-r["free_beds"], r["monthly_price"]))
    return available


def get_dormitory_summary(university_id=None):
    rooms = get_rooms_with_occupancy(university_id=university_id)
    total_rooms = len(rooms)
    total_capacity = sum(r["capacity"] for r in rooms)
    total_occupied = sum(r["occupied_count"] for r in rooms)
    total_free = sum(r["free_beds"] for r in rooms)
    occupancy_rate = round((total_occupied / total_capacity) * 100, 1) if total_capacity > 0 else 0

    return {
        "total_rooms": total_rooms,
        "total_capacity": total_capacity,
        "total_occupied": total_occupied,
        "total_free": total_free,
        "occupancy_rate": occupancy_rate,
    }


def get_universities_with_stats():
    db = get_db()
    unis = db.execute("SELECT * FROM universities ORDER BY name").fetchall()
    result = []
    for u in unis:
        summary = get_dormitory_summary(university_id=u["id"])
        student_cnt = db.execute(
            "SELECT COUNT(*) AS cnt FROM users WHERE role = 'student' AND university_id = ?",
            (u["id"],),
        ).fetchone()["cnt"]
        admin_cnt = db.execute(
            "SELECT COUNT(*) AS cnt FROM users WHERE role = 'uni_admin' AND university_id = ?",
            (u["id"],),
        ).fetchone()["cnt"]
        result.append({
            "id": u["id"],
            "name": u["name"],
            "short_name": u["short_name"],
            "city": u["city"],
            "address": u["address"],
            "department": u["department"],
            "phone": u["phone"],
            "student_count": student_cnt,
            "admin_count": admin_cnt,
            **summary,
        })
    return result
