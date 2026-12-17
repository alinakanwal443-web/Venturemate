"""Login, roles, admin panel and dashboard APIs for VentureMate."""
import os, re, time, secrets
from datetime import date, datetime
from functools import wraps
from flask import Blueprint, jsonify, request, session, redirect, render_template
from werkzeug.security import generate_password_hash, check_password_hash

bp = Blueprint("auth", __name__)
_ctx = {}
FAILS = {}  # "ip|email" -> [timestamps]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def init_auth(app, connect_db, get_market_observations, market_analysis, finance_summary, mongo_database):
    _ctx.update(db=connect_db, obs=get_market_observations, analysis=market_analysis,
                fin=finance_summary, mongo=mongo_database)
    key = os.getenv("SECRET_KEY")
    if not key:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".secret_key")
        if os.path.exists(path):
            key = open(path).read().strip()
        else:
            key = secrets.token_hex(32)
            open(path, "w").write(key)
    app.secret_key = key
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 14)
    _migrate()
    app.register_blueprint(bp)

    @app.before_request
    def require_login():
        p = request.path
        if p.startswith("/api/") and not (p.startswith("/api/auth/") or p == "/api/status"):
            if not current_user():
                return jsonify({"ok": False, "error": "Please log in first.", "login": True}), 401
            if p.startswith("/api/admin/") and current_user()["role"] != "admin":
                return jsonify({"ok": False, "error": "Admin access only."}), 403


def _migrate():
    with _ctx["db"]() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user', status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL, last_login TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS trend_updates (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, segment TEXT,
            direction TEXT NOT NULL, note TEXT, emoji TEXT, created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS budget_targets_u (
            user_id INTEGER NOT NULL, month TEXT NOT NULL, amount INTEGER NOT NULL,
            PRIMARY KEY (user_id, month))""")
        for table in ("ideas", "finance_entries", "market_observations"):
            cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
            if "user_id" not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER")
        # legacy budget targets (no owner) are claimed with the first admin
    # optional admin seeded from .env
    email, pw = (os.getenv("ADMIN_EMAIL") or "").strip().lower(), os.getenv("ADMIN_PASSWORD") or ""
    if email and len(pw) >= 8:
        with _ctx["db"]() as c:
            if not c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                cur = c.execute("INSERT INTO users (name,email,password_hash,role,status,created_at) VALUES (?,?,?,?,?,?)",
                                ("Admin", email, generate_password_hash(pw), "admin", "active", _now()))
                _claim_legacy(c, cur.lastrowid)


def _now():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def _claim_legacy(c, uid):
    """Data created before login existed goes to the first admin."""
    for table in ("ideas", "finance_entries", "market_observations"):
        c.execute(f"UPDATE {table} SET user_id=? WHERE user_id IS NULL", (uid,))
    for r in c.execute("SELECT month, amount FROM budget_targets").fetchall():
        c.execute("INSERT OR IGNORE INTO budget_targets_u (user_id, month, amount) VALUES (?,?,?)", (uid, r[0], r[1]))
    db = _ctx["mongo"]()
    if db is not None:
        for coll in ("finance_entries", "budget_targets", "market_observations"):
            db[coll].update_many({"user_id": {"$exists": False}}, {"$set": {"user_id": uid}})


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    with _ctx["db"]() as c:
        row = c.execute("SELECT id,name,email,role,status FROM users WHERE id=?", (uid,)).fetchone()
    if not row or row["status"] != "active":
        session.clear()
        return None
    return dict(row)


def public(u):
    return {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]}


def page_login_required(role=None):
    def deco(fn):
        @wraps(fn)
        def inner(*a, **k):
            u = current_user()
            if not u:
                return redirect("/login")
            if role and u["role"] != role:
                return redirect("/")
            return fn(*a, **k)
        return inner
    return deco


# ---------- pages ----------
@bp.route("/")
@page_login_required()
def home():
    return render_template("app.html", user=current_user())


@bp.route("/login")
def login_page():
    if current_user():
        return redirect("/")
    return render_template("login.html")


@bp.route("/admin")
@page_login_required("admin")
def admin_page():
    return render_template("admin.html", user=current_user())


# ---------- auth api ----------
@bp.route("/api/auth/register", methods=["POST"])
def register():
    d = request.get_json(silent=True) or {}
    name = str(d.get("name", "")).strip()[:60]
    email = str(d.get("email", "")).strip().lower()[:120]
    pw = str(d.get("password", ""))
    if len(name) < 2 or not EMAIL_RE.match(email) or len(pw) < 8:
        return jsonify({"ok": False, "error": "Enter your name, a valid email and a password of 8+ characters."}), 400
    with _ctx["db"]() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            return jsonify({"ok": False, "error": "This email is already registered. Try logging in."}), 409
        first = c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        cur = c.execute("INSERT INTO users (name,email,password_hash,role,status,created_at,last_login) VALUES (?,?,?,?,?,?,?)",
                        (name, email, generate_password_hash(pw), "admin" if first else "user", "active", _now(), _now()))
        uid = cur.lastrowid
        if first:
            _claim_legacy(c, uid)
    session.clear(); session["uid"] = uid; session.permanent = True
    return jsonify({"ok": True, "user": public(current_user())})


@bp.route("/api/auth/login", methods=["POST"])
def login():
    d = request.get_json(silent=True) or {}
    email = str(d.get("email", "")).strip().lower()[:120]
    pw = str(d.get("password", ""))
    key = f"{request.remote_addr}|{email}"
    now = time.time()
    FAILS[key] = [t for t in FAILS.get(key, []) if now - t < 300]
    if len(FAILS[key]) >= 5:
        return jsonify({"ok": False, "error": "Too many attempts. Please wait 5 minutes and try again."}), 429
    with _ctx["db"]() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row or not check_password_hash(row["password_hash"], pw):
            FAILS[key].append(now)
            return jsonify({"ok": False, "error": "Email or password is incorrect."}), 401
        if row["status"] != "active":
            return jsonify({"ok": False, "error": "This account has been blocked. Contact the admin."}), 403
        c.execute("UPDATE users SET last_login=? WHERE id=?", (_now(), row["id"]))
    FAILS.pop(key, None)
    session.clear(); session["uid"] = row["id"]; session.permanent = True
    return jsonify({"ok": True, "user": public(current_user())})


@bp.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@bp.route("/api/auth/me")
def me():
    u = current_user()
    return jsonify({"ok": bool(u), "user": public(u) if u else None})


@bp.route("/api/auth/profile", methods=["POST"])
def profile():
    u = current_user()
    if not u:
        return jsonify({"ok": False, "error": "Please log in first."}), 401
    d = request.get_json(silent=True) or {}
    name = str(d.get("name", u["name"])).strip()[:60]
    new_pw = str(d.get("new_password", ""))
    if len(name) < 2:
        return jsonify({"ok": False, "error": "Name is too short."}), 400
    with _ctx["db"]() as c:
        if new_pw:
            row = c.execute("SELECT password_hash FROM users WHERE id=?", (u["id"],)).fetchone()
            if len(new_pw) < 8 or not check_password_hash(row["password_hash"], str(d.get("old_password", ""))):
                return jsonify({"ok": False, "error": "Current password is wrong or new password is under 8 characters."}), 400
            c.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(new_pw), u["id"]))
        c.execute("UPDATE users SET name=? WHERE id=?", (name, u["id"]))
    return jsonify({"ok": True, "user": public(current_user())})


# ---------- dashboard (user) ----------
def segment_movers():
    rows = _ctx["obs"]()
    segs = sorted({r["segment"] for r in rows})
    out = []
    for s in segs:
        a = _ctx["analysis"](s)
        m = a["monthly"]
        if not m:
            continue
        last = m[-1]
        prev = m[-2] if len(m) > 1 else None
        d_change = round(last["average_demand"] - prev["average_demand"], 2) if prev else None
        p_change = None
        if prev and prev["average_price"] and last["average_price"]:
            p_change = round((last["average_price"] - prev["average_price"]) / prev["average_price"] * 100, 1)
        f = a["forecast"]["demand_score"]
        trend = f["trend"] if f.get("value") is not None else ("rising" if (d_change or 0) > 0 else "falling" if (d_change or 0) < 0 else "stable") if prev else "new"
        out.append({"segment": s, "demand": last["average_demand"], "price": last["average_price"],
                    "demand_change": d_change, "price_change_pct": p_change, "trend": trend,
                    "forecast_demand": f.get("value"), "forecast_price": a["forecast"]["average_price"].get("value"),
                    "demand_series": [x["average_demand"] for x in m][-8:],
                    "price_series": [x["average_price"] for x in m if x["average_price"] is not None][-8:],
                    "fictional": "fictional" in s.lower(), "months": len(m)})
    out.sort(key=lambda x: ((x["demand_change"] or 0), x["demand"]), reverse=True)
    return out


@bp.route("/api/dashboard")
def dashboard():
    u = current_user()
    month = date.today().strftime("%Y-%m")
    with _ctx["db"]() as c:
        ideas = c.execute("SELECT COUNT(*) FROM ideas WHERE user_id=?", (u["id"],)).fetchone()[0]
        best = c.execute("SELECT name, score FROM ideas WHERE user_id=? ORDER BY score DESC LIMIT 1", (u["id"],)).fetchone()
        updates = [dict(r) for r in c.execute("SELECT * FROM trend_updates ORDER BY id DESC LIMIT 12")]
    fin = _ctx["fin"](month)
    fin.pop("entries", None)
    return jsonify({"ok": True, "user": public(u), "ideas": ideas,
                    "best_idea": dict(best) if best else None, "finance": fin,
                    "updates": updates, "movers": segment_movers()})


# ---------- admin api ----------
@bp.route("/api/admin/stats")
def admin_stats():
    with _ctx["db"]() as c:
        n = lambda q: c.execute(q).fetchone()[0]
        stats = {"users": n("SELECT COUNT(*) FROM users"),
                 "blocked": n("SELECT COUNT(*) FROM users WHERE status!='active'"),
                 "admins": n("SELECT COUNT(*) FROM users WHERE role='admin'"),
                 "ideas": n("SELECT COUNT(*) FROM ideas"),
                 "observations": n("SELECT COUNT(*) FROM market_observations"),
                 "updates": n("SELECT COUNT(*) FROM trend_updates"),
                 "new_week": n("SELECT COUNT(*) FROM users WHERE created_at >= datetime('now','-7 days')")}
        signups = [dict(r) for r in c.execute(
            "SELECT substr(created_at,1,10) d, COUNT(*) n FROM users GROUP BY d ORDER BY d DESC LIMIT 14")][::-1]
        cats = [dict(r) for r in c.execute(
            "SELECT category, COUNT(*) n FROM ideas GROUP BY category ORDER BY n DESC LIMIT 6")]
    db = _ctx["mongo"]()
    stats["finance_entries"] = (db.finance_entries.count_documents({}) if db is not None else
                                _count("finance_entries"))
    return jsonify({"ok": True, "stats": stats, "signups": signups, "categories": cats})


def _count(t):
    with _ctx["db"]() as c:
        return c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]


@bp.route("/api/admin/users")
def admin_users():
    with _ctx["db"]() as c:
        rows = [dict(r) for r in c.execute("""SELECT u.id,u.name,u.email,u.role,u.status,u.created_at,u.last_login,
            (SELECT COUNT(*) FROM ideas i WHERE i.user_id=u.id) ideas FROM users u ORDER BY u.id DESC""")]
    return jsonify({"ok": True, "users": rows})


@bp.route("/api/admin/users/<int:uid>", methods=["POST"])
def admin_user_action(uid):
    me_ = current_user()
    action = str((request.get_json(silent=True) or {}).get("action", ""))
    if uid == me_["id"]:
        return jsonify({"ok": False, "error": "You cannot change your own account here."}), 400
    with _ctx["db"]() as c:
        if action == "block":
            c.execute("UPDATE users SET status='blocked' WHERE id=?", (uid,))
        elif action == "unblock":
            c.execute("UPDATE users SET status='active' WHERE id=?", (uid,))
        elif action == "make_admin":
            c.execute("UPDATE users SET role='admin' WHERE id=?", (uid,))
        elif action == "make_user":
            c.execute("UPDATE users SET role='user' WHERE id=?", (uid,))
        elif action == "delete":
            c.execute("DELETE FROM ideas WHERE user_id=?", (uid,))
            c.execute("DELETE FROM finance_entries WHERE user_id=?", (uid,))
            c.execute("DELETE FROM budget_targets_u WHERE user_id=?", (uid,))
            c.execute("DELETE FROM users WHERE id=?", (uid,))
            db = _ctx["mongo"]()
            if db is not None:
                db.finance_entries.delete_many({"user_id": uid})
                db.budget_targets.delete_many({"user_id": uid})
        else:
            return jsonify({"ok": False, "error": "Unknown action."}), 400
    return jsonify({"ok": True})


@bp.route("/api/admin/trends", methods=["GET", "POST"])
def admin_trends():
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        title = str(d.get("title", "")).strip()[:120]
        direction = str(d.get("direction", ""))
        if not title or direction not in ("up", "down", "stable"):
            return jsonify({"ok": False, "error": "Title and direction (up/down/stable) are required."}), 400
        with _ctx["db"]() as c:
            c.execute("INSERT INTO trend_updates (title,segment,direction,note,emoji,created_at) VALUES (?,?,?,?,?,?)",
                      (title, str(d.get("segment", ""))[:80], direction, str(d.get("note", ""))[:300],
                       str(d.get("emoji", "📈"))[:4], _now()))
    with _ctx["db"]() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM trend_updates ORDER BY id DESC LIMIT 50")]
    return jsonify({"ok": True, "updates": rows})


@bp.route("/api/admin/trends/<int:tid>", methods=["DELETE"])
def admin_trend_delete(tid):
    with _ctx["db"]() as c:
        c.execute("DELETE FROM trend_updates WHERE id=?", (tid,))
    return jsonify({"ok": True})
