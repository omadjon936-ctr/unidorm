import json
import os
import time
import tracemalloc
from datetime import datetime, timezone
from flask import Flask, jsonify, request, render_template_string

app = Flask(__name__)

SERVICE_NAME = "UniDorm Vacancy Detection Microservice"
SERVICE_VERSION = "1.0.0"

# Namuna ma'lumotlar (standalone tekshiruv va demo rejimi uchun)
DEMO_ROOMS = [
    {"id": 1, "university_short": "SamDU", "building": "1-TTJ", "room_number": "101", "floor": 1, "capacity": 4, "occupied": 1, "gender": "erkak", "monthly_price": 220000, "amenities": "O'quv stoli, kiyim javoni, markaziy isitish, Wi-Fi"},
    {"id": 2, "university_short": "SamDU", "building": "1-TTJ", "room_number": "102", "floor": 1, "capacity": 3, "occupied": 0, "gender": "erkak", "monthly_price": 260000, "amenities": "Kengaytirilgan xona, muzlatkich, Wi-Fi"},
    {"id": 3, "university_short": "SamDU", "building": "2-TTJ", "room_number": "205", "floor": 2, "capacity": 4, "occupied": 0, "gender": "ayol", "monthly_price": 220000, "amenities": "Qizlar korpusi, kir yuvish va oshxona qavatda"},
    {"id": 4, "university_short": "SamDU", "building": "3-TTJ", "room_number": "312", "floor": 3, "capacity": 4, "occupied": 1, "gender": "erkak", "monthly_price": 200000, "amenities": "Standart talabalar turar joyi xonasi"},
    {"id": 5, "university_short": "O'zMU", "building": "1-TTJ", "room_number": "104", "floor": 1, "capacity": 4, "occupied": 0, "gender": "erkak", "monthly_price": 210000, "amenities": "Wi-Fi, o'quv stoli, shkaf"},
    {"id": 6, "university_short": "O'zMU", "building": "2-TTJ", "room_number": "208", "floor": 2, "capacity": 4, "occupied": 0, "gender": "ayol", "monthly_price": 215000, "amenities": "Qizlar korpusi, Wi-Fi, oshxona"},
    {"id": 7, "university_short": "TATU", "building": "1-TTJ", "room_number": "301", "floor": 3, "capacity": 4, "occupied": 1, "gender": "erkak", "monthly_price": 230000, "amenities": "Yuqori tezlikli Wi-Fi, ish stoli"},
    {"id": 8, "university_short": "TATU", "building": "1-TTJ", "room_number": "305", "floor": 3, "capacity": 3, "occupied": 0, "gender": "ayol", "monthly_price": 240000, "amenities": "Wi-Fi, alohida javon"},
    {"id": 9, "university_short": "TDTU", "building": "1-TTJ", "room_number": "201", "floor": 2, "capacity": 4, "occupied": 0, "gender": "erkak", "monthly_price": 200000, "amenities": "Standart jihozlangan xona"},
]


def analyze_vacancies(rooms, gender=None, university_short=None, max_price=None):
    """Bo'sh joylarni avtomatik aniqlash va optimal xonani saralash algoritmi."""
    t_start = time.perf_counter()
    tracemalloc.start()

    enriched = []
    total_capacity = 0
    total_occupied = 0

    for r in rooms:
        cap = int(r.get("capacity", 0))
        occ = int(r.get("occupied", r.get("occupied_count", 0)))
        free = max(cap - occ, 0)
        occ_rate = round((occ / cap) * 100, 1) if cap > 0 else 0.0

        total_capacity += cap
        total_occupied += occ

        item = dict(r)
        item["capacity"] = cap
        item["occupied"] = occ
        item["free_beds"] = free
        item["is_available"] = free > 0
        item["occupancy_rate"] = occ_rate
        enriched.append(item)

    filtered = [r for r in enriched if r["free_beds"] > 0]
    if gender:
        g = gender.strip().lower()
        filtered = [r for r in filtered if str(r.get("gender", "")).strip().lower() == g]
    if university_short:
        u = university_short.strip().lower()
        filtered = [r for r in filtered if str(r.get("university_short", "")).strip().lower() == u]
    if max_price is not None:
        filtered = [r for r in filtered if int(r.get("monthly_price", 0)) <= int(max_price)]

    filtered.sort(key=lambda x: (-x["free_beds"], int(x.get("monthly_price", 0)), int(x.get("floor", 1))))

    recommended = filtered[0] if filtered else None
    total_free = max(total_capacity - total_occupied, 0)
    overall_rate = round((total_occupied / total_capacity) * 100, 1) if total_capacity > 0 else 0.0

    _, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    elapsed_ms = round((time.perf_counter() - t_start) * 1000, 3)

    return {
        "status": "ok",
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metrics": {
            "processing_time_ms": elapsed_ms,
            "peak_memory_kb": round(peak_mem / 1024, 2),
        },
        "summary": {
            "total_rooms": len(enriched),
            "available_rooms_count": len(filtered),
            "total_capacity": total_capacity,
            "total_occupied": total_occupied,
            "total_free_beds": total_free,
            "occupancy_rate": overall_rate,
        },
        "recommended_room": recommended,
        "available_rooms": filtered,
    }


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="uz">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>UniDorm — Bo'sh joylarni aniqlash mikroservisi</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', Arial, sans-serif; }
  body { background: #f1f5f9; color: #1e293b; padding: 28px 18px; }
  .wrap { max-width: 1020px; margin: 0 auto; }
  .header { background: #14325c; color: #fff; padding: 24px 28px; border-radius: 12px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 14px; }
  .header h1 { font-size: 21px; font-weight: 700; }
  .header p { font-size: 13.5px; color: #cbd5e1; margin-top: 4px; }
  .badge { background: #16a34a; color: #fff; font-size: 12.5px; font-weight: 600; padding: 6px 14px; border-radius: 20px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-top: 18px; }
  .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px; }
  .card .lbl { font-size: 12.5px; color: #64748b; }
  .card .val { font-size: 24px; font-weight: 700; color: #14325c; margin-top: 6px; }
  .panel { background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 20px; margin-top: 18px; }
  .panel h2 { font-size: 16px; color: #14325c; margin-bottom: 14px; }
  .filters { display: flex; gap: 12px; flex-wrap: wrap; align-items: end; margin-bottom: 16px; }
  .field label { display: block; font-size: 12px; color: #475569; margin-bottom: 4px; }
  .field select { padding: 8px 12px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 13.5px; background: #fff; }
  .btn { background: #14325c; color: #fff; border: none; padding: 9px 18px; border-radius: 6px; cursor: pointer; font-size: 13.5px; font-weight: 600; }
  .btn:hover { background: #1d4ed8; }
  .rec { background: #eff6ff; border-left: 4px solid #2563eb; padding: 14px 16px; border-radius: 6px; margin-bottom: 16px; font-size: 14px; }
  table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
  th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid #e2e8f0; }
  th { background: #f8fafc; color: #14325c; font-weight: 600; }
  .pill { display: inline-block; padding: 3px 9px; border-radius: 12px; font-size: 12px; font-weight: 600; background: #dcfce7; color: #166534; }
  .endpoints code { background: #f1f5f9; padding: 3px 7px; border-radius: 4px; color: #0f172a; font-size: 12.5px; }
  .endpoints li { margin: 8px 0; font-size: 13.5px; list-style: none; }
  pre { background: #0f172a; color: #e2e8f0; padding: 14px; border-radius: 8px; overflow-x: auto; font-size: 12px; margin-top: 12px; max-height: 280px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div>
      <h1>UNIDORM — VACANCY DETECTION MICROSERVICE</h1>
      <p>Bo'sh joylarni avtomatik aniqlash va optimal xona tavsiya etish mustaqil REST API xizmati (v1.0)</p>
    </div>
    <span class="badge">ONLINE • MICROSERVICE</span>
  </div>

  <div class="grid">
    <div class="card"><div class="lbl">Jami bo'sh o'rinlar</div><div class="val" id="m-free">{{ data.summary.total_free_beds }} / {{ data.summary.total_capacity }}</div></div>
    <div class="card"><div class="lbl">Mos bo'sh xonalar</div><div class="val" id="m-rooms">{{ data.summary.available_rooms_count }} ta</div></div>
    <div class="card"><div class="lbl">Bandlik darajasi</div><div class="val" id="m-rate">{{ data.summary.occupancy_rate }}%</div></div>
    <div class="card"><div class="lbl">API ishlov vaqti</div><div class="val" id="m-time">{{ data.metrics.processing_time_ms }} ms</div></div>
  </div>

  <div class="panel">
    <h2>Avtomatik bo'sh joy aniqlash (Jonli REST API sinovi)</h2>
    <div class="filters">
      <div class="field">
        <label>Oliy ta'lim muassasasi</label>
        <select id="f-uni">
          <option value="">Barcha OTMlar</option>
          <option value="SamDU">SamDU</option>
          <option value="O'zMU">O'zMU</option>
          <option value="TATU">TATU</option>
          <option value="TDTU">TDTU</option>
        </select>
      </div>
      <div class="field">
        <label>Talaba jinsi</label>
        <select id="f-gender">
          <option value="">Barchasi</option>
          <option value="erkak">O'g'il bolalar (erkak)</option>
          <option value="ayol">Qiz bolalar (ayol)</option>
        </select>
      </div>
      <button class="btn" onclick="runQuery()">REST API orqali aniqlash</button>
    </div>

    <div class="rec" id="rec-box">
      {% if data.recommended_room %}
      <strong>Eng maqbul tavsiya etilgan xona:</strong>
      {{ data.recommended_room.university_short }} — {{ data.recommended_room.building }}, {{ data.recommended_room.room_number }}-xona
      ({{ data.recommended_room.free_beds }}/{{ data.recommended_room.capacity }} bo'sh, {{ "{:,}".format(data.recommended_room.monthly_price) }} so'm/oy)
      {% else %}
      Mos bo'sh xona topilmadi.
      {% endif %}
    </div>

    <table>
      <thead>
        <tr><th>OTM</th><th>Bino / Xona</th><th>Qavat</th><th>Bo'sh o'rin</th><th>Turi</th><th>Oylik narx</th></tr>
      </thead>
      <tbody id="rooms-body">
        {% for r in data.available_rooms %}
        <tr>
          <td><strong>{{ r.university_short }}</strong></td>
          <td>{{ r.building }}, {{ r.room_number }}-xona</td>
          <td>{{ r.floor }}-qavat</td>
          <td><span class="pill">{{ r.free_beds }} / {{ r.capacity }}</span></td>
          <td>{{ "O'g'il bolalar" if r.gender == "erkak" else "Qiz bolalar" }}</td>
          <td>{{ "{:,}".format(r.monthly_price) }} so'm</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </div>

  <div class="panel endpoints">
    <h2>Mikroservis REST API nuqtalari</h2>
    <ul>
      <li><code>GET /health</code> — Mikroservis holatini tekshirish</li>
      <li><code>GET /api/v1/vacancies</code> — Barcha bo'sh xonalar va optimal tavsiyani JSON ko'rinishida olish (<code>?university=SamDU&amp;gender=erkak</code>)</li>
      <li><code>POST /api/v1/vacancies/analyze</code> — Asosiy UniDorm monolit ilovasidan kelgan xonalar ro'yxatini tahlil qilish</li>
    </ul>
    <pre id="json-out">{{ json_preview }}</pre>
  </div>
</div>

<script>
async function runQuery() {
  const uni = document.getElementById('f-uni').value;
  const gender = document.getElementById('f-gender').value;
  const params = new URLSearchParams();
  if (uni) params.append('university', uni);
  if (gender) params.append('gender', gender);
  const t0 = performance.now();
  const res = await fetch('/api/v1/vacancies?' + params.toString());
  const data = await res.json();
  const dt = (performance.now() - t0).toFixed(1);

  document.getElementById('m-rooms').innerText = data.summary.available_rooms_count + ' ta';
  document.getElementById('m-time').innerText = dt + ' ms';
  document.getElementById('json-out').innerText = JSON.stringify(data, null, 2);

  const rec = data.recommended_room;
  document.getElementById('rec-box').innerHTML = rec
    ? `<strong>Eng maqbul tavsiya etilgan xona:</strong> ${rec.university_short} — ${rec.building}, ${rec.room_number}-xona (${rec.free_beds}/${rec.capacity} bo'sh, ${rec.monthly_price.toLocaleString()} so'm/oy)`
    : 'Mos bo'sh xona topilmadi.';

  const tbody = document.getElementById('rooms-body');
  tbody.innerHTML = data.available_rooms.map(r => `
    <tr>
      <td><strong>${r.university_short}</strong></td>
      <td>${r.building}, ${r.room_number}-xona</td>
      <td>${r.floor}-qavat</td>
      <td><span class="pill">${r.free_beds} / ${r.capacity}</span></td>
      <td>${r.gender === 'erkak' ? "O'g'il bolalar" : 'Qiz bolalar'}</td>
      <td>${r.monthly_price.toLocaleString()} so'm</td>
    </tr>`).join('');
}
</script>
</body>
</html>
"""


@app.route("/")
def index():
    result = analyze_vacancies(DEMO_ROOMS)
    preview = json.dumps(result, ensure_ascii=False, indent=2)
    return render_template_string(DASHBOARD_HTML, data=result, json_preview=preview)


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "architecture": "microservice",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.route("/api/v1/vacancies", methods=["GET"])
def get_vacancies():
    uni = request.args.get("university")
    gender = request.args.get("gender")
    max_price = request.args.get("max_price", type=int)
    result = analyze_vacancies(DEMO_ROOMS, gender=gender, university_short=uni, max_price=max_price)
    return jsonify(result)


@app.route("/api/v1/vacancies/analyze", methods=["POST"])
def post_analyze_vacancies():
    payload = request.get_json(silent=True) or {}
    rooms = payload.get("rooms")
    if rooms is None:
        rooms = DEMO_ROOMS
    if not isinstance(rooms, list):
        return jsonify({"status": "error", "message": "'rooms' maydoni ro'yxat (list) bo'lishi kerak."}), 400

    gender = payload.get("gender")
    uni = payload.get("university_short")
    max_price = payload.get("max_price")

    result = analyze_vacancies(rooms, gender=gender, university_short=uni, max_price=max_price)
    return jsonify(result)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port, debug=False)
