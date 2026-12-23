import os, re, secrets, sqlite3, time, json, logging, threading, urllib.request
from functools import wraps
from flask import Flask, g, request, session, redirect, url_for, render_template, flash, abort, Response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix

DB_URL = os.environ.get("DATABASE_URL", "")
PRODUCTION = bool(os.environ.get("RENDER"))
if PRODUCTION and not (DB_URL and os.environ.get("SECRET_KEY")):
    raise RuntimeError("DATABASE_URL and SECRET_KEY must be set")

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
                  MAX_CONTENT_LENGTH=2 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=PRODUCTION)
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip().lower()
log = logging.getLogger("market")

# ---------- database ----------
def connect():
    if DB_URL:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(DB_URL, row_factory=dict_row)
    con = sqlite3.connect(os.environ.get("SQLITE_PATH", "market.db"))
    con.row_factory = sqlite3.Row
    return con

def sql(query, args=(), con=None):
    con = con or g.setdefault("db", connect())
    cur = con.execute(query.replace("?", "%s") if DB_URL else query, args)
    return cur.fetchall() if cur.description else []

def init_db():
    serial = "SERIAL PRIMARY KEY" if DB_URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
    blob = "BYTEA" if DB_URL else "BLOB"
    con = connect()
    sql(f"""CREATE TABLE IF NOT EXISTS users(id {serial}, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
        phone TEXT NOT NULL, password TEXT NOT NULL, notify_email INTEGER NOT NULL, notify_sms INTEGER NOT NULL)""", con=con)
    sql(f"""CREATE TABLE IF NOT EXISTS listings(id {serial}, user_id INTEGER NOT NULL REFERENCES users(id),
        title TEXT NOT NULL, price NUMERIC NOT NULL, description TEXT NOT NULL, photo {blob}, photo_type TEXT)""", con=con)
    sql("""CREATE TABLE IF NOT EXISTS interests(listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id), PRIMARY KEY(listing_id, user_id))""", con=con)
    # Counters for rate limits, kept in the database so restarts do not reset them.
    sql("CREATE TABLE IF NOT EXISTS hits(bucket TEXT NOT NULL, at BIGINT NOT NULL)", con=con)
    con.commit(); con.close()

@app.teardown_appcontext
def close_db(error):
    con = g.pop("db", None)
    if con:
        con.rollback() if error else con.commit()
        con.close()

def allowed(bucket, limit, seconds):
    now = int(time.time())
    sql("DELETE FROM hits WHERE at < ?", (now - 86400,))
    if sql("SELECT COUNT(*) AS n FROM hits WHERE bucket=? AND at>?", (bucket, now - seconds))[0]["n"] >= limit:
        return False
    sql("INSERT INTO hits(bucket, at) VALUES(?,?)", (bucket, now))
    return True

# ---------- notifications ----------
def post_json(url, headers, data):
    req = urllib.request.Request(url, json.dumps(data).encode(),
                                 {"Content-Type": "application/json", "User-Agent": "market-square", **headers})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            log.warning("notification accepted: %s %s", url, r.status)
    except Exception as e:
        log.warning("notification failed: %s %s", url, e)

def deliver(url, headers, data):
    threading.Thread(target=post_json, args=(url, headers, data), daemon=True).start()

def send_email(to, subject, text):
    key, sender = os.environ.get("RESEND_API_KEY"), os.environ.get("MAIL_FROM")
    if not (key and sender):
        return log.warning("email not configured, skipped: %s", subject)
    deliver("https://api.resend.com/emails", {"Authorization": "Bearer " + key},
            {"from": sender, "to": [to], "subject": subject, "text": text})

def send_sms(phone, text):
    key, sender = os.environ.get("ARKESEL_API_KEY"), os.environ.get("SMS_SENDER")
    if not (key and sender):
        return log.warning("sms not configured, skipped")
    # Daily cap so abuse cannot run up the bill.
    if not allowed("sms-all", int(os.environ.get("SMS_DAILY_LIMIT", "50")), 86400):
        return log.warning("daily sms limit reached")
    deliver("https://sms.arkesel.com/api/v2/sms/send", {"api-key": key},
            {"sender": sender, "message": text[:300], "recipients": [phone]})

def notify(user, subject, text):
    if user["notify_email"]:
        send_email(user["email"], subject, text + "\n\nTo stop these messages, change Alerts in your account.")
    if user["notify_sms"]:
        send_sms(user["phone"], "Market Square: " + text)

# ---------- helpers ----------
def clean_phone(raw):
    d = re.sub(r"[\s()+-]", "", raw)
    if re.fullmatch(r"0\d{9}", d):
        d = "233" + d[1:]
    return "+" + d if re.fullmatch(r"233\d{9}", d) else None

def current_user():
    if "uid" not in session:
        return None
    if "user" not in g:
        rows = sql("SELECT * FROM users WHERE id=?", (session["uid"],))
        g.user = rows[0] if rows else None
    return g.user

def is_admin(user):
    return bool(user and ADMIN_EMAIL and user["email"] == ADMIN_EMAIL)

def login_required(view):
    @wraps(view)
    def inner(*a, **kw):
        return view(*a, **kw) if current_user() else redirect(url_for("login"))
    return inner

def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    return session["csrf"]

app.jinja_env.globals.update(csrf=csrf, current_user=current_user, is_admin=is_admin)

@app.before_request
def check_csrf():
    if request.method == "POST" and not secrets.compare_digest(
            request.form.get("csrf", "").encode(), session.get("csrf", "-").encode()):
        abort(400)

@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Content-Security-Policy"] = "default-src 'self'"
    return r

def sign_in(uid):
    session.clear()
    session["uid"] = uid

# ---------- pages ----------
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        f = request.form
        name, email = f.get("name", "").strip()[:40], f.get("email", "").strip().lower()[:100]
        phone, password = clean_phone(f.get("phone", "")), f.get("password", "")
        error = None
        if not name: error = "Enter your name."
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): error = "Enter a valid email."
        elif not phone: error = "Enter a Ghana number, e.g. 024 000 0000."
        elif len(password) < 8: error = "Use at least 8 characters for the password."
        elif not allowed("signup:" + (request.remote_addr or ""), 5, 3600): error = "Too many tries. Try again later."
        elif sql("SELECT 1 AS x FROM users WHERE email=?", (email,)): error = "That email already has an account."
        if not error:
            uid = sql("INSERT INTO users(name,email,phone,password,notify_email,notify_sms) VALUES(?,?,?,?,?,?) RETURNING id",
                      (name, email, phone, generate_password_hash(password), int("notify_email" in f), int("notify_sms" in f)))[0]["id"]
            sign_in(uid)
            notify(current_user(), "Welcome to Market Square", "Your account is ready.")
            flash("Your account is ready.")
            return redirect(url_for("home"))
        flash(error)
    return render_template("signup.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()[:100]
        if not allowed("login:%s:%s" % (request.remote_addr, email), 8, 900):
            flash("Too many tries. Wait 15 minutes.")
        else:
            rows = sql("SELECT * FROM users WHERE email=?", (email,))
            if rows and check_password_hash(rows[0]["password"], request.form.get("password", "")):
                sign_in(rows[0]["id"])
                return redirect(url_for("home"))
            flash("Wrong email or password.")
    return render_template("login.html")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.post("/alerts")
@login_required
def alerts():
    sql("UPDATE users SET notify_email=?, notify_sms=? WHERE id=?",
        (int("notify_email" in request.form), int("notify_sms" in request.form), session["uid"]))
    flash("Alerts saved.")
    return redirect(url_for("home"))

@app.get("/")
@login_required
def home():
    q = request.args.get("q", "").strip()[:60]
    like = "%" + q.lower().replace("\\", "").replace("%", "").replace("_", "") + "%"
    items = sql("""SELECT l.id, l.title, l.price, l.description, l.user_id, l.photo_type, u.name AS seller, u.phone
        FROM listings l JOIN users u ON u.id=l.user_id
        WHERE LOWER(l.title) LIKE ? OR LOWER(u.name) LIKE ? ORDER BY l.id DESC LIMIT 100""", (like, like))
    return render_template("home.html", items=items, q=q)

def image_type(data):
    if data.startswith(b"\xff\xd8\xff"): return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"): return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP": return "image/webp"

@app.post("/sell")
@login_required
def sell():
    f, user = request.form, current_user()
    title, desc = f.get("title", "").strip()[:60], f.get("description", "").strip()[:200]
    try:
        price = round(float(f.get("price", "")), 2)
    except ValueError:
        price = -1
    upload = request.files.get("photo")
    data = upload.read() if upload and upload.filename else None
    kind = image_type(data) if data else None
    if not title or not 0 <= price <= 10_000_000:
        flash("Enter an item name and a valid price.")
    elif data and not kind:
        flash("Use a JPG, PNG or WebP photo.")
    elif not allowed("sell:%s" % user["id"], 10, 3600):
        flash("You have posted a lot. Try again later.")
    else:
        sql("INSERT INTO listings(user_id,title,price,description,photo,photo_type) VALUES(?,?,?,?,?,?)",
            (user["id"], title, price, desc, data, kind))
        if ADMIN_EMAIL:
            for admin in sql("SELECT * FROM users WHERE email=?", (ADMIN_EMAIL,)):
                notify(admin, "New item posted", "New item posted: %s by %s." % (title, user["name"]))
        flash("Posted.")
    return redirect(url_for("home"))

@app.get("/photo/<int:item>")
@login_required
def photo(item):
    rows = sql("SELECT photo, photo_type FROM listings WHERE id=?", (item,))
    if not rows or not rows[0]["photo"]:
        abort(404)
    return Response(bytes(rows[0]["photo"]), mimetype=rows[0]["photo_type"])

@app.post("/interest/<int:item>")
@login_required
def interest(item):
    buyer = current_user()
    rows = sql("""SELECT l.title, u.* FROM listings l JOIN users u ON u.id=l.user_id WHERE l.id=?""", (item,))
    if not rows or rows[0]["id"] == buyer["id"]:
        abort(404)
    if sql("SELECT 1 AS x FROM interests WHERE listing_id=? AND user_id=?", (item, buyer["id"])):
        flash("You already told this seller.")
    elif not allowed("interest:%s" % buyer["id"], 10, 3600):
        flash("Too many requests. Try again later.")
    else:
        sql("INSERT INTO interests(listing_id,user_id) VALUES(?,?)", (item, buyer["id"]))
        notify(rows[0], "A buyer is interested", "%s is interested in your %s. Call or WhatsApp %s."
               % (buyer["name"], rows[0]["title"], buyer["phone"]))
        flash("The seller has been told. They can see your name and number.")
    return redirect(url_for("home"))

@app.post("/remove/<int:item>")
@login_required
def remove(item):
    user = current_user()
    rows = sql("SELECT user_id FROM listings WHERE id=?", (item,))
    if not rows or (rows[0]["user_id"] != user["id"] and not is_admin(user)):
        abort(404)
    sql("DELETE FROM interests WHERE listing_id=?", (item,))
    sql("DELETE FROM listings WHERE id=?", (item,))
    flash("Item removed.")
    return redirect(url_for("home"))

init_db()
if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 5000)))
