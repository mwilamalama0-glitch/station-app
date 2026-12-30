import sqlite3, os, secrets
from flask import g, current_app

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, pw TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'cashier', name TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS buses(id INTEGER PRIMARY KEY AUTOINCREMENT, reg TEXT UNIQUE NOT NULL, name TEXT, rows INTEGER NOT NULL DEFAULT 12, cols INTEGER NOT NULL DEFAULT 4, aisle_after INTEGER NOT NULL DEFAULT 2, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS routes(id INTEGER PRIMARY KEY AUTOINCREMENT, origin TEXT NOT NULL, dest TEXT NOT NULL, fare REAL NOT NULL, duration_min INTEGER DEFAULT 0, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY AUTOINCREMENT, route_id INTEGER NOT NULL, bus_id INTEGER NOT NULL, dep_at TEXT NOT NULL, fare REAL NOT NULL, status TEXT DEFAULT 'open', online INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE NOT NULL, trip_id INTEGER NOT NULL, name TEXT, phone TEXT, channel TEXT DEFAULT 'online', status TEXT DEFAULT 'held', total REAL DEFAULT 0, pay_method TEXT, expires_at TEXT, created_at TEXT, created_by TEXT, refunded REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER NOT NULL, trip_id INTEGER NOT NULL, seat TEXT NOT NULL, pax_name TEXT, code TEXT UNIQUE NOT NULL, status TEXT DEFAULT 'held', fare REAL DEFAULT 0, boarded_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS ux_seat ON tickets(trip_id, seat) WHERE status IN ('held','valid','boarded');
CREATE TABLE IF NOT EXISTS promos(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, descr TEXT, code TEXT, kind TEXT DEFAULT 'pct', value REAL DEFAULT 0, route_id INTEGER, starts TEXT, ends TEXT, min_seats INTEGER DEFAULT 1, max_uses INTEGER, active INTEGER DEFAULT 1, show_home INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS pickups(id INTEGER PRIMARY KEY AUTOINCREMENT, route_id INTEGER NOT NULL, name TEXT NOT NULL, offset_min INTEGER, note TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS gps(trip_id INTEGER PRIMARY KEY, token TEXT UNIQUE, active INTEGER DEFAULT 0, lat REAL, lng REAL, speed REAL, heading REAL, acc REAL, at TEXT, started_at TEXT, by_user TEXT);
CREATE TABLE IF NOT EXISTS bus_pos(bus_id INTEGER PRIMARY KEY, lat REAL, lng REAL, speed REAL, heading REAL, at TEXT, src TEXT);
CREATE TABLE IF NOT EXISTS gps_trail(id INTEGER PRIMARY KEY AUTOINCREMENT, bus_id INTEGER, lat REAL, lng REAL, at TEXT);
CREATE INDEX IF NOT EXISTS ix_trail ON gps_trail(bus_id, id);
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER NOT NULL, provider TEXT, method TEXT, phone TEXT, amount REAL, status TEXT DEFAULT 'pending', ext_ref TEXT, created_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS moves(id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER, from_trip INTEGER, to_trip INTEGER, kind TEXT, fee REAL DEFAULT 0, by_user TEXT, note TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS parcel_events(id INTEGER PRIMARY KEY AUTOINCREMENT, parcel_id INTEGER NOT NULL, status TEXT, place TEXT, note TEXT, by_user TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS refunds(id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER, amount REAL, reason TEXT, by_user TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS parcels(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, kind TEXT, trip_id INTEGER, sender TEXT, sender_phone TEXT, receiver TEXT, receiver_phone TEXT, descr TEXT, weight REAL, fee REAL, status TEXT DEFAULT 'received', pay_method TEXT, created_at TEXT, by_user TEXT);
CREATE TABLE IF NOT EXISTS sms(id INTEGER PRIMARY KEY AUTOINCREMENT, to_no TEXT, body TEXT, status TEXT, created_at TEXT, info TEXT);
CREATE TABLE IF NOT EXISTS qrlinks(id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE NOT NULL, label TEXT, target TEXT NOT NULL, scans INTEGER DEFAULT 0, active INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS lineup(id INTEGER PRIMARY KEY AUTOINCREMENT, bus_id INTEGER NOT NULL, route_id INTEGER NOT NULL, sort_key REAL NOT NULL, status TEXT DEFAULT 'waiting', trip_id INTEGER, note TEXT, queued_at TEXT, queued_by TEXT, closed_at TEXT);
CREATE TABLE IF NOT EXISTS passengers(id INTEGER PRIMARY KEY AUTOINCREMENT, phone TEXT UNIQUE NOT NULL, name TEXT, pw TEXT NOT NULL, created_at TEXT);
CREATE TABLE IF NOT EXISTS login_fails(id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, ip TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, who TEXT, what TEXT);
"""

DEFAULTS = {
    "theme": "night", "mode": "dark", "serial_prefix": "PT", "serial_next": "1", "ticket_style": "vintage", "luggage_note": "",
    "company": "Power Tools Logistics", "motto": "Culture of Continuous Improvement", "station": "Intercity Bus Station", "counter_cash": "1", "pay_later": "1", "pay_later_cutoff_min": "60", "pay_later_max": "2", "station_lat": "", "station_lng": "",
    "currency": "K", "hold_minutes": "10", "max_seats": "6", "refund_pct": "90", "refund_cutoff_hours": "2",
    "gateway": "test", "public_url": "http://localhost:5100",
    "tingg_client_id": "", "tingg_api_key": "", "tingg_env": "sandbox", "tingg_client_secret": "", "tingg_service_code": "", "tingg_base": "", "tingg_code_mtn": "", "tingg_code_airtel": "", "tingg_code_zamtel": "",
    "momo_base": "https://sandbox.momodeveloper.mtn.com", "momo_subscription_key": "", "momo_api_user": "", "momo_api_key": "", "momo_env": "sandbox", "momo_currency": "EUR",
    "sms_mode": "outbox", "sms_url": "", "sms_token": "", "sms_sender": "POWERTOOLS",
    "api_token": "", "online_enabled": "1", "demo_payments": "0", "overbook": "1", "overbook_online": "1", "overbook_max": "0", "warn_left": "5", "through_discount": "10", "parcel_base": "30", "parcel_per_kg": "8", "courier_base": "60", "courier_per_kg": "12", "courier_levels": "Standard=1, Express=1.5, Same day=2.5", "courier_pickup_fee": "30", "courier_delivery_fee": "40", "resched_self": "1", "resched_cutoff_h": "3", "resched_max": "2", "resched_fee": "0", "missed_fee": "0", "return_discount": "5", "connect_min_wait": "90", "connect_max_wait_h": "12", "connect_hubs": "Lusaka, Kapiri Mposhi", "powertools_url": "",
    "tts_provider": "", "tts_key": "", "tts_region": "southafricanorth", "tts_voice": "", "tts_daily_cap": "3000",
}

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DB_PATH"], timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

def close_db(e=None):
    db = g.pop("db", None)
    if db: db.close()

def init(app):
    app.teardown_appcontext(close_db)
    with app.app_context():
        db = get_db(); db.executescript(SCHEMA)
        cols = [r["name"] for r in db.execute("PRAGMA table_info(buses)").fetchall()]
        if "capacity" not in cols: db.execute("ALTER TABLE buses ADD COLUMN capacity INTEGER")
        bcols = [r["name"] for r in db.execute("PRAGMA table_info(bookings)").fetchall()]
        pcols = [r["name"] for r in db.execute("PRAGMA table_info(pickups)").fetchall()]
        if "lat" not in pcols: db.execute("ALTER TABLE pickups ADD COLUMN lat REAL")
        if "fare" not in pcols: db.execute("ALTER TABLE pickups ADD COLUMN fare REAL")
        if "lng" not in pcols: db.execute("ALTER TABLE pickups ADD COLUMN lng REAL")
        rcols = [r["name"] for r in db.execute("PRAGMA table_info(routes)").fetchall()]
        if "tingg_code" not in rcols: db.execute("ALTER TABLE routes ADD COLUMN tingg_code TEXT")
        for dst, cd in TINGG_CODES.items():
            db.execute("UPDATE routes SET tingg_code=? WHERE LOWER(TRIM(dest))=? AND COALESCE(tingg_code,'')=''", (cd, dst))
        for nm_, (la_, ln_) in COORDS.items():
            db.execute("UPDATE pickups SET lat=?, lng=? WHERE LOWER(TRIM(name))=? AND lat IS NULL", (la_, ln_, nm_))
        buscols = [r["name"] for r in db.execute("PRAGMA table_info(buses)").fetchall()]
        if "tracker_url" not in buscols: db.execute("ALTER TABLE buses ADD COLUMN tracker_url TEXT")
        if "pay_later" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN pay_later INTEGER DEFAULT 0")
        if "pickup_id" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN pickup_id INTEGER")
        if "pickup" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN pickup TEXT")
        if "link_to" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN link_to INTEGER")
        pc = [r["name"] for r in db.execute("PRAGMA table_info(parcels)").fetchall()]
        for col_, typ_ in (("level", "TEXT"), ("origin", "TEXT"), ("dest", "TEXT"), ("pin", "TEXT"), ("delivered_at", "TEXT"), ("place", "TEXT"), ("service", "TEXT"), ("pickup_addr", "TEXT"), ("deliver_addr", "TEXT"), ("value", "REAL")):
            if col_ not in pc: db.execute(f"ALTER TABLE parcels ADD COLUMN {col_} {typ_}")
        tcols = [r["name"] for r in db.execute("PRAGMA table_info(tickets)").fetchall()]
        if "serial" not in tcols: db.execute("ALTER TABLE tickets ADD COLUMN serial INTEGER")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_serial ON tickets(serial) WHERE serial IS NOT NULL")
        _n = (db.execute("SELECT COALESCE(MAX(serial),0)+1 n FROM tickets").fetchone()["n"])
        for _r in db.execute("SELECT id FROM tickets WHERE serial IS NULL AND status NOT IN ('held','expired') ORDER BY id").fetchall():
            db.execute("UPDATE tickets SET serial=? WHERE id=?", (_n, _r["id"])); _n += 1
        db.execute("INSERT OR IGNORE INTO settings(k,v) VALUES ('serial_next','1')")
        db.execute("UPDATE settings SET v=? WHERE k='serial_next' AND CAST(v AS INTEGER)<?", (str(_n), _n))
        if "amenities" not in buscols: db.execute("ALTER TABLE buses ADD COLUMN amenities TEXT DEFAULT ''")
        if "link_kind" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN link_kind TEXT")
        if "drop_name" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN drop_name TEXT")
        if "drop_id" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN drop_id INTEGER")
        if "promo_id" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN promo_id INTEGER")
        if "discount" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN discount REAL DEFAULT 0")
        if "pickup_time" not in bcols: db.execute("ALTER TABLE bookings ADD COLUMN pickup_time TEXT")
        for k, v in DEFAULTS.items():
            db.execute("INSERT OR IGNORE INTO settings(k,v) VALUES (?,?)", (k, v))
        db.execute("UPDATE settings SET v='Culture of Continuous Improvement' WHERE k='motto' AND v='Culture of Continuous Development'")
        if not db.execute("SELECT 1 FROM settings WHERE k='api_token' AND v<>''").fetchone():
            db.execute("UPDATE settings SET v=? WHERE k='api_token'", (secrets.token_urlsafe(24),))
        db.commit()

def q(sql, a=()): return get_db().execute(sql, a).fetchall()
def q1(sql, a=()): return get_db().execute(sql, a).fetchone()
def ex(sql, a=()):
    cur = get_db().execute(sql, a); return cur.lastrowid
def commit(): get_db().commit()
# Tingg pay codes per destination (from the route billboards); an admin can change them on the Routes page
# Approximate town-centre positions for the usual stations, used to suggest the closest station. Check and correct on the Route stations page.
COORDS = {"chibombo": (-14.66, 28.07), "kabwe": (-14.4469, 28.4464), "kapiri mposhi": (-13.97, 28.67), "ndola": (-12.9587, 28.6366), "kitwe": (-12.8024, 28.2132),
          "chongwe": (-15.33, 28.683), "serenje": (-13.2333, 30.2333), "mpika": (-11.8333, 31.45), "chinsali": (-10.55, 32.0667), "isoka": (-10.1667, 32.6333),
          "nakonde": (-9.3333, 32.7667), "kasama": (-10.2129, 31.1808), "mbala": (-8.8333, 31.3667), "mpulungu": (-8.7667, 31.1167), "kafue": (-15.7667, 28.1833),
          "mazabuka": (-15.8556, 27.7519), "monze": (-16.2833, 27.4833), "choma": (-16.8067, 26.9833), "kalomo": (-17.0333, 26.4833), "livingstone": (-17.8419, 25.8544),
          "chipata": (-13.6333, 32.65), "katete": (-14.0833, 32.05), "petauke": (-14.25, 31.3333), "nyimba": (-14.55, 30.8167)}
TINGG_CODES = {"kitwe": "15528", "chipata": "16840", "nakonde": "18603", "mpulungu": "18602"}

def cfg(k, d=""):
    r = q1("SELECT v FROM settings WHERE k=?", (k,)); return r["v"] if r else d
def setcfg(k, v): ex("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
