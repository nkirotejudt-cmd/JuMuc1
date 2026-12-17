import os, re, secrets, sqlite3
from datetime import date
from functools import wraps
import click
from flask import Flask, g, session, request, redirect, url_for, flash, abort, render_template, send_from_directory
from PIL import Image, ImageOps
from jinja2 import DictLoader
from werkzeug.security import generate_password_hash, check_password_hash
from templates import TEMPLATES

app = Flask(__name__)
# Set SECRET_KEY in production, or everyone is logged out on each restart
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
                  SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=5 * 1024 * 1024,
                  SESSION_COOKIE_SECURE=os.getenv("FLASK_ENV") == "production")
app.jinja_loader = DictLoader(TEMPLATES)
DB = os.getenv("DB_PATH", "jumuc.db")
SERVICES = ["Mechanic", "Salonist", "Barber", "Plumber", "Electrician", "Baker",
            "Carpenter", "Painter", "Cleaner", "Tailor", "Appliance repair"]

UPLOADS = os.path.abspath(os.getenv("UPLOAD_DIR", "uploads"))
os.makedirs(UPLOADS, exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS photos(name TEXT PRIMARY KEY,
  user_id INTEGER REFERENCES users(id), kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  phone TEXT UNIQUE NOT NULL, password TEXT NOT NULL, is_admin INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS providers(user_id INTEGER PRIMARY KEY REFERENCES users(id),
  business TEXT NOT NULL, service TEXT NOT NULL, town TEXT NOT NULL,
  price INTEGER NOT NULL, about TEXT, verified INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,
  customer_id INTEGER REFERENCES users(id), provider_id INTEGER REFERENCES providers(user_id),
  day TEXT NOT NULL, location TEXT NOT NULL, details TEXT NOT NULL,
  status TEXT DEFAULT 'pending', rating INTEGER, review TEXT);
"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g: g.db.close()

with sqlite3.connect(DB) as con:
    con.executescript(SCHEMA)

def phone254(raw):
    p = re.sub(r"[\s+-]", "", raw)
    if p.startswith("0"): p = "254" + p[1:]
    return p if re.fullmatch(r"254[17]\d{8}", p) else None

def field(name, limit=100):
    value = request.form.get(name, "").strip()[:limit]
    if not value: abort(400, f"Please fill in {name}.")
    return value

@app.before_request
def load():
    g.user = db().execute("SELECT * FROM users WHERE id=?", (session.get("uid"),)).fetchone()
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and not secrets.compare_digest(
            request.form.get("csrf", "").encode(), session["csrf"].encode()):
        abort(400, "Your form expired. Go back, refresh and try again.")

def photos_of(uid):
    return db().execute("SELECT * FROM photos WHERE user_id=? ORDER BY rowid", (uid,)).fetchall()

def save_photo(file, kind):
    try:
        img = Image.open(file.stream, formats=["JPEG", "PNG", "WEBP"])
        img = ImageOps.exif_transpose(img).convert("RGB")
    except (OSError, Image.DecompressionBombError):
        return False
    img.thumbnail((1200, 1200))
    name = secrets.token_hex(16) + ".jpg"
    img.save(os.path.join(UPLOADS, name), quality=82)  # re-saving drops GPS metadata
    with db() as c:
        c.execute("INSERT INTO photos VALUES(?,?,?)", (name, g.user["id"], kind))
    return True

def remove_photo(name):
    with db() as c:
        n = c.execute("DELETE FROM photos WHERE name=? AND user_id=?", (name, g.user["id"])).rowcount
    path = os.path.join(UPLOADS, os.path.basename(name))
    if n and os.path.exists(path): os.remove(path)

def login_required(f):
    @wraps(f)
    def inner(*a, **k):
        if not g.user: return redirect(url_for("login"))
        return f(*a, **k)
    return inner

LISTING = """SELECT p.*, u.name,
  (SELECT name FROM photos WHERE user_id=p.user_id AND kind='avatar') avatar, ROUND(AVG(b.rating),1) stars, COUNT(b.rating) reviews
  FROM providers p JOIN users u ON u.id=p.user_id
  LEFT JOIN bookings b ON b.provider_id=p.user_id """

@app.route("/")
def home():
    service, town = request.args.get("service", ""), request.args.get("town", "").strip()
    rows = db().execute(LISTING + """WHERE p.verified=1 AND (?='' OR p.service=?)
      AND p.town LIKE ? GROUP BY p.user_id ORDER BY stars DESC, reviews DESC LIMIT 60""",
      (service, service, f"%{town}%")).fetchall()
    return render_template("home.html", rows=rows, services=SERVICES, service=service, town=town)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        phone, pw = phone254(field("phone")), request.form.get("password", "")
        if not phone or len(pw) < 8:
            flash("Use a Kenyan mobile number and a password of 8+ characters.")
        else:
            try:
                with db() as c:
                    uid = c.execute("INSERT INTO users(name,phone,password) VALUES(?,?,?)",
                        (field("name"), phone, generate_password_hash(pw))).lastrowid
                session.clear(); session["uid"] = uid
                return redirect(url_for("home"))
            except sqlite3.IntegrityError:
                flash("That number already has an account. Log in instead.")
    return render_template("auth.html", signup=True)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE phone=?",
                         (phone254(request.form.get("phone", "")),)).fetchone()
        if u and check_password_hash(u["password"], request.form.get("password", "")):
            session.clear(); session["uid"] = u["id"]
            return redirect(url_for("home"))
        flash("Wrong phone number or password.")
    return render_template("auth.html", signup=False)

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/uploads/<name>")
def uploads(name):
    return send_from_directory(UPLOADS, name)

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        if request.form.get("remove"):
            remove_photo(request.form["remove"])
            return redirect(url_for("profile"))
        with db() as c:
            c.execute("UPDATE users SET name=? WHERE id=?", (field("name"), g.user["id"]))
        added = False
        for kind in ("avatar", "work"):
            file = request.files.get(kind)
            if not file or not file.filename: continue
            old = [p["name"] for p in photos_of(g.user["id"]) if p["kind"] == kind]
            if kind == "work" and len(old) >= 6:
                flash("You can have up to 6 work photos. Remove one first.")
            elif not save_photo(file, kind):
                flash("Use a JPG, PNG or WebP image.")
            else:
                added = True
                if kind == "avatar":
                    for name in old: remove_photo(name)
        if added:
            with db() as c:  # new photos go back to the admin for review
                c.execute("UPDATE providers SET verified=0 WHERE user_id=?", (g.user["id"],))
        flash("Profile saved.")
        return redirect(url_for("profile"))
    is_provider = db().execute("SELECT 1 FROM providers WHERE user_id=?", (g.user["id"],)).fetchone()
    return render_template("profile.html", photos=photos_of(g.user["id"]), is_provider=is_provider)

@app.errorhandler(413)
def too_big(_):
    return "That image is over 5 MB. Go back and pick a smaller one.", 413

@app.route("/offer", methods=["GET", "POST"])
@login_required
def offer():
    mine = db().execute("SELECT * FROM providers WHERE user_id=?", (g.user["id"],)).fetchone()
    if request.method == "POST":
        service, price = field("service"), request.form.get("price", type=int)
        if service not in SERVICES or not price or not 0 < price <= 1_000_000: abort(400)
        with db() as c:
            # Any edit sends the listing back for review
            c.execute("""INSERT INTO providers(user_id,business,service,town,price,about)
              VALUES(?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET business=excluded.business,
              service=excluded.service, town=excluded.town, price=excluded.price,
              about=excluded.about, verified=0""", (g.user["id"], field("business"), service,
              field("town"), price, field("about", 600)))
        flash("Saved. Your listing appears once an admin verifies it.")
        return redirect(url_for("offer"))
    return render_template("offer.html", p=mine, services=SERVICES)

@app.route("/provider/<int:pid>", methods=["GET", "POST"])
def provider(pid):
    p = db().execute(LISTING + "WHERE p.user_id=? AND p.verified=1 GROUP BY p.user_id", (pid,)).fetchone()
    if not p: abort(404)
    if request.method == "POST":
        if not g.user: return redirect(url_for("login"))
        if g.user["id"] == pid: abort(400, "You can't book yourself.")
        day = field("day")
        try:
            if date.fromisoformat(day) < date.today(): abort(400, "Pick today or a later date.")
        except ValueError:
            abort(400, "Pick a valid date.")
        with db() as c:
            c.execute("INSERT INTO bookings(customer_id,provider_id,day,location,details) VALUES(?,?,?,?,?)",
                      (g.user["id"], pid, day, field("location", 200), field("details", 600)))
        flash("Request sent. You'll see their number once they accept.")
        return redirect(url_for("bookings"))
    reviews = db().execute("""SELECT b.rating,b.review,u.name FROM bookings b JOIN users u
      ON u.id=b.customer_id WHERE provider_id=? AND rating IS NOT NULL ORDER BY b.id DESC""", (pid,)).fetchall()
    return render_template("provider.html", p=p, reviews=reviews, photos=photos_of(pid), today=date.today().isoformat())

@app.route("/bookings")
@login_required
def bookings():
    rows = db().execute("""SELECT b.*, p.business, c.name customer, c.phone customer_phone,
      s.phone provider_phone FROM bookings b JOIN providers p ON p.user_id=b.provider_id
      JOIN users c ON c.id=b.customer_id JOIN users s ON s.id=b.provider_id
      WHERE ? IN (b.customer_id,b.provider_id) ORDER BY b.id DESC""", (g.user["id"],)).fetchall()
    return render_template("bookings.html", rows=rows)

@app.post("/bookings/<int:bid>/<action>")
@login_required
def act(bid, action):
    rules = {"accepted": ("provider_id", ["pending"]), "declined": ("provider_id", ["pending"]),
             "completed": ("provider_id", ["accepted"]),
             "cancelled": ("customer_id", ["pending", "accepted"])}
    b = db().execute("SELECT * FROM bookings WHERE id=?", (bid,)).fetchone()
    if not b: abort(404)
    with db() as c:
        if action == "review":
            stars = request.form.get("rating", type=int)
            if (b["customer_id"] != g.user["id"] or b["status"] != "completed"
                    or b["rating"] or stars not in range(1, 6)): abort(403)
            c.execute("UPDATE bookings SET rating=?, review=? WHERE id=?",
                      (stars, request.form.get("review", "")[:400], bid))
        else:
            if action not in rules: abort(404)
            owner, allowed = rules[action]
            if b[owner] != g.user["id"] or b["status"] not in allowed: abort(403)
            c.execute("UPDATE bookings SET status=? WHERE id=?", (action, bid))
    return redirect(url_for("bookings"))

@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if not g.user["is_admin"]: abort(403)
    if request.method == "POST":
        with db() as c:
            c.execute("UPDATE providers SET verified=? WHERE user_id=?",
                      (request.form.get("verified", type=int), request.form.get("id", type=int)))
        return redirect(url_for("admin"))
    rows = db().execute("""SELECT p.*, u.phone FROM providers p JOIN users u ON u.id=p.user_id
                           ORDER BY verified, business""").fetchall()
    return render_template("admin.html", rows=rows, photos_of=photos_of)

@app.cli.command("make-admin")
@click.argument("phone")
def make_admin(phone):
    with db() as c:
        n = c.execute("UPDATE users SET is_admin=1 WHERE phone=?", (phone254(phone),)).rowcount
    print("Done" if n else "Register that number first")

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
