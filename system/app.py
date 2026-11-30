import os
import re
import sqlite3
from datetime import date as Date, datetime
from functools import wraps

from flask import Flask, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE, "restaurant.db"))


def load_secret_key():
    """優先用環境變數;沒有的話產生一組隨機金鑰,存在 .secret_key(不要上傳到 git)。"""
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    path = os.path.join(BASE, ".secret_key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(os.urandom(32).hex())
    with open(path) as f:
        return f.read().strip()


app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = load_secret_key()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("HTTPS") == "1",  # 上線用 https 時設 HTTPS=1
)

SLOTS = [f"{h:02d}:{m:02d}" for h in range(11, 21) for m in (0, 30)]
RES_STATUS = ("待確認", "已確認", "已取消", "已完成")
Q_STATUS = ("候位中", "已通知", "已入座", "已取消")
PHONE_RE = re.compile(r"^[0-9+\-() ]{8,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------- 資料存取層 ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, isolation_level=None, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def rows(cur):
    return [dict(r) for r in cur.fetchall()]


def init_db():
    db = sqlite3.connect(DB_PATH)
    with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    demo = os.environ.get("SEED_DEMO") == "1"  # 只有本機開發才設 SEED_DEMO=1
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        admin_email = os.environ.get("ADMIN_EMAIL")
        admin_pw = os.environ.get("ADMIN_PASSWORD")
        if admin_email and admin_pw and len(admin_pw) >= 8:
            db.execute("INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
                       ("管理員", admin_email.strip().lower(), generate_password_hash(admin_pw), "", "admin"))
        if demo:
            db.execute("INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
                       ("管理員", "admin@example.com", generate_password_hash("admin123"), "0912345678", "admin"))
            db.execute("INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
                       ("王小明", "user@example.com", generate_password_hash("user123"), "0922333444", "customer"))
    if demo and db.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0] == 0:
        data = [
            ("鼎香小館", "道地台式家常菜,招牌三杯雞與滷肉飯。", "台北市大安區忠孝東路四段 100 號", "02-2711-0001", "11:00-21:00", "中式", "", 20),
            ("森林義大利麵", "手工義大利麵與窯烤披薩,適合朋友聚餐。", "台北市信義區松仁路 28 號", "02-2723-0002", "11:30-21:30", "義式", "", 16),
            ("和風燒肉屋", "嚴選和牛,包廂適合家庭聚會。", "台北市中山區南京東路二段 50 號", "02-2511-0003", "17:00-22:00", "日式", "", 24),
            ("晨光早午餐", "手作蛋糕與咖啡,假日人潮多。", "台北市松山區民生東路五段 10 號", "02-2766-0004", "08:00-16:00", "早午餐", "", 12),
        ]
        db.executemany("INSERT INTO restaurants(name,description,address,phone,open_hours,category,image_url,capacity) VALUES(?,?,?,?,?,?,?,?)", data)
    db.commit()
    db.close()


# ---------- 共用 ----------
def err(msg, code=400, **extra):
    return jsonify({"error": msg, **extra}), code


def login_required(admin=False):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if "uid" not in session:
                return err("請先登入", 401)
            if admin and session.get("role") != "admin":
                return err("需要管理員權限", 403)
            return fn(*a, **kw)
        return wrapper
    return deco


@app.errorhandler(500)
def server_error(_):
    return err("伺服器發生錯誤,請稍後再試", 500)


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"):
        return err("找不到資源", 404)
    return "Not Found", 404


def body():
    return request.get_json(silent=True) or {}


def valid_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def used_seats(db, rid, date, time):
    r = db.execute("SELECT COALESCE(SUM(party_size),0) FROM reservations WHERE restaurant_id=? AND date=? AND time=? AND status!='已取消'",
                   (rid, date, time)).fetchone()
    return r[0]


def slot_past(date, time):
    d = valid_date(date)
    if d < Date.today():
        return True
    return d == Date.today() and time <= datetime.now().strftime("%H:%M")


# ---------- 帳號 ----------
@app.post("/api/register")
def register():
    d = body()
    name = (d.get("name") or "").strip()
    email = (d.get("email") or "").strip().lower()
    phone = (d.get("phone") or "").strip()
    pw = d.get("password") or ""
    if not name or len(name) > 50:
        return err("請輸入姓名")
    if not EMAIL_RE.match(email):
        return err("電子郵件格式不正確")
    if phone and not PHONE_RE.match(phone):
        return err("電話格式不正確")
    if len(pw) < 6:
        return err("密碼至少需 6 個字元")
    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        return err("此電子郵件已被註冊", 409)
    cur = db.execute("INSERT INTO users(name,email,password_hash,phone) VALUES(?,?,?,?)",
                     (name, email, generate_password_hash(pw), phone))
    session.clear()
    session.update(uid=cur.lastrowid, role="customer")
    return jsonify({"id": cur.lastrowid, "name": name, "role": "customer"}), 201


@app.post("/api/login")
def login():
    d = body()
    u = get_db().execute("SELECT * FROM users WHERE email=?", ((d.get("email") or "").strip().lower(),)).fetchone()
    if not u or not check_password_hash(u["password_hash"], d.get("password") or ""):
        return err("電子郵件或密碼錯誤", 401)
    session.clear()
    session.update(uid=u["id"], role=u["role"])
    return jsonify({"id": u["id"], "name": u["name"], "role": u["role"]})


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/me")
def me():
    if "uid" not in session:
        return jsonify(None)
    u = get_db().execute("SELECT id,name,email,phone,role FROM users WHERE id=?", (session["uid"],)).fetchone()
    return jsonify(dict(u) if u else None)


# ---------- 餐廳 ----------
@app.get("/api/restaurants")
def list_restaurants():
    q = (request.args.get("q") or "").strip()
    cat = (request.args.get("category") or "").strip()
    sql, args = "SELECT * FROM restaurants WHERE 1=1", []
    if q:
        sql += " AND name LIKE ?"
        args.append(f"%{q}%")
    if cat:
        sql += " AND category=?"
        args.append(cat)
    return jsonify(rows(get_db().execute(sql + " ORDER BY id", args)))


@app.get("/api/categories")
def categories():
    return jsonify([r[0] for r in get_db().execute("SELECT DISTINCT category FROM restaurants ORDER BY category")])


@app.get("/api/restaurants/<int:rid>")
def get_restaurant(rid):
    r = get_db().execute("SELECT * FROM restaurants WHERE id=?", (rid,)).fetchone()
    return jsonify(dict(r)) if r else err("找不到餐廳", 404)


def restaurant_input(d):
    f = {k: (str(d.get(k) or "")).strip() for k in ("name", "description", "address", "phone", "open_hours", "category", "image_url")}
    if not f["name"] or not f["address"] or not f["category"]:
        return None, "名稱、地址、類型為必填"
    if len(f["phone"]) > 20 or len(f["open_hours"]) > 100 or len(f["description"]) > 1000:
        return None, "欄位長度超過限制"
    if f["image_url"] and not re.match(r"^https?://", f["image_url"]):
        return None, "照片網址需以 http:// 或 https:// 開頭"
    try:
        cap = int(d.get("capacity"))
    except (TypeError, ValueError):
        return None, "每時段可接待人數需為 1~1000 的整數"
    if not 1 <= cap <= 1000:
        return None, "每時段可接待人數需為 1~1000 的整數"
    f["capacity"] = cap
    return f, None


@app.post("/api/restaurants")
@login_required(admin=True)
def create_restaurant():
    f, e = restaurant_input(body())
    if e:
        return err(e)
    cur = get_db().execute("INSERT INTO restaurants(name,description,address,phone,open_hours,category,image_url,capacity) VALUES(:name,:description,:address,:phone,:open_hours,:category,:image_url,:capacity)", f)
    return jsonify({"id": cur.lastrowid}), 201


@app.put("/api/restaurants/<int:rid>")
@login_required(admin=True)
def update_restaurant(rid):
    f, e = restaurant_input(body())
    if e:
        return err(e)
    f["id"] = rid
    cur = get_db().execute("UPDATE restaurants SET name=:name,description=:description,address=:address,phone=:phone,open_hours=:open_hours,category=:category,image_url=:image_url,capacity=:capacity WHERE id=:id", f)
    return jsonify({"ok": True}) if cur.rowcount else err("找不到餐廳", 404)


@app.delete("/api/restaurants/<int:rid>")
@login_required(admin=True)
def delete_restaurant(rid):
    db = get_db()
    n = db.execute("SELECT (SELECT COUNT(*) FROM reservations WHERE restaurant_id=?)+(SELECT COUNT(*) FROM queue WHERE restaurant_id=?)", (rid, rid)).fetchone()[0]
    if n:
        return err("此餐廳已有訂位或候位紀錄,無法刪除", 409)
    cur = db.execute("DELETE FROM restaurants WHERE id=?", (rid,))
    return jsonify({"ok": True}) if cur.rowcount else err("找不到餐廳", 404)


@app.get("/api/restaurants/<int:rid>/availability")
def availability(rid):
    db = get_db()
    r = db.execute("SELECT capacity FROM restaurants WHERE id=?", (rid,)).fetchone()
    if not r:
        return err("找不到餐廳", 404)
    ds = request.args.get("date")
    if not valid_date(ds):
        return err("日期格式不正確")
    used = {x["time"]: x["n"] for x in db.execute("SELECT time, SUM(party_size) n FROM reservations WHERE restaurant_id=? AND date=? AND status!='已取消' GROUP BY time", (rid, ds))}
    return jsonify([{"time": t, "remaining": max(r["capacity"] - used.get(t, 0), 0), "past": slot_past(ds, t)} for t in SLOTS])


# ---------- 訂位 ----------
@app.post("/api/reservations")
@login_required()
def create_reservation():
    d = body()
    db = get_db()
    ds, time = d.get("date"), d.get("time")
    dt = valid_date(ds)
    if not dt or dt < Date.today():
        return err("不能預約過去的日期")
    try:
        size = int(d.get("party_size"))
    except (TypeError, ValueError):
        size = 0
    if not 1 <= size <= 20:
        return err("用餐人數需為 1~20 人")
    if time not in SLOTS:
        return err("請選擇有效的用餐時間")
    if slot_past(ds, time):
        return err("此時段已過")
    name = (d.get("contact_name") or "").strip()
    phone = (d.get("contact_phone") or "").strip()
    if not name or len(name) > 50:
        return err("請輸入訂位者姓名")
    if not PHONE_RE.match(phone):
        return err("請輸入正確的聯絡電話")
    try:
        rid = int(d.get("restaurant_id"))
    except (TypeError, ValueError):
        return err("找不到餐廳", 404)
    db.execute("BEGIN IMMEDIATE")
    try:
        r = db.execute("SELECT capacity FROM restaurants WHERE id=?", (rid,)).fetchone()
        if not r:
            db.execute("ROLLBACK")
            return err("找不到餐廳", 404)
        remaining = r["capacity"] - used_seats(db, rid, ds, time)
        if size > remaining:
            db.execute("ROLLBACK")
            return err("這個時段名額不足", 409, full=True, remaining=max(remaining, 0))
        cur = db.execute("INSERT INTO reservations(user_id,restaurant_id,date,time,party_size,contact_name,contact_phone) VALUES(?,?,?,?,?,?,?)",
                         (session["uid"], rid, ds, time, size, name, phone))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    return jsonify({"id": cur.lastrowid}), 201


@app.get("/api/reservations/mine")
@login_required()
def my_reservations():
    return jsonify(rows(get_db().execute("SELECT r.*, s.name restaurant_name FROM reservations r JOIN restaurants s ON s.id=r.restaurant_id WHERE r.user_id=? ORDER BY r.date DESC, r.time DESC", (session["uid"],))))


@app.post("/api/reservations/<int:i>/cancel")
@login_required()
def cancel_reservation(i):
    db = get_db()
    r = db.execute("SELECT status FROM reservations WHERE id=? AND user_id=?", (i, session["uid"])).fetchone()
    if not r:
        return err("找不到訂位", 404)
    if r["status"] not in ("待確認", "已確認"):
        return err("此訂位無法取消", 409)
    db.execute("UPDATE reservations SET status='已取消' WHERE id=?", (i,))
    return jsonify({"ok": True})


# ---------- 候位 ----------
@app.post("/api/queue")
@login_required()
def join_queue():
    d = body()
    db = get_db()
    try:
        rid, size = int(d.get("restaurant_id")), int(d.get("party_size"))
    except (TypeError, ValueError):
        return err("資料不正確")
    if not 1 <= size <= 20:
        return err("用餐人數需為 1~20 人")
    db.execute("BEGIN IMMEDIATE")
    try:
        if not db.execute("SELECT 1 FROM restaurants WHERE id=?", (rid,)).fetchone():
            db.execute("ROLLBACK")
            return err("找不到餐廳", 404)
        if db.execute("SELECT 1 FROM queue WHERE user_id=? AND restaurant_id=? AND status IN ('候位中','已通知')", (session["uid"], rid)).fetchone():
            db.execute("ROLLBACK")
            return err("你已在此餐廳的候位名單中", 409)
        pos = db.execute("SELECT COALESCE(MAX(position),0)+1 FROM queue WHERE restaurant_id=?", (rid,)).fetchone()[0]
        cur = db.execute("INSERT INTO queue(user_id,restaurant_id,party_size,position) VALUES(?,?,?,?)", (session["uid"], rid, size, pos))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    return jsonify({"id": cur.lastrowid, "position": pos}), 201


@app.get("/api/queue/mine")
@login_required()
def my_queue():
    return jsonify(rows(get_db().execute("""SELECT q.*, s.name restaurant_name,
        (SELECT COUNT(*) FROM queue x WHERE x.restaurant_id=q.restaurant_id AND x.position<q.position AND x.status IN ('候位中','已通知')) ahead
        FROM queue q JOIN restaurants s ON s.id=q.restaurant_id WHERE q.user_id=? ORDER BY q.id DESC""", (session["uid"],))))


@app.post("/api/queue/<int:i>/cancel")
@login_required()
def cancel_queue(i):
    db = get_db()
    r = db.execute("SELECT status FROM queue WHERE id=? AND user_id=?", (i, session["uid"])).fetchone()
    if not r:
        return err("找不到候位", 404)
    if r["status"] not in ("候位中", "已通知"):
        return err("此候位無法取消", 409)
    db.execute("UPDATE queue SET status='已取消' WHERE id=?", (i,))
    return jsonify({"ok": True})


# ---------- 管理員 ----------
@app.get("/api/admin/reservations")
@login_required(admin=True)
def admin_reservations():
    sql = "SELECT r.*, s.name restaurant_name, u.name user_name FROM reservations r JOIN restaurants s ON s.id=r.restaurant_id JOIN users u ON u.id=r.user_id WHERE 1=1"
    args = []
    for col, key in (("r.date", "date"), ("r.restaurant_id", "restaurant_id"), ("r.status", "status")):
        v = request.args.get(key)
        if v:
            sql += f" AND {col}=?"
            args.append(v)
    return jsonify(rows(get_db().execute(sql + " ORDER BY r.date DESC, r.time DESC", args)))


@app.put("/api/admin/reservations/<int:i>")
@login_required(admin=True)
def admin_update_reservation(i):
    st = body().get("status")
    if st not in RES_STATUS:
        return err("狀態不正確")
    cur = get_db().execute("UPDATE reservations SET status=? WHERE id=?", (st, i))
    return jsonify({"ok": True}) if cur.rowcount else err("找不到訂位", 404)


@app.get("/api/admin/queue")
@login_required(admin=True)
def admin_queue():
    sql = "SELECT q.*, s.name restaurant_name, u.name user_name FROM queue q JOIN restaurants s ON s.id=q.restaurant_id JOIN users u ON u.id=q.user_id WHERE 1=1"
    args = []
    for col, key in (("q.restaurant_id", "restaurant_id"), ("q.status", "status")):
        v = request.args.get(key)
        if v:
            sql += f" AND {col}=?"
            args.append(v)
    return jsonify(rows(get_db().execute(sql + " ORDER BY q.restaurant_id, q.position", args)))


@app.put("/api/admin/queue/<int:i>")
@login_required(admin=True)
def admin_update_queue(i):
    st = body().get("status")
    if st not in Q_STATUS:
        return err("狀態不正確")
    cur = get_db().execute("UPDATE queue SET status=? WHERE id=?", (st, i))
    return jsonify({"ok": True}) if cur.rowcount else err("找不到候位", 404)


@app.get("/api/admin/stats")
@login_required(admin=True)
def admin_stats():
    db = get_db()
    one = lambda sql, *a: db.execute(sql, a).fetchone()[0]
    return jsonify({
        "today_reservations": one("SELECT COUNT(*) FROM reservations WHERE date=? AND status!='已取消'", Date.today().isoformat()),
        "pending_reservations": one("SELECT COUNT(*) FROM reservations WHERE status='待確認'"),
        "waiting": one("SELECT COUNT(*) FROM queue WHERE status='候位中'"),
        "restaurants": one("SELECT COUNT(*) FROM restaurants"),
    })


@app.get("/")
def home():
    return app.send_static_file("index.html")


init_db()  # 重複執行安全;gunicorn / WSGI 載入時也會建立資料表

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
