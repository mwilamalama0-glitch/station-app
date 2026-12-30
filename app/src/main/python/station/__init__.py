import json, os, re, hashlib, secrets, io, csv, functools, hmac, time, threading
from urllib.parse import unquote
from datetime import datetime, timedelta, date
from flask import Flask, request, session, redirect, url_for, render_template, flash, abort, jsonify, Response, g, send_file
from werkzeug.security import generate_password_hash, check_password_hash
import segno
from . import db as D
from .db import q, q1, ex, commit, cfg, setcfg
from . import core as C, gateway as G, chatbot as CB, tts as TTS

from . import i18n as I18N
PICS = ("home", "results", "seats", "pay", "ticket", "find", "parcel", "lineup", "track", "login", "promos")
PICNAME = {"home": "Home page", "results": "Search results", "seats": "Choosing seats", "pay": "Payment", "ticket": "Ticket", "find": "Find my ticket", "parcel": "Parcels", "lineup": "Buses loading", "track": "Where is my bus", "login": "Staff sign in", "promos": "Special offers"}
PAGEPIC = {"trip": ("seats", "Choose your seat", "Tap a seat on the bus map."), "connect": ("seats", "Choose your seats", "Two buses, one booking."), "return_pick": ("seats", "Choose your return bus", "Going and coming back."), "return_book": ("seats", "Choose your seats", "Going and coming back."),
           "pay": ("pay", "Pay for your trip", "Approve the payment on your phone."), "ticket": ("ticket", "Ticket details", "Show the QR code at the bus door."), "find": ("find", "Find my ticket", "Use your booking number and phone."),
           "ticket_change": ("find", "Change your travel date", "Pick another bus on the same route."), "parcel_track": ("parcel", "Track a parcel", "Type your tracking number."), "lineup_board": ("lineup", "Buses loading now", "Updated every 30 seconds."),
           "track": ("track", "Where is my bus?", "See your bus on the map."), "login": ("login", "Sign in", "Passengers and staff, one door."), "promos_page": ("promos", "Special offers", "Save on your next trip.")}
PHOTO_SLIDES = {"family"}
# every page starts on its own picture, then fades through a different set
SLIDES = {"home": ["family"],
          "results": ["family"],
          "seats": ["coach", "bus_dawn", "t_seats", "bus_night"],
          "pay": ["pay_city", "ticket", "t_pay", "bus_night"],
          "ticket": ["family", "ticket", "bus_green", "bus_night"],
          "find": ["t_find", "bus_dawn", "city", "bus_night"],
          "parcel": ["parcel_van", "t_parcel", "bus_green", "lineup"],
          "lineup": ["lineup", "station", "bus_dawn", "city"],
          "track": ["track", "track_b", "bus_night", "city"],
          "login": ["t_login", "bus_night", "station"],
          "promos": ["promo", "city", "ticket", "bus_green"]}
AMEN = {'wifi': 'Wi-Fi', 'charge': 'Phone charging', 'ac': 'Air conditioning', 'toilet': 'Toilet', 'recline': 'Reclining seats', 'tv': 'TV and music'}
VERSION = "1.99"
PRODUCTION = os.environ.get("STATION_ENV", "").lower() == "production"
_hits = {}; _hl = threading.Lock()
def _limited(key, n, secs):
    now = time.time()
    with _hl:
        L = [t for t in _hits.get(key, []) if now - t < secs]
        if len(L) >= n: _hits[key] = L; return True
        L.append(now); _hits[key] = L; return False

def create_app(path=None):
    app = Flask(__name__)
    base = path or os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    os.makedirs(os.path.join(base, "data"), exist_ok=True)
    app.config["DB_PATH"] = os.path.join(base, "data", "station.db")
    kf = os.path.join(base, "data", "secret.key")
    if not os.path.exists(kf): open(kf, "w").write(secrets.token_hex(32))
    app.secret_key = open(kf).read().strip()
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=1 << 20,
                      SESSION_COOKIE_SECURE=PRODUCTION, PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
    if os.environ.get("STATION_BEHIND_PROXY") == "1":
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    D.init(app)
    try:
        from . import seed_buses
        seed_buses.run(app.config["DB_PATH"])
        from . import seed_routes
        seed_routes.run(app.config["DB_PATH"])
        seed_routes.run_returns(app.config["DB_PATH"])
        from . import timetable
        timetable.ensure(app.config["DB_PATH"], force=True)
    except Exception:
        pass
    with app.app_context():
        if not q1("SELECT 1 FROM users"):
            first = os.environ.get("STATION_ADMIN_PASSWORD") or ""
            if not first and PRODUCTION:
                first = secrets.token_urlsafe(12); pf = os.path.join(base, "data", "first-admin-password.txt")
                with open(pf, "w") as fh: fh.write(f"username: admin\npassword: {first}\nChange it in Settings, then delete this file.\n")
                try: os.chmod(pf, 0o600)
                except OSError: pass
            ex("INSERT INTO users(username,pw,role,name) VALUES (?,?,?,?)", ("admin", generate_password_hash(first or "Admin@123"), "admin", "Administrator")); commit()
            if PRODUCTION and first and not os.environ.get("STATION_ADMIN_PASSWORD"): print("First run: admin password saved in data/first-admin-password.txt")

    @app.after_request
    def _hdrs(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff"); r.headers.setdefault("X-Frame-Options", "DENY")
        r.headers.setdefault("Referrer-Policy", "same-origin"); r.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=(self)")
        if PRODUCTION: r.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        if request.path.startswith(("/staff", "/login", "/pay", "/t/", "/track", "/drive")): r.headers["Cache-Control"] = "no-store"
        return r

    @app.after_request
    def _lang(r):
        try:
            if r.status_code == 200 and r.mimetype == "text/html" and not session.get("u") and not r.direct_passthrough:
                code = request.cookies.get("lang", "en")
                if code in I18N.IDX: r.set_data(I18N.translate(r.get_data(as_text=True), code))
        except Exception: pass
        return r

    @app.route("/lang/<code>")
    def set_lang(code):
        r = redirect(request.referrer or url_for("home")); r.set_cookie("lang", I18N.pick(code), max_age=31536000, samesite="Lax"); return r

    @app.before_request
    def _csrf():
        if request.method == "POST" and not request.path.startswith(("/pay/callback", "/api/", "/drive/")):
            tok = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
            if not tok or tok != session.get("csrf"):
                abort(400, "Session expired, please go back and try again.")

    def csrf():
        if "csrf" not in session: session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    _story = {"t": 0, "v": []}

    def story_towns():
        """Town names for the moving background scene: the busiest route, start to end."""
        if time.time() - _story["t"] < 120 and _story["v"]: return _story["v"]
        try:
            r = q1("SELECT r.id, r.origin, r.dest FROM routes r WHERE r.active=1 ORDER BY (SELECT COUNT(*) FROM pickups p WHERE p.route_id=r.id AND p.active=1) DESC, r.id LIMIT 1")
            if not r: return ["Lusaka", "Kabwe", "Kapiri Mposhi", "Kitwe"]
            mids = [x["name"] for x in q("SELECT name FROM pickups WHERE route_id=? AND active=1 ORDER BY COALESCE(offset_min,0), id", (r["id"],))
                    if x["name"] and x["name"].strip().lower() not in (r["origin"].lower(), r["dest"].lower()) and "another" not in x["name"].lower()]
            if len(mids) > 3: mids = [mids[int(i * (len(mids) - 1) / 2)] for i in range(3)]
            v = [r["origin"]] + mids + [r["dest"]]
        except Exception:
            v = ["Lusaka", "Kabwe", "Kapiri Mposhi", "Kitwe"]
        _story.update(t=time.time(), v=v); return v

    def voice_towns():
        try:
            return sorted({x[0] for x in q("SELECT origin FROM routes WHERE active=1")} | {x[0] for x in q("SELECT dest FROM routes WHERE active=1")})
        except Exception:
            return []

    @app.context_processor
    def _ctx():
        return dict(PICNAME=PICNAME, PAGEPIC=PAGEPIC, AMEN=AMEN, LANGS=I18N.LANGS, lang=request.cookies.get('lang','en'), tts_on=TTS.enabled, voice_towns=voice_towns, story_towns=story_towns, csrf_token=csrf, cfg=cfg, me=session.get("u"), role=session.get("role"), pax=({"name": session.get("pn"), "phone": session.get("pl")} if session.get("pp") else None), VERSION=VERSION, money=lambda x: f"{cfg('currency','K')}{(x or 0):,.2f}",
                    tingg_on=lambda: True, tingg_logo=os.path.exists(os.path.join(app.static_folder, "tingg-logo.png")),
                    dep_date=lambda s: datetime.strptime(s[:10], "%Y-%m-%d").strftime("%a %d %b %Y"),
                    dmy=lambda s: (datetime.strptime(s[:10], "%Y-%m-%d").strftime("%d/%m/%Y") + (" " + s[11:16] if len(s) > 10 else "")) if s else "")

    LIMITED = {"seller": {"sell", "ticket_print", "seat_view", "sell_connect", "sell_return_pick", "sell_return"}, "md": {"dash", "reports", "seat_view"}}
    ROLE_NOTE = {"seller": "sell tickets, see the seat plans and print tickets", "md": "the dashboard, reports and seat plans (view only)"}

    def staff(*roles):
        def deco(f):
            @functools.wraps(f)
            def w(*a, **k):
                if not session.get("u"): return redirect(url_for("login", next=request.path))
                rl = session.get("role")
                if rl in LIMITED:                                  # limited logins: a ticket seller only sells and prints; the MD only looks
                    if f.__name__ not in LIMITED[rl]:
                        flash("This login can only use: " + ROLE_NOTE[rl] + ".", "err")
                        return redirect(url_for("sell") if rl == "seller" else url_for("dash"))
                    return f(*a, **k)
                if roles and rl not in roles and rl != "admin": abort(403)
                return f(*a, **k)
            return w
        return deco

    def qr_svg(text, scale=4):
        buf = io.BytesIO(); segno.make(text, error="m").save(buf, kind="svg", scale=scale, border=1, dark="#000", xmldecl=False, svgns=True)
        svg = buf.getvalue().decode()
        m = re.search(r'width="(\d+)" height="(\d+)"', svg)
        if m: svg = svg.replace(m.group(0), f'viewBox="0 0 {m.group(1)} {m.group(2)}" width="{m.group(1)}" height="{m.group(2)}"', 1)
        return svg
    app.jinja_env.globals["qr"] = qr_svg
    app.jinja_env.globals["ob_on"] = C.overbook_on
    app.jinja_env.filters["seatname"] = C.seatname
    app.jinja_env.filters["sn"] = lambda n: ((cfg("serial_prefix") or "PT").strip().upper() + "-" + "%06d" % int(n)) if n else ""

    # ====================================================== PUBLIC
    @app.route("/")
    def home():
        C.expire_holds()
        try:
            from . import timetable
            timetable.ensure(app.config["DB_PATH"])
        except Exception:
            pass
        places = {}
        for r in q("SELECT origin, dest FROM routes WHERE active=1"):
            for n in (r["origin"], r["dest"]): places.setdefault(n.strip().lower(), n.strip())
        for r in q("SELECT DISTINCT p.name FROM pickups p JOIN routes r ON r.id=p.route_id WHERE p.active=1 AND r.active=1 AND COALESCE(p.fare,0)>0"):
            places.setdefault(r["name"].strip().lower(), r["name"].strip())
        dests = sorted(places.values()); origins = sorted(places.values(), key=lambda n: (n.lower() != "lusaka", n))
        o, d, day = request.args.get("from", ""), request.args.get("to", ""), request.args.get("date", "")
        via = request.args.get("via", "")
        if via not in ("direct", "connect", "return"): via = ""
        rdate = request.args.get("rdate", "")
        trips = []
        if request.args and via != "connect":
            sql = """SELECT t.*, r.origin, r.dest, r.duration_min, b.reg, b.amenities, COALESCE(b.capacity,b.rows*b.cols) cap,
                     (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('held','valid','boarded')) used
                     FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id
                     WHERE t.status='open' AND t.online=1 AND t.dep_at>=? AND (?='' OR substr(t.dep_at,1,10)=?) ORDER BY t.dep_at LIMIT 400"""
            rows_ = q(sql, (datetime.now().strftime("%Y-%m-%d %H:%M"), day, day)); trips = []
            for r_ in rows_:
                x = dict(r_)
                leg = C.find_leg(C.route_seq(x), o, d)
                if not leg: continue
                x["board"], x["alight"], x["leg_fare"] = leg[0][0], leg[1][0], leg[2]; x["bkey"], x["akey"] = leg[0][2], leg[1][2]
                x["part"] = x["bkey"] != "station" or x["akey"] != "end"
                x["stops"] = [p_["name"] for p_ in C.pickup_choices(x["route_id"], x["dep_at"])]
                try:
                    dep_ = datetime.strptime(x["dep_at"][:16], "%Y-%m-%d %H:%M"); mins = int(x["duration_min"] or 0)
                    if mins > 0 and not x["part"]:
                        arr_ = dep_ + timedelta(minutes=mins); x["arr"] = arr_.strftime("%H:%M"); x["next_day"] = (arr_.date() - dep_.date()).days
                        x["dur"] = (f"{mins // 60} h {mins % 60:02d} min" if mins % 60 else f"{mins // 60} h")
                except Exception: pass
                trips.append(x)
                if len(trips) >= 60: break
        alt_ = []
        if request.args and not trips and o and d and via != "connect":
            try:
                seen_ = []
                for r_ in q(sql, (datetime.now().strftime("%Y-%m-%d %H:%M"), "", "")):
                    x = dict(r_)
                    if C.find_leg(C.route_seq(x), o, d):
                        dd_ = x["dep_at"][:10]
                        if dd_ not in seen_ and dd_ != day: seen_.append(dd_)
                    if len(seen_) >= 5: break
                alt_ = [(s_, datetime.strptime(s_, "%Y-%m-%d").strftime("%a %d %b")) for s_ in seen_]
            except Exception: alt_ = []
        slots_ = sorted({x["dep_at"][11:16] for x in trips})
        conns = C.find_connections(o, d, day) if (o and d and via not in ("direct", "return") and (via == "connect" or not trips)) else []
        now_ = datetime.now().strftime("%Y-%m-%d %H:%M")
        st_ = q1("""SELECT COUNT(*) n, COALESCE(SUM(COALESCE(b.capacity,b.rows*b.cols)-(SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('held','valid','boarded'))),0) seats
                    FROM trips t JOIN buses b ON b.id=t.bus_id WHERE t.status='open' AND t.online=1 AND t.dep_at>=? AND substr(t.dep_at,1,10)=?""", (now_, date.today().isoformat()))
        nxt_ = q1("""SELECT t.dep_at, r.origin, r.dest FROM trips t JOIN routes r ON r.id=t.route_id WHERE t.status='open' AND t.online=1 AND t.dep_at>=? ORDER BY t.dep_at LIMIT 1""", (now_,))
        hr_ = datetime.now().hour; greet_ = "Good morning" if hr_ < 12 else ("Good afternoon" if hr_ < 17 else "Good evening")
        return render_template("home.html", slots=slots_, stat=st_, nxt=nxt_, greet=greet_, via=via, rdate=rdate, conns=conns, origins=origins, dests=dests, trips=trips, o=o, d=d, day=day, today=date.today().isoformat(), alt_days=alt_, searched=bool(request.args))

    @app.route("/trip/<int:tid>")
    def trip(tid):
        t = C.trip_info(tid) or abort(404)
        tk_ = C.taken_seats(tid)
        return render_template("trip.html", pre_b=request.args.get("b", ""), pre_a=request.args.get("a", ""), legs=C.leg_points(t), pks=C.pickup_choices(t["route_id"], t["dep_at"]), t=t, seats=C.seat_labels(t), taken=tk_, free=C.free_seats(t, tk_), err=C.sellable(t, True), maxs=int(cfg("max_seats", "6")))

    @app.route("/manifest.webmanifest")
    def webmanifest():
        nm = cfg("company", "Power Tools Logistics")
        d = {"name": nm + " Station", "short_name": "Station", "description": "Buses, seats and tickets", "start_url": "/staff/" if session.get("u") else "/", "scope": "/",
             "display": "standalone", "orientation": "portrait", "background_color": "#111111", "theme_color": "#111111",
             "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
                       {"src": "/static/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
        return Response(json.dumps(d), mimetype="application/manifest+json", headers={"Cache-Control": "no-cache"})

    @app.route("/sw.js")
    def service_worker():
        return Response(open(os.path.join(app.root_path, "static", "sw.js"), encoding="utf-8").read(), mimetype="application/javascript", headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

    @app.route("/offline")
    def offline():
        return render_template("msg.html", title="No signal", msg="Your phone has no internet right now. Tickets already saved on your phone still work. Try again when you have signal.")

    def _conn_ctx(a, b, la, lb, o, d, hub, counter):
        disc = float(cfg("through_discount", "10") or 0); f1, f2 = la[2], lb[2]; tot = round((f1 + f2) * (100 - disc) / 100)
        ka, kb = C.taken_seats(a["id"]), C.taken_seats(b["id"])
        gap = int((datetime.strptime(b["dep_at"][:16], "%Y-%m-%d %H:%M") - C._reach(a, la[1][1])).total_seconds() / 60)
        return dict(a=a, b=b, la=la, lb=lb, o=o, d=d, hub=hub, disc=disc, f1=f1, f2=f2, tot=tot, gap=gap, arr=C._reach(a, la[1][1]).strftime("%H:%M"),
                    seats_a=C.seat_labels(a), seats_b=C.seat_labels(b), taken_a=ka, taken_b=kb, maxs=int(cfg("max_seats", "6")), counter=counter,
                    err=C.sellable(a, not counter) or C.sellable(b, not counter), fa=C.free_seats(a, ka), fb=C.free_seats(b, kb))

    @app.route("/staff/connect/<int:ta>/<int:tb>", methods=["GET", "POST"])
    @staff("cashier")
    def sell_connect(ta, tb):
        C.expire_holds()
        o, d, hub = request.values.get("from", ""), request.values.get("to", ""), request.values.get("hub", "")
        a, b = C.trip_info(ta) or abort(404), C.trip_info(tb) or abort(404)
        la, lb = C.find_leg(C.route_seq(a), o, hub), C.find_leg(C.route_seq(b), hub, d)
        if not la or not lb: flash("Those two buses do not make this journey.", "err"); return redirect(url_for("sell"))
        if request.method == "POST":
            method = request.form.get("method", "cash")
            if method not in ("tingg", "cash"): method = "tingg"
            if method == "cash" and cfg("counter_cash") == "0": method = "tingg"
            b1, err = C.create_connection(ta, tb, o, d, hub, request.form.getlist("seat1"), request.form.getlist("seat2"), request.form.getlist("pax"), request.form.get("name", ""), request.form.get("phone", "") or "0970000000", "counter", session["u"])
            if err: flash(err, "err"); return redirect(url_for("sell_connect", ta=ta, tb=tb, **{"from": o, "to": d, "hub": hub}))
            ex("INSERT INTO payments(booking_id,provider,method,phone,amount,status,created_at) VALUES (?,?,?,?,?,?,?)", (b1["id"], "counter", method, b1["phone"], b1["total"], "pending", C.NOW()))
            C.confirm_booking(b1["id"], method); C.audit(session["u"], f"counter connecting sale {b1['ref']} K{b1['total']:.2f} {method}")
            return redirect(url_for("ticket_print", ref=b1["ref"]))
        return render_template("connect.html", **_conn_ctx(a, b, la, lb, o, d, hub, True))

    @app.route("/connect/<int:ta>/<int:tb>", methods=["GET", "POST"])
    def connect(ta, tb):
        o, d, hub = request.values.get("from", ""), request.values.get("to", ""), request.values.get("hub", "")
        a, b = C.trip_info(ta) or abort(404), C.trip_info(tb) or abort(404)
        la, lb = C.find_leg(C.route_seq(a), o, hub), C.find_leg(C.route_seq(b), hub, d)
        if not la or not lb: flash("Those two buses do not make this journey. Please search again.", "err"); return redirect(url_for("home"))
        if request.method == "POST":
            if _limited("book:" + (request.remote_addr or "?"), 8, 600):
                flash("Too many booking attempts from this device. Please wait a few minutes.", "err"); return redirect(request.url)
            bk_, err = C.create_connection(ta, tb, o, d, hub, request.form.getlist("seat1"), request.form.getlist("seat2"), request.form.getlist("pax"), request.form.get("name", ""), request.form.get("phone", ""), "online")
            if err: flash(err, "err"); return redirect(url_for("connect", ta=ta, tb=tb, **{"from": o, "to": d, "hub": hub}))
            return redirect(url_for("pay", ref=bk_["ref"]))
        return render_template("connect.html", **_conn_ctx(a, b, la, lb, o, d, hub, False))

    def _ret_trips(a, o, d, rdate, counter):
        la = C.find_leg(C.route_seq(a), o, d); out = []
        if not la: return None, out
        try: arr = C._reach(a, la[1][1]).strftime("%Y-%m-%d %H:%M")
        except Exception: arr = a["dep_at"]
        rows = q("""SELECT t.*, r.origin, r.dest, r.duration_min, b.reg, b.amenities, COALESCE(b.capacity,b.rows*b.cols) cap,
                 (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('held','valid','boarded')) used
                 FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id
                 WHERE t.status='open' AND (t.online=1 OR ?=1) AND t.dep_at>? AND (?='' OR substr(t.dep_at,1,10)=?) ORDER BY t.dep_at LIMIT 400""", (1 if counter else 0, max(a["dep_at"], arr), rdate, rdate))
        for r_ in rows:
            x = dict(r_); lb = C.find_leg(C.route_seq(x), d, o)
            if not lb: continue
            x["lb"] = lb; out.append(x)
            if len(out) >= 40: break
        return la, out

    def _ret_ctx(a, b, la, lb, o, d, counter):
        disc = float(cfg("return_discount", "5") or 0); f1, f2 = la[2], lb[2]; tot = round((f1 + f2) * (100 - disc) / 100)
        ka, kb = C.taken_seats(a["id"]), C.taken_seats(b["id"])
        return dict(a=a, b=b, la=la, lb=lb, o=o, d=d, disc=disc, f1=f1, f2=f2, tot=tot, seats_a=C.seat_labels(a), seats_b=C.seat_labels(b), taken_a=ka, taken_b=kb,
                    maxs=int(cfg("max_seats", "6")), counter=counter, err=C.sellable(a, not counter) or C.sellable(b, not counter), fa=C.free_seats(a, ka), fb=C.free_seats(b, kb))

    def _return_pick(ta, counter):
        C.expire_holds()
        o, d, rdate = request.args.get("from", ""), request.args.get("to", ""), request.args.get("rdate", "")
        a = C.trip_info(ta) or abort(404)
        la, rows = _ret_trips(a, o, d, rdate, counter)
        if not la: flash("That bus does not make this journey.", "err"); return redirect(url_for("sell" if counter else "home"))
        return render_template("return_pick.html", a=a, la=la, rows=rows, o=o, d=d, rdate=rdate, counter=counter, disc=float(cfg("return_discount", "5") or 0))

    @app.route("/staff/return/<int:ta>")
    @staff("cashier")
    def sell_return_pick(ta): return _return_pick(ta, True)

    @app.route("/return/<int:ta>")
    def return_pick(ta): return _return_pick(ta, False)

    def _return_book(ta, tb, counter):
        C.expire_holds()
        o, d = request.values.get("from", ""), request.values.get("to", "")
        a, b = C.trip_info(ta) or abort(404), C.trip_info(tb) or abort(404)
        la, lb = C.find_leg(C.route_seq(a), o, d), C.find_leg(C.route_seq(b), d, o)
        if not la or not lb: flash("Those two buses do not make this return journey.", "err"); return redirect(url_for("sell" if counter else "home"))
        if request.method == "POST":
            if not counter and _limited("book:" + (request.remote_addr or "?"), 8, 600):
                flash("Too many booking attempts from this device. Please wait a few minutes.", "err"); return redirect(request.url)
            b1, err = C.create_return(ta, tb, o, d, request.form.getlist("seat1"), request.form.getlist("seat2"), request.form.getlist("pax"), request.form.get("name", ""),
                                      (request.form.get("phone", "") or "0970000000") if counter else request.form.get("phone", ""), "counter" if counter else "online", session["u"] if counter else "")
            if err: flash(err, "err"); return redirect(url_for("sell_return" if counter else "return_book", ta=ta, tb=tb, **{"from": o, "to": d}))
            if not counter: return redirect(url_for("pay", ref=b1["ref"]))
            method = request.form.get("method", "cash")
            if method not in ("tingg", "cash"): method = "tingg"
            if method == "cash" and cfg("counter_cash") == "0": method = "tingg"
            ex("INSERT INTO payments(booking_id,provider,method,phone,amount,status,created_at) VALUES (?,?,?,?,?,?,?)", (b1["id"], "counter", method, b1["phone"], b1["total"], "pending", C.NOW()))
            C.confirm_booking(b1["id"], method); C.audit(session["u"], f"counter return sale {b1['ref']} K{b1['total']:.2f} {method}")
            return redirect(url_for("ticket_print", ref=b1["ref"]))
        return render_template("return.html", **_ret_ctx(a, b, la, lb, o, d, counter))

    @app.route("/staff/return/<int:ta>/<int:tb>", methods=["GET", "POST"])
    @staff("cashier")
    def sell_return(ta, tb): return _return_book(ta, tb, True)

    @app.route("/return/<int:ta>/<int:tb>", methods=["GET", "POST"])
    def return_book(ta, tb): return _return_book(ta, tb, False)

    @app.route("/book/<int:tid>", methods=["POST"])
    def book(tid):
        if _limited("book:" + (request.remote_addr or "?"), 8, 600):
            flash("Too many booking attempts from this device. Please wait a few minutes.", "err"); return redirect(url_for("trip", tid=tid))
        b, err = C.create_booking(tid, request.form.getlist("seat"), request.form.getlist("pax"), request.form.get("name", ""), request.form.get("phone", ""), "online", pickup_id=request.form.get("pickup"), pickup_text=request.form.get("pickup_text", ""), drop_id=request.form.get("drop"), promo_code=request.form.get("promo", ""))
        if err: flash(err, "err"); return redirect(url_for("trip", tid=tid))
        return redirect(url_for("pay", ref=b["ref"]))

    def bk(ref): return q1("SELECT * FROM bookings WHERE ref=?", (ref.upper(),)) or abort(404)

    @app.route("/pay/<ref>", methods=["GET", "POST"])
    def pay(ref):
        b = bk(ref); C.expire_holds(); b = bk(ref)
        if b["status"] == "paid": return redirect(url_for("ticket", ref=ref, paid=1))
        online_ok = not (PRODUCTION and cfg("gateway") == "test" and cfg("demo_payments") != "1")
        later_on = cfg("pay_later", "1") == "1"
        if not online_ok and not later_on: return render_template("msg.html", title="Online payment is not open yet", msg="Please pay at the station counter. Your seats are held for a short time."), 503
        t = C.trip_info(b["trip_id"]); tks = q("SELECT * FROM tickets WHERE booking_id=?", (b["id"],))
        if b["status"] != "held": return render_template("pay.html", b=b, t=t, tks=tks, methods=[], pending=None, expired=True, later_on=False, online_ok=False)
        if request.method == "POST" and request.form.get("method") == "later":
            e = C.reserve_pay_later(b) if not b["pay_later"] else None
            flash(e or "Seats reserved. Pay at the station before the time shown below.", "err" if e else "ok"); return redirect(url_for("pay", ref=ref))
        if request.method == "POST":
            if not online_ok: abort(403)
            method = request.form.get("method", ""); phone = C.norm_phone(request.form.get("phone", "")) or b["phone"]
            if method not in [m[0] for m in G.methods()]: flash("Choose a payment method.", "err"); return redirect(url_for("pay", ref=ref))
            res = G.start(b, method, phone)
            if not res["ok"]: flash(res["message"], "err"); return redirect(url_for("pay", ref=ref))
            ex("UPDATE payments SET status='failed', note='replaced' WHERE booking_id=? AND status='pending'", (b["id"],))
            ex("INSERT INTO payments(booking_id,provider,method,phone,amount,status,ext_ref,created_at) VALUES (?,?,?,?,?,?,?,?)", (b["id"], res["provider"], method, phone, b["total"], "pending", res["ext_ref"], C.NOW()))
            commit()
            if res.get("mode") == "redirect": return redirect(res["url"])
            flash(res["message"], "ok"); return redirect(url_for("pay", ref=ref))
        pending = q1("SELECT * FROM payments WHERE booking_id=? AND status='pending' ORDER BY id DESC", (b["id"],))
        return render_template("pay.html", b=b, t=t, tks=tks, methods=G.methods() if online_ok else [], pending=pending, expired=False, net=C.network_of(b["phone"]), later_on=later_on and not b["pay_later"], online_ok=online_ok)

    def _begin(b, phone):
        """Start a Tingg payment for this booking and record it as pending."""
        res = G.start(b, "tingg", phone)
        if res["ok"]:
            ex("UPDATE payments SET status='failed', note='replaced' WHERE booking_id=? AND status='pending'", (b["id"],))
            ex("INSERT INTO payments(booking_id,provider,method,phone,amount,status,ext_ref,created_at) VALUES (?,?,?,?,?,?,?,?)", (b["id"], res["provider"], "tingg", phone, b["total"], "pending", res["ext_ref"], C.NOW()))
            commit()
        return res

    @app.route("/pay/<ref>/go")
    def pay_go(ref):
        """One-tap link: sends the Tingg prompt for the exact amount to the number on the booking. The customer only enters the PIN."""
        b = bk(ref); C.expire_holds(); b = bk(ref)
        if b["status"] == "paid": return redirect(url_for("ticket", ref=ref, paid=1))
        if b["status"] != "held": return redirect(url_for("pay", ref=ref))
        if PRODUCTION and cfg("gateway") == "test" and cfg("demo_payments") != "1": return redirect(url_for("pay", ref=ref))
        last = q1("SELECT created_at FROM payments WHERE booking_id=? AND status='pending' ORDER BY id DESC", (b["id"],))
        if last and (datetime.now() - datetime.strptime(last["created_at"][:19], "%Y-%m-%d %H:%M:%S")).total_seconds() < 60:
            flash("A payment prompt was just sent to the phone on this booking. Enter your PIN to pay.", "ok"); return redirect(url_for("pay", ref=ref))
        if _limited("go:" + (request.remote_addr or "?"), 10, 600):
            flash("Too many attempts. Please wait a few minutes.", "err"); return redirect(url_for("pay", ref=ref))
        res = _begin(b, b["phone"])
        if not res["ok"]: flash(res["message"], "err"); return redirect(url_for("pay", ref=ref))
        if res.get("mode") == "redirect": return redirect(res["url"])
        flash(res["message"], "ok"); return redirect(url_for("pay", ref=ref))

    @app.route("/pay/<ref>/status")
    def pay_status(ref):
        b = bk(ref); C.expire_holds(); b = bk(ref)
        p = q1("SELECT * FROM payments WHERE booking_id=? AND status='pending' ORDER BY id DESC", (b["id"],))
        if p and p["provider"] != "test":
            s = G.check(p)
            if s == "success": C.confirm_booking(b["id"], p["method"], p["ext_ref"]); b = bk(ref)
            elif s == "failed": ex("UPDATE payments SET status='failed' WHERE id=?", (p["id"],)); commit()
        return jsonify(status=b["status"])

    @app.route("/pay/<ref>/sim", methods=["POST"])
    def pay_sim(ref):          # TEST MODE ONLY: stands in for the phone approval
        if cfg("gateway") != "test" or (PRODUCTION and cfg("demo_payments") != "1"): abort(404)
        b = bk(ref); p = q1("SELECT * FROM payments WHERE booking_id=? AND status='pending' ORDER BY id DESC", (b["id"],))
        if not p: flash("Start a payment first.", "err"); return redirect(url_for("pay", ref=ref))
        if request.form.get("act") == "approve": C.confirm_booking(b["id"], p["method"], p["ext_ref"])
        else: ex("UPDATE payments SET status='failed', note='declined' WHERE id=?", (p["id"],)); commit(); flash("Payment declined. You can try again before the seats are released.", "err")
        return redirect(url_for("pay", ref=ref))

    @app.route("/pay/<ref>/cancel", methods=["POST"])
    def pay_cancel(ref):
        b = bk(ref); C.cancel_hold(b["id"]); flash("Booking cancelled, seats released.", "ok"); return redirect(url_for("trip", tid=b["trip_id"]))

    @app.route("/pay/callback/tingg", methods=["POST", "GET"])
    def cb_tingg():
        """Tingg's payment notification. We never trust it alone: the payment is confirmed with Tingg's query API."""
        key = request.headers.get("X-Callback-Key") or request.args.get("k") or ""
        if not cfg("api_token") or not hmac.compare_digest(key, cfg("api_token")): abort(403)
        j = request.get_json(silent=True) or request.values
        ref = str(j.get("merchant_transaction_id") or j.get("merchantTransactionID") or "").upper()
        cid = j.get("checkout_request_id") or j.get("checkoutRequestID") or ""
        def reply(code, text): return jsonify(status_code=code, checkout_request_id=cid, merchant_transaction_id=ref, status_description=text, receipt_number=ref)
        b = q1("SELECT * FROM bookings WHERE ref=?", (ref,))
        if not b: return reply(180, "Unknown booking")
        try: code = int(j.get("request_status_code") or j.get("requestStatusCode") or 0)
        except Exception: code = 0
        if code != 178: return reply(183, "Notification received")
        if b["status"] == "paid": return reply(183, "Already confirmed")
        vcode, amt = G.tingg_query(ref)
        if vcode == 178 and amt + 0.005 >= b["total"]:
            C.confirm_booking(b["id"], "tingg", str(cid)); C.audit("tingg", f"payment confirmed {ref} K{amt:.2f}"); commit()
            return reply(183, "Payment accepted")
        C.audit("tingg", f"payment NOT confirmed {ref}: notified 178, query says {vcode} paid {amt}"); commit()
        return reply(188, "Received, awaiting confirmation")

    def _linked(b):
        """The other bus of a connecting journey, as [(booking, trip, tickets)]."""
        o = q1("SELECT * FROM bookings WHERE link_to=?", (b["id"],)) if not b["link_to"] else q1("SELECT * FROM bookings WHERE id=?", (b["link_to"],))
        if not o or o["status"] not in ("paid", "refunded"): return []
        return [(o, C.trip_info(o["trip_id"]), q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('valid','boarded','refunded','cancelled') ORDER BY seat", (o["id"],)))]

    def _trip_choices(t, n, counter, min_dep=None, limit=60):
        """Open trips on the same route as t with at least n free seats."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M"); lo = max(now, min_dep or now)
        rows = q("""SELECT t2.*, bs.reg, COALESCE(bs.capacity,bs.rows*bs.cols) cap,
                 (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t2.id AND k.status IN ('held','valid','boarded')) used
                 FROM trips t2 JOIN buses bs ON bs.id=t2.bus_id WHERE t2.route_id=? AND t2.id<>? AND t2.status='open' AND (t2.online=1 OR ?=1) AND t2.dep_at>=? ORDER BY t2.dep_at LIMIT ?""",
                 (t["route_id"], t["id"], 1 if counter else 0, lo, limit))
        return [dict(r_, left=r_["cap"] - r_["used"]) for r_ in rows if r_["cap"] - r_["used"] >= n]

    @app.route("/staff/reschedule/<int:bid>", methods=["GET", "POST"])
    @staff("cashier", "operations")
    def reschedule(bid):
        C.expire_holds()
        b = q1("SELECT * FROM bookings WHERE id=?", (bid,)) or abort(404)
        t = C.trip_info(b["trip_id"]); tks = q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('held','valid','boarded') ORDER BY id", (bid,))
        back = request.values.get("back") or url_for("bookings", s=b["ref"])
        if not back.startswith("/"): back = url_for("bookings", s=b["ref"])
        departed = t["dep_at"] < datetime.now().strftime("%Y-%m-%d %H:%M")
        fee_def = float(cfg("missed_fee", "0") or 0) if departed else float(cfg("resched_fee", "0") or 0)
        if request.method == "POST":
            try: fee = max(0.0, float(request.form.get("fee") or 0))
            except ValueError: fee = 0.0
            seats = [x for x in request.form.get("seats", "").replace(";", ",").split(",") if x.strip()]
            nb, err = C.move_booking(bid, request.form.get("target"), session["u"], "left behind" if departed else "staff", fee, seats or None, request.form.get("note", ""))
            if err: flash(err, "err"); return redirect(url_for("reschedule", bid=bid, back=back))
            C.send_ticket_sms(bid)
            flash(f"Moved to the new bus. New ticket SMS sent.{(' Fee taken: K%.2f.' % fee) if fee else ''}", "ok"); return redirect(back)
        return render_template("resched.html", b=b, t=t, tks=tks, departed=departed, fee=fee_def, back=back, choices=_trip_choices(t, len(tks), True),
                               moves=q("SELECT m.*, a.dep_at f_dep, c.dep_at t_dep FROM moves m LEFT JOIN trips a ON a.id=m.from_trip LEFT JOIN trips c ON c.id=m.to_trip WHERE m.booking_id=? ORDER BY m.id DESC", (bid,)))

    @app.route("/staff/left/<int:tid>", methods=["GET", "POST"])
    @staff("cashier", "operations")
    def left_behind(tid):
        t = C.trip_info(tid) or abort(404)
        if request.method == "POST":
            a = request.form.get("act"); bid = int(request.form.get("bid") or 0)
            if a == "noshow":
                for k in q("SELECT * FROM tickets WHERE booking_id=? AND trip_id=? AND status='valid'", (bid, tid)): ex("UPDATE tickets SET status='noshow' WHERE id=?", (k["id"],))
                C.audit(session["u"], f"no-show booking {bid} trip {tid}"); commit(); flash("Marked as no-show. The seats are free.", "ok")
            elif a == "sms":
                bb = q1("SELECT * FROM bookings WHERE id=?", (bid,))
                if bb: C.sms(bb["phone"], f"{cfg('company')}: you did not board the {t['origin']}-{t['dest']} bus of {t['dep_at']} (ticket {bb['ref']}). Please come to the station to move to the next bus.")
                flash("SMS sent.", "ok")
            elif a == "smsall":
                n = 0
                for bb in q("SELECT DISTINCT b.* FROM bookings b JOIN tickets k ON k.booking_id=b.id WHERE k.trip_id=? AND k.status='valid'", (tid,)):
                    C.sms(bb["phone"], f"{cfg('company')}: you did not board the {t['origin']}-{t['dest']} bus of {t['dep_at']} (ticket {bb['ref']}). Please come to the station to move to the next bus."); n += 1
                flash(f"SMS sent to {n} booking(s).", "ok")
            return redirect(url_for("left_behind", tid=tid))
        rows = q("""SELECT b.id bid, b.ref, b.name, b.phone, GROUP_CONCAT(k.seat) seats, COUNT(*) n FROM tickets k JOIN bookings b ON b.id=k.booking_id
                    WHERE k.trip_id=? AND k.status='valid' AND b.status='paid' GROUP BY b.id ORDER BY b.name""", (tid,))
        return render_template("left.html", t=t, rows=rows, departed=t["dep_at"] < datetime.now().strftime("%Y-%m-%d %H:%M"), fee=float(cfg("missed_fee", "0") or 0))

    def _self_ok(b):
        """Why a passenger cannot change the date alone, or '' when they can."""
        if cfg("resched_self", "1") != "1": return "Changing the date online is switched off. Please visit the station."
        if float(cfg("resched_fee", "0") or 0) > 0: return "A change fee applies. Please visit the station to change your date."
        if b["status"] != "paid": return "Only paid tickets can be changed."
        t = C.trip_info(b["trip_id"])
        if any(k["status"] == "boarded" for k in q("SELECT status FROM tickets WHERE booking_id=?", (b["id"],))): return "You have already boarded."
        lim = (datetime.now() + timedelta(hours=int(cfg("resched_cutoff_h", "3") or 0))).strftime("%Y-%m-%d %H:%M")
        if t["dep_at"] < lim: return f"Changes close {cfg('resched_cutoff_h', '3')} hours before departure. Please visit the station."
        if q1("SELECT COUNT(*) c FROM moves WHERE booking_id=? AND kind='self'", (b["id"],))["c"] >= int(cfg("resched_max", "2") or 2): return "You have already changed this ticket the most times allowed. Please visit the station."
        return ""

    @app.route("/t/<ref>/change", methods=["GET", "POST"])
    def ticket_change(ref):
        b = bk(ref); C.expire_holds()
        why = _self_ok(b); t = C.trip_info(b["trip_id"]); n = q1("SELECT COUNT(*) c FROM tickets WHERE booking_id=? AND status='valid'", (b["id"],))["c"]
        if why: return render_template("msg.html", title="Change travel date", msg=why), 200
        stage, phone, choices = "phone", "", []
        if request.method == "POST":
            if _limited("chg:" + (request.remote_addr or "?"), 10, 600): flash("Too many attempts. Please wait a few minutes.", "err"); return redirect(request.url)
            phone = C.norm_phone(request.form.get("phone", ""))
            if not phone or phone != C.norm_phone(b["phone"]): flash("That phone number does not match this ticket.", "err")
            elif request.form.get("target"):
                nb, err = C.move_booking(b["id"], request.form.get("target"), "", "self", 0, None, "changed by passenger", online=True)
                if err: flash(err, "err"); stage = "pick"
                else:
                    C.send_ticket_sms(b["id"]); flash("Your travel date is changed. A new ticket SMS has been sent.", "ok"); return redirect(url_for("ticket", ref=ref))
            else: stage = "pick"
            if stage == "pick": choices = _trip_choices(t, n, False, (datetime.now() + timedelta(hours=int(cfg("resched_cutoff_h", "3") or 0))).strftime("%Y-%m-%d %H:%M"))
        return render_template("change.html", b=b, t=t, n=n, stage=stage, phone=request.form.get("phone", ""), choices=choices)

    @app.route("/t/<ref>")
    def ticket(ref):
        b = bk(ref)
        if b["status"] not in ("paid", "refunded"): return redirect(url_for("pay", ref=ref))
        return render_template("ticket.html", can_change=(not _self_ok(b)), others=_linked(b), b=b, t=C.trip_info(b["trip_id"]), tks=q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('valid','boarded','refunded','cancelled') ORDER BY seat", (b["id"],)), live=b["status"] == "paid", demo=bool(q1("SELECT 1 FROM payments WHERE booking_id=? AND provider='test'", (b["id"],))), motto=cfg("motto"))

    @app.route("/t/<ref>.pdf")
    def ticket_pdf(ref):
        b = bk(ref)
        if b["status"] != "paid": return redirect(url_for("ticket", ref=ref))
        t = C.trip_info(b["trip_id"]); tks = q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('valid','boarded') ORDER BY seat", (b["id"],))
        from .ticketpdf import make_ticket_pdf
        money = lambda x: f"{cfg('currency','K')}{(x or 0):,.2f}"
        d = datetime.strptime(t["dep_at"][:10], "%Y-%m-%d").strftime("%a %d %b %Y")
        pdf = make_ticket_pdf(cfg("company"), cfg("station"), b, t, tks, d, t["dep_at"][11:16], money, prefix=(cfg("serial_prefix") or "PT"), demo=bool(q1("SELECT 1 FROM payments WHERE booking_id=? AND provider='test'", (b["id"],))))
        return Response(pdf, mimetype="application/pdf", headers={"Content-Disposition": f"attachment; filename=ticket-{b['ref']}.pdf"})

    @app.route("/t/<ref>.ics")
    def ticket_ics(ref):
        b = bk(ref)
        if b["status"] != "paid": return redirect(url_for("ticket", ref=ref))
        t = C.trip_info(b["trip_id"]); st = datetime.strptime(t["dep_at"][:16], "%Y-%m-%d %H:%M"); en = st + timedelta(minutes=int(t["duration_min"] or 60))
        f = lambda d: d.strftime("%Y%m%dT%H%M%S")
        seats = ", ".join(C.seatname(r["seat"]) for r in q("SELECT seat FROM tickets WHERE booking_id=? AND status IN ('valid','boarded') ORDER BY seat", (b["id"],)))
        ics = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Station//Ticket//EN\r\nBEGIN:VEVENT\r\n" f"UID:{b['ref']}@station\r\nDTSTAMP:{f(datetime.now())}\r\nDTSTART:{f(st)}\r\nDTEND:{f(en)}\r\n"
               f"SUMMARY:Bus {t['origin']} to {t['dest']} (seat {seats})\r\nDESCRIPTION:Booking {b['ref']}. Arrive 30 minutes early. Ticket: {cfg('public_url').rstrip('/')}/t/{b['ref']}\r\n"
               "BEGIN:VALARM\r\nTRIGGER:-PT2H\r\nACTION:DISPLAY\r\nDESCRIPTION:Bus leaves in 2 hours\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        return Response(ics, mimetype="text/calendar", headers={"Content-Disposition": f"attachment; filename=trip-{b['ref']}.ics"})

    @app.route("/find", methods=["GET", "POST"])
    def find():
        if request.method == "POST":
            b = q1("SELECT * FROM bookings WHERE ref=? AND phone=?", (request.form.get("ref", "").strip().upper(), C.norm_phone(request.form.get("phone", ""))))
            if b: return redirect(url_for("ticket", ref=b["ref"]))
            flash("No booking found with that reference and phone number.", "err")
        return render_template("find.html")

    @app.route("/qr/<code>.svg")
    def qr(code):
        return Response(qr_svg(code.upper(), 6), mimetype="image/svg+xml")

    # ====================================================== STAFF
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            name, ip = request.form.get("u", "").strip().lower()[:60], request.remote_addr or "?"
            since = (datetime.now() - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
            if q1("SELECT COUNT(*) c FROM login_fails WHERE (who=? OR ip=?) AND at>=?", (name, ip, since))["c"] >= 5:
                flash("Too many wrong attempts. Wait 15 minutes and try again.", "err"); return render_template("login.html"), 429
            u = q1("SELECT * FROM users WHERE username=? AND active=1", (name,))
            if u and PRODUCTION and u["username"] == "admin" and check_password_hash(u["pw"], "Admin@123"):
                flash("The default admin password is blocked on the internet. Run: python reset_admin.py", "err"); return render_template("login.html"), 403
            if u and check_password_hash(u["pw"], request.form.get("p", "")):
                ex("DELETE FROM login_fails WHERE who=?", (name,)); commit()
                session.clear(); session.permanent = True; session.update(u=u["username"], role=u["role"], name=u["name"] or u["username"], csrf=secrets.token_hex(16))
                nxt = request.args.get("next", "")
                return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else (url_for("sell") if u["role"] == "seller" else url_for("dash")))
            ph = C.norm_phone(name) if not u else ""
            pu = q1("SELECT * FROM passengers WHERE phone=?", (ph,)) if ph else None
            if pu and check_password_hash(pu["pw"], request.form.get("p", "")):      # a passenger: goes to their own page
                ex("DELETE FROM login_fails WHERE who=?", (name,)); commit()
                session.clear(); session.permanent = True; session.update(pp=pu["phone"], pn=pu["name"] or "", pl="0" + pu["phone"][3:], csrf=secrets.token_hex(16))
                nxt = request.args.get("next", "")
                return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") and not nxt.startswith("/staff") else url_for("my_trips"))
            ex("INSERT INTO login_fails(who,ip,at) VALUES (?,?,?)", (name, ip, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            try: ex("INSERT INTO audit(at,who,what) VALUES (?,?,?)", (C.NOW(), name, f"Failed sign-in from {ip}"))
            except Exception: pass
            commit(); flash("Wrong username, phone number or password.", "err")
        return render_template("login.html")

    # ====================================================== PASSENGER ACCOUNTS
    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if request.method == "POST":
            f = request.form
            if _limited("signup" + (request.remote_addr or "?"), 10, 3600):
                flash("Too many attempts. Try again later.", "err"); return render_template("signup.html"), 429
            nm, ph, pw = f.get("name", "").strip()[:60], C.norm_phone(f.get("phone", "")), f.get("p", "")
            if len(nm) < 2: flash("Please type your name.", "err")
            elif not ph: flash("Please type a valid phone number, for example 0971234567.", "err")
            elif len(pw) < 6: flash("Choose a password with at least 6 characters.", "err")
            elif pw != f.get("p2", ""): flash("The two passwords are not the same.", "err")
            elif q1("SELECT id FROM passengers WHERE phone=?", (ph,)): flash("This phone number already has an account. Please sign in.", "err"); return redirect(url_for("login"))
            else:
                ex("INSERT INTO passengers(phone,name,pw,created_at) VALUES (?,?,?,?)", (ph, nm, generate_password_hash(pw), C.NOW())); commit()
                session.clear(); session.permanent = True; session.update(pp=ph, pn=nm, pl="0" + ph[3:], csrf=secrets.token_hex(16))
                flash("Your account is ready.", "ok"); return redirect(url_for("my_trips"))
        return render_template("signup.html")

    @app.route("/me")
    def my_trips():
        if session.get("u"): return redirect(url_for("dash") if session.get("role") != "seller" else url_for("sell"))
        if not session.get("pp"): return redirect(url_for("login", next="/me"))
        C.expire_holds()
        rows = q("""SELECT b.ref, b.status, b.total, b.created_at, t.dep_at, r.origin, r.dest,
                    (SELECT COUNT(*) FROM tickets k WHERE k.booking_id=b.id AND k.status IN ('valid','boarded')) seats
                    FROM bookings b JOIN trips t ON t.id=b.trip_id JOIN routes r ON r.id=t.route_id
                    WHERE b.phone=? ORDER BY t.dep_at DESC LIMIT 40""", (session["pp"],))
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        return render_template("me.html", up=[x for x in rows if x["dep_at"] >= now], past=[x for x in rows if x["dep_at"] < now])

    @app.route("/me/password", methods=["POST"])
    def my_password():
        if not session.get("pp"): return redirect(url_for("login"))
        u = q1("SELECT * FROM passengers WHERE phone=?", (session["pp"],))
        if not u or not check_password_hash(u["pw"], request.form.get("old", "")): flash("Your old password is not right.", "err")
        elif len(request.form.get("new", "")) < 6: flash("The new password needs at least 6 characters.", "err")
        else: ex("UPDATE passengers SET pw=? WHERE id=?", (generate_password_hash(request.form["new"]), u["id"])); commit(); flash("Password changed.", "ok")
        return redirect(url_for("my_trips"))

    @app.route("/logout")
    def logout(): session.clear(); return redirect(url_for("home"))

    @app.route("/staff/")
    @staff()
    def dash():
        C.expire_holds(); today = date.today().isoformat()
        k = q1("""SELECT COUNT(*) n, COALESCE(SUM(fare),0) v FROM tickets k JOIN bookings b ON b.id=k.booking_id WHERE k.status IN ('valid','boarded') AND substr(b.created_at,1,10)=?""", (today,))
        on = q1("""SELECT COALESCE(SUM(k.fare),0) v, COUNT(*) n FROM tickets k JOIN bookings b ON b.id=k.booking_id WHERE k.status IN ('valid','boarded') AND b.channel='online' AND substr(b.created_at,1,10)=?""", (today,))
        trips = q("""SELECT t.*, r.origin, r.dest, b.reg, b.amenities, COALESCE(b.capacity,b.rows*b.cols) cap, (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('valid','boarded')) sold,
                     (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status='boarded') boarded FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id
                     WHERE substr(t.dep_at,1,10)>=? ORDER BY t.dep_at LIMIT 25""", (today,))
        par = q1("SELECT COUNT(*) c FROM parcels WHERE status IN ('received','loaded')")["c"]
        return render_template("dash.html", k=k, on=on, trips=trips, par=par)

    def save(table, fields, form, rid=None):
        vals = [form.get(f, "").strip() for f in fields]
        if rid: ex(f"UPDATE {table} SET " + ",".join(f + "=?" for f in fields) + " WHERE id=?", vals + [rid])
        else: ex(f"INSERT INTO {table}(" + ",".join(fields) + ") VALUES (" + ",".join("?" * len(fields)) + ")", vals)
        commit()

    @app.route("/staff/setup", methods=["GET", "POST"])
    @staff()
    def setup():
        if request.method == "POST":
            if session["role"] != "admin": abort(403)
            a = request.form.get("act")
            try:
                if a == "route":
                    if float(request.form["fare"]) <= 0: raise ValueError("Fare must be above 0.")
                    save("routes", ["origin", "dest", "fare", "duration_min"], request.form)
                    from .db import TINGG_CODES
                    tc = re.sub(r"[^A-Za-z0-9]", "", request.form.get("tingg_code", ""))[:20] or TINGG_CODES.get(request.form["dest"].strip().lower(), "")
                    ex("UPDATE routes SET tingg_code=? WHERE id=(SELECT MAX(id) FROM routes)", (tc,)); commit()
                elif a == "bus":
                    r, c_, ai = int(request.form["rows"]), int(request.form["cols"]), int(request.form["aisle_after"])
                    if not (1 <= r <= 30 and 2 <= c_ <= 6): raise ValueError("Rows 1-30, seats per row 2-6.")
                    cap = request.form.get("capacity", "").strip(); full = r * c_
                    if cap and not ((r - 1) * c_ < int(cap) <= full): raise ValueError(f"Total seats must be between {(r - 1) * c_ + 1} and {full} for this layout.")
                    save("buses", ["reg", "name", "rows", "cols", "aisle_after"], request.form)
                    ex("UPDATE buses SET capacity=? WHERE reg=?", (int(cap) if cap else None, request.form["reg"].strip())); commit()
                elif a in ("route_import", "bus_import"):
                    f = request.files.get("file")
                    if not f or not f.filename: raise ValueError("Choose an Excel (.xlsx) or CSV file first.")
                    n_add, n_upd, bad = _import_table(a, f)
                    flash(f"Import finished: {n_add} added, {n_upd} updated" + (f", {len(bad)} row(s) skipped: " + "; ".join(bad[:5]) + (" ..." if len(bad) > 5 else "") if bad else "") + ".", "ok" if not bad else "err")
                    return redirect(url_for("setup"))
                elif a == "route_edit":
                    if float(request.form["fare"]) <= 0: raise ValueError("Fare must be above 0.")
                    save("routes", ["origin", "dest", "fare", "duration_min"], request.form, int(request.form["id"]))
                    ex("UPDATE routes SET tingg_code=? WHERE id=?", (re.sub(r"[^A-Za-z0-9]", "", request.form.get("tingg_code", ""))[:20], int(request.form["id"]))); commit()
                    if request.form.get("apply_trips"):
                        ex("UPDATE trips SET fare=? WHERE route_id=? AND dep_at>=? AND status='open'", (float(request.form["fare"]), request.form["id"], datetime.now().strftime("%Y-%m-%d %H:%M"))); commit()
                elif a == "route_del":
                    if q1("SELECT 1 FROM trips WHERE route_id=?", (request.form["id"],)): flash("This route has trips. Disable it instead.", "err"); return redirect(url_for("setup"))
                    ex("DELETE FROM routes WHERE id=?", (request.form["id"],)); commit()
                elif a == "toggle_route": ex("UPDATE routes SET active=1-active WHERE id=?", (request.form["id"],)); commit()
                elif a == "toggle_bus": ex("UPDATE buses SET active=1-active WHERE id=?", (request.form["id"],)); commit()
                flash("Saved.", "ok")
            except Exception as e:
                get_dbrollback(); flash("Could not save: " + str(e)[:120], "err")
            return redirect(url_for("setup"))
        return render_template("setup.html", routes=q("SELECT * FROM routes ORDER BY origin,dest"), buses=q("SELECT * FROM buses ORDER BY reg"))

    @app.route("/staff/seats")
    @staff()
    def seat_view():
        day = request.args.get("d") or date.today().isoformat()
        try: datetime.strptime(day, "%Y-%m-%d")
        except ValueError: day = date.today().isoformat()
        out = []
        for t in q("SELECT id FROM trips WHERE substr(dep_at,1,10)=? AND status<>'cancelled' ORDER BY dep_at", (day,)):
            ti = C.trip_info(t["id"]); taken = C.taken_seats(t["id"]); grid = C.seat_labels(ti)
            total = sum(len(r) for r in grid); sold = sum(1 for x in taken if not C.is_extra(x) and taken[x] in ("valid", "boarded")); held = sum(1 for x in taken if not C.is_extra(x) and taken[x] == "held")
            extras = sorted((x for x in taken if C.is_extra(x)), key=lambda x: int(x[2:]))
            out.append(dict(t=ti, grid=grid, taken=taken, total=total, sold=sold, held=held, free=max(0, total - sold - held), extras=extras))
        prev = (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d"); nxt = (datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        return render_template("seat_view.html", out=out, day=day, prev=prev, nxt=nxt, can_sell=session["role"] != "md")

    # ---------- edit pages: buses, trips, bookings ----------
    def _seat_set(b):
        return {x for row in C.seat_labels(b) for x in row}

    def _picdir(): return os.path.join(os.path.dirname(app.config["DB_PATH"]), "pics")

    def offers(route_id=None, home=False):
        try:
            L = C.promos_active(route_id)
            return [p for p in L if p["show_home"]][:8] if home else L
        except Exception:
            return []
    app.jinja_env.globals["offers"] = offers

    @app.route("/promos")
    def promos_page():
        return render_template("promos.html", offs=offers())

    @app.route("/staff/promos", methods=["GET", "POST"])
    @staff("operations")
    def promos_admin():
        if request.method == "POST":
            f = request.form
            title = (f.get("title") or "").strip()[:80]
            try: val = float(f.get("value") or 0)
            except Exception: val = 0
            kind = "fixed" if f.get("kind") == "fixed" else "pct"
            code = "".join(ch for ch in (f.get("code") or "").upper() if ch.isalnum())[:20]
            if not title or val <= 0 or (kind == "pct" and val > 100):
                flash("Give the offer a name and a discount (a percentage up to 100, or an amount in kwacha).", "err")
            elif code and q1("SELECT 1 FROM promos WHERE UPPER(code)=? AND active=1", (code,)):
                flash("That promo code is already in use. Choose another code.", "err")
            else:
                rid = int(f["route_id"]) if (f.get("route_id") or "").isdigit() else None
                mx = int(f["max_uses"]) if (f.get("max_uses") or "").isdigit() and int(f["max_uses"]) > 0 else None
                ms = int(f["min_seats"]) if (f.get("min_seats") or "").isdigit() and int(f["min_seats"]) > 0 else 1
                ex("INSERT INTO promos(title,descr,code,kind,value,route_id,starts,ends,min_seats,max_uses,active,show_home,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,1,?,?)",
                   (title, (f.get("descr") or "").strip()[:200], code, kind, val, rid, (f.get("starts") or "")[:10], (f.get("ends") or "")[:10], ms, mx, 1 if f.get("show_home") else 0, datetime.now().strftime("%Y-%m-%d %H:%M")))
                C.audit(session["u"], f"promotion created: {title}"); commit(); flash("Promotion saved. Customers can see it now.", "ok")
            return redirect(url_for("promos_admin"))
        rows = []
        for r in q("SELECT p.*, r.origin o, r.dest d FROM promos p LEFT JOIN routes r ON r.id=p.route_id ORDER BY p.active DESC, p.id DESC"):
            r = dict(r); r["used"] = C.promo_used(r["id"]); rows.append(r)
        routes = q("SELECT id, origin, dest FROM routes WHERE active=1 ORDER BY origin, dest")
        return render_template("promos_admin.html", rows=rows, routes=routes, today=datetime.now().strftime("%Y-%m-%d"))

    @app.route("/staff/promos/<int:pid>/<act>", methods=["POST"])
    @staff("operations")
    def promos_act(pid, act):
        if act == "toggle": ex("UPDATE promos SET active=1-IFNULL(active,0) WHERE id=?", (pid,))
        elif act == "delete": ex("DELETE FROM promos WHERE id=?", (pid,))
        commit(); return redirect(url_for("promos_admin"))

    def pagepic(key, alt=""):
        from markupsafe import Markup
        p = os.path.join(_picdir(), key + ".jpg")
        if os.path.exists(p):
            try: fx, fy = [max(0, min(100, int(v))) for v in (cfg("pf_" + key, "70,40") or "70,40").split(",")[:2]]
            except Exception: fx, fy = 70, 40
            return Markup('<img class="pic-photo" src="%s?v=%d" alt="%s" style="object-position:%d%% %d%%">' % (url_for("pic_file", key=key), int(os.path.getmtime(p)), alt, fx, fy))
        return Markup('<img class="pic-ill" src="%s" alt="%s">' % (url_for("static", filename="img/" + key + ".svg"), alt))
    def pageslides(key, alt=""):
        """All the pictures a page banner cycles through: the uploaded photos (up to 3) or the built-in scenes."""
        import random
        from markupsafe import Markup
        d = _picdir(); photos = [k for k in (key, key + "_2", key + "_3") if os.path.exists(os.path.join(d, k + ".jpg"))]
        try: fx, fy = [max(0, min(100, int(v))) for v in (cfg("pf_" + key, "70,40") or "70,40").split(",")[:2]]
        except Exception: fx, fy = 70, 40
        items = []
        if photos:
            for k in photos: items.append('<img class="pic-photo" src="%s?v=%d" alt="" style="object-position:%d%% %d%%">' % (url_for("pic_file", key=k), int(os.path.getmtime(os.path.join(d, k + ".jpg"))), fx, fy))
        else:
            pool = SLIDES.get(key, [key])
            for n in pool:
                ph = n in PHOTO_SLIDES
                items.append('<img class="%s" src="%s" alt="" loading="lazy">' % ("pic-ill ph" if ph else "pic-ill", url_for("static", filename="img/" + n + (".jpg" if ph else ".svg"))))
        on = 0   # always begin on this page's own picture
        return Markup("".join(i.replace('class="pic-', 'class="sl-i%s pic-' % (" on" if n == on else ""), 1) for n, i in enumerate(items)))
    app.jinja_env.globals["pageslides"] = pageslides
    app.jinja_env.globals["pagepic"] = pagepic
    app.jinja_env.globals["haspic"] = lambda key: os.path.exists(os.path.join(_picdir(), key + ".jpg"))

    @app.route("/pic/<key>")
    def pic_file(key):
        p = os.path.join(_picdir(), key + ".jpg")
        base = key[:-2] if key[-2:] in ("_2", "_3") else key
        if base not in PICS or not os.path.exists(p): abort(404)
        return send_file(p, mimetype="image/jpeg", max_age=3600)

    @app.route("/staff/pics", methods=["POST"])
    @staff()
    def pics_save():
        if session["role"] != "admin": abort(403)
        key = request.form.get("key", "")
        if key not in PICS: abort(400)
        slot = {"2": "_2", "3": "_3"}.get(request.form.get("slot"), "")
        d = _picdir(); p = os.path.join(d, key + slot + ".jpg")
        try:
            if request.form.get("pos"):
                fx = {"l": 20, "c": 50, "r": 80}.get(request.form.get("fx"), 70); fy = {"t": 15, "c": 40, "b": 80}.get(request.form.get("fy"), 40)
                setcfg("pf_" + key, f"{fx},{fy}"); commit(); flash("Position saved.", "ok")
            elif request.form.get("remove"):
                for sfx in ((slot,) if slot else ("", "_2", "_3")):
                    q_ = os.path.join(d, key + sfx + ".jpg")
                    if os.path.exists(q_): os.remove(q_)
                flash("Back to the built-in pictures." if not slot else "Picture removed.", "ok")
            else:
                f = request.files.get("file")
                if not f or not f.filename: raise ValueError("Choose a photo first.")
                from PIL import Image
                im = Image.open(f.stream); im.load(); im = im.convert("RGB"); im.thumbnail((1400, 1000))
                os.makedirs(d, exist_ok=True); im.save(p, "JPEG", quality=84, optimize=True)
                fx = {"l": 20, "c": 50, "r": 80}.get(request.form.get("fx"), 70); fy = {"t": 15, "c": 40, "b": 80}.get(request.form.get("fy"), 40)
                setcfg("pf_" + key, f"{fx},{fy}"); commit()
                C.audit(session["u"], f"page picture changed: {key}"); flash("Picture saved.", "ok")
        except Exception as e:
            flash("Could not use that file: " + str(e)[:120], "err")
        return redirect(url_for("settings") + "#pics")

    @app.route("/staff/bus/<int:bid>/edit", methods=["GET", "POST"])
    @staff()
    def bus_edit(bid):
        if session["role"] != "admin": abort(403)
        b = q1("SELECT * FROM buses WHERE id=?", (bid,)) or abort(404)
        if request.method == "POST":
            f = request.form
            try:
                reg = " ".join(f["reg"].upper().split())
                if not reg: raise ValueError("Enter the registration.")
                if q1("SELECT 1 FROM buses WHERE reg=? AND id<>?", (reg, bid)): raise ValueError("Another bus already has this registration.")
                r, c_, ai = int(f["rows"]), int(f["cols"]), int(f["aisle_after"])
                if not (1 <= r <= 30 and 2 <= c_ <= 6): raise ValueError("Rows 1-30, seats per row 2-6.")
                cap = f.get("capacity", "").strip(); full = r * c_
                if cap and not ((r - 1) * c_ < int(cap) <= full): raise ValueError(f"Total seats must be between {(r - 1) * c_ + 1} and {full} for this layout.")
                new = {"rows": r, "cols": c_, "aisle_after": ai, "capacity": int(cap) if cap else None}
                labels = _seat_set(new)
                used = q("""SELECT DISTINCT k.seat FROM tickets k JOIN trips t ON t.id=k.trip_id
                            WHERE t.bus_id=? AND k.status IN ('held','valid','boarded') AND t.status<>'cancelled' AND t.dep_at>=?""", (bid, datetime.now().strftime("%Y-%m-%d %H:%M")))
                bad = sorted(u["seat"] for u in used if not C.is_extra(u["seat"]) and u["seat"] not in labels)
                if bad: raise ValueError("Seats " + ", ".join(bad) + " are already sold on coming trips and would not exist in this layout. Move those passengers first.")
                ex("UPDATE buses SET reg=?, name=?, rows=?, cols=?, aisle_after=?, capacity=?, amenities=? WHERE id=?", (reg, f.get("name", "").strip(), r, c_, ai, new["capacity"], ",".join(a for a in f.getlist("amen") if a in AMEN), bid))
                C.audit(session["u"], f"bus edited {reg}"); commit(); flash("Bus saved.", "ok")
                return redirect(url_for("setup") + "#buses")
            except Exception as e:
                get_dbrollback(); flash("Could not save: " + str(e)[:160], "err"); b = dict(b); b.update({k: f.get(k, b[k]) for k in ("reg", "name", "rows", "cols", "aisle_after", "capacity") if k in f})
        return render_template("bus_edit.html", b=b)

    @app.route("/staff/trip/<int:tid>/edit", methods=["GET", "POST"])
    @staff()
    def trip_edit(tid):
        if session["role"] != "admin": abort(403)
        t = C.trip_info(tid) or abort(404)
        tix = q("SELECT k.seat, b.phone, b.ref FROM tickets k JOIN bookings b ON b.id=k.booking_id WHERE k.trip_id=? AND k.status IN ('valid','boarded')", (tid,))
        if request.method == "POST":
            f = request.form
            try:
                locked = t["status"] in ("departed", "cancelled")
                fare = float(f["fare"])
                if fare <= 0: raise ValueError("Fare must be above 0.")
                if locked:
                    ex("UPDATE trips SET fare=?, online=? WHERE id=?", (fare, 1 if f.get("online") else 0, tid)); commit(); flash("Saved (a departed or cancelled trip can only change fare and online sales).", "ok")
                    return redirect(url_for("trips"))
                dep = f["date"] + " " + f["time"]; datetime.strptime(dep, "%Y-%m-%d %H:%M"); bus_id = int(f["bus_id"])
                nb = q1("SELECT * FROM buses WHERE id=?", (bus_id,)) or abort(404)
                if q1("SELECT 1 FROM trips WHERE bus_id=? AND dep_at=? AND status<>'cancelled' AND id<>?", (bus_id, dep, tid)): raise ValueError("This bus already has a trip at that date and time.")
                if bus_id != t["bus_id"]:
                    labels = _seat_set(nb); bad = sorted(k["seat"] for k in tix if not C.is_extra(k["seat"]) and k["seat"] not in labels)
                    if bad: raise ValueError("The new bus does not have seat(s) " + ", ".join(bad) + " that are already sold on this trip.")
                changed = dep != t["dep_at"] or bus_id != t["bus_id"]
                ex("UPDATE trips SET bus_id=?, dep_at=?, fare=?, online=? WHERE id=?", (bus_id, dep, fare, 1 if f.get("online") else 0, tid))
                C.audit(session["u"], f"trip {tid} edited: {t['dep_at']} bus {t['reg']} -> {dep} bus {nb['reg']} fare {fare:g}"); commit()
                n = 0
                if changed and f.get("notify") and tix:
                    for ph in sorted({k["phone"] for k in tix}):
                        C.sms(ph, f"{cfg('company')}: your trip {t['origin']}-{t['dest']} has changed. Now departs {dep}, bus {nb['reg']}. Your ticket stays valid."); n += 1
                flash("Trip saved." + (f" {n} passenger SMS queued." if n else ""), "ok")
                return redirect(url_for("trips"))
            except Exception as e:
                get_dbrollback(); flash("Could not save: " + str(e)[:160], "err")
        return render_template("trip_edit.html", t=t, sold=len(tix), buses=q("SELECT * FROM buses WHERE active=1 OR id=? ORDER BY reg", (t["bus_id"],)))

    @app.route("/staff/booking/<int:bid>/edit", methods=["GET", "POST"])
    @staff("cashier")
    def booking_edit(bid):
        b = q1("SELECT * FROM bookings WHERE id=?", (bid,)) or abort(404)
        if b["status"] not in ("paid", "held"): flash("Only paid bookings and bookings waiting for payment can be edited.", "err"); return redirect(url_for("bookings", s=b["ref"]))
        t = C.trip_info(b["trip_id"]); tks = q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('held','valid','boarded') ORDER BY seat", (bid,))
        if request.method == "POST":
            f = request.form
            try:
                name = " ".join(f.get("name", "").split()); ph = C.norm_phone(f.get("phone", ""))
                if not name: raise ValueError("Enter the passenger name.")
                if not ph: raise ValueError("Enter a valid phone number (for example 0977123456).")
                target = int(f.get("move_trip") or 0); cur = t
                if target and target != b["trip_id"]:
                    nt = C.trip_info(target) or abort(404)
                    if nt["route_id"] != t["route_id"]: raise ValueError("A booking can only move to a trip on the same route.")
                    e = C.sellable(nt, False)
                    if e: raise ValueError(e)
                    if any(k["status"] == "boarded" for k in tks): raise ValueError("A passenger has already boarded, so this booking cannot be moved.")
                    if any(f.get(f"seat{k['id']}", k["seat"]) != k["seat"] for k in tks): raise ValueError("Move the booking first, then change the seat on the new trip.")
                    taken = C.taken_seats(target); labels = _seat_set(nt)
                    for k in tks:
                        if k["seat"] in taken: raise ValueError(f"Seat {C.seatname(k['seat'])} is already taken on that trip. Pick another trip or change the seat first.")
                        if not C.is_extra(k["seat"]) and k["seat"] not in labels: raise ValueError(f"The bus on that trip has no seat {k['seat']}.")
                    ex("UPDATE tickets SET trip_id=? WHERE booking_id=?", (target, bid)); ex("UPDATE bookings SET trip_id=? WHERE id=?", (target, bid))
                    C.audit(session["u"], f"booking {b['ref']} moved trip {b['trip_id']} -> {target}"); cur = nt
                else:
                    taken = C.taken_seats(b["trip_id"]); own = {k["seat"] for k in tks}; labels = _seat_set(t); newseats = {}
                    for k in tks:
                        ns = f.get(f"seat{k['id']}", k["seat"])
                        if ns != k["seat"]:
                            if k["status"] == "boarded": raise ValueError("A boarded passenger's seat cannot be changed.")
                            if C.is_extra(ns) or ns not in labels: raise ValueError(f"Seat {ns} does not exist on this bus.")
                            if ns in taken and ns not in own: raise ValueError(f"Seat {ns} is already taken.")
                        newseats[k["id"]] = ns
                    if len(set(newseats.values())) != len(newseats): raise ValueError("Two passengers cannot have the same seat.")
                    for k in tks:
                        if newseats[k["id"]] != k["seat"]:
                            ex("UPDATE tickets SET seat=? WHERE id=?", ("~" + str(k["id"]), k["id"]))     # park first so seats can be swapped
                    for k in tks:
                        if newseats[k["id"]] != k["seat"]:
                            ex("UPDATE tickets SET seat=? WHERE id=?", (newseats[k["id"]], k["id"])); C.audit(session["u"], f"booking {b['ref']} seat {k['seat']} -> {newseats[k['id']]}")
                for k in tks: ex("UPDATE tickets SET pax_name=? WHERE id=?", (" ".join(f.get(f"pax{k['id']}", k["pax_name"] or "").split()), k["id"]))
                ex("UPDATE bookings SET name=?, phone=? WHERE id=?", (name, ph, bid)); C.audit(session["u"], f"booking {b['ref']} edited"); commit()
                if f.get("resend") and b["status"] == "paid": C.send_ticket_sms(bid)
                flash("Booking saved." + (" Ticket SMS sent again." if f.get("resend") and b["status"] == "paid" else ""), "ok")
                return redirect(url_for("bookings", s=b["ref"]))
            except Exception as e:
                get_dbrollback(); flash("Could not save: " + str(e)[:160], "err")
        taken = C.taken_seats(b["trip_id"]); own = {k["seat"] for k in tks}
        free = [x for row in C.seat_labels(t) for x in row if x not in taken or x in own]
        later = q("""SELECT t2.id, t2.dep_at, bs.reg FROM trips t2 JOIN buses bs ON bs.id=t2.bus_id WHERE t2.route_id=? AND t2.id<>? AND t2.status='open' AND t2.dep_at>=? ORDER BY t2.dep_at LIMIT 60""",
                   (t["route_id"], t["id"], datetime.now().strftime("%Y-%m-%d %H:%M")))
        return render_template("booking_edit.html", b=b, t=t, tks=tks, free=free, later=later)

    def _read_rows(f):
        name = (f.filename or "").lower(); raw = f.read()
        if name.endswith(".csv") or name.endswith(".txt"):
            import csv
            txt = raw.decode("utf-8-sig", "ignore")
            try: dia = csv.Sniffer().sniff(txt[:2000], delimiters=",;\t")
            except Exception: dia = csv.excel
            return [list(r) for r in csv.reader(io.StringIO(txt), dia)]
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        return [[("" if c is None else c) for c in r] for r in wb.worksheets[0].iter_rows(values_only=True)]

    def _place(s):
        """Capital letters for each word, but never after an apostrophe (Ng'andu, not Ng'Andu)."""
        return re.sub(r"[A-Za-z]+(?:'[A-Za-z]+)*", lambda m: m.group(0).capitalize(), " ".join(str(s).split()))

    def _key(s): return re.sub(r"[^a-z0-9]", "", str(s).lower())
    ALIASES = {
        "route_import": {"origin": ("origin", "from", "start", "departure"), "dest": ("destination", "dest", "to", "end", "arrival"), "fare": ("fare", "price", "amount", "cost"),
                         "duration_min": ("duration", "durationmin", "minutes", "mins", "time", "traveltime"), "tingg_code": ("tinggcode", "tingg", "paycode", "code")},
        "bus_import": {"reg": ("reg", "registration", "plate", "numberplate", "regno", "registrationnumber", "bus"), "name": ("name", "model", "description"), "rows": ("rows", "numberofrows"),
                       "cols": ("cols", "seatsperrow", "columns", "perrow"), "aisle_after": ("aisleafter", "aisle", "aisleposition"), "capacity": ("capacity", "totalseats", "seats", "seating", "seater")},
    }

    def _import_table(kind, f):
        data = _read_rows(f)
        if not data: raise ValueError("The file is empty.")
        hdr = [_key(h) for h in data[0]]; col = {}
        for field, names in ALIASES[kind].items():
            for i, h in enumerate(hdr):
                if h in names: col[field] = i; break
        need = ("origin", "dest", "fare") if kind == "route_import" else ("reg",)
        miss = [n for n in need if n not in col]
        if miss: raise ValueError("The first row must be column headings. Missing column: " + ", ".join(miss) + ". Download the template to see the layout.")
        def val(row, k):
            i = col.get(k); v = row[i] if i is not None and i < len(row) else ""
            return str(v).strip() if v is not None else ""
        add = upd = 0; bad = []
        from .db import TINGG_CODES
        for ln, row in enumerate(data[1:], start=2):
            if not any(str(c).strip() for c in row): continue
            try:
                if kind == "route_import":
                    o, d = _place(val(row, "origin")), _place(val(row, "dest"))
                    fare = float(val(row, "fare").replace(",", "").replace("K", "").strip() or 0)
                    if not o or not d or fare <= 0: raise ValueError("needs From, To and a fare above 0")
                    mins = int(float(val(row, "duration_min") or 0)); tc = re.sub(r"[^A-Za-z0-9]", "", val(row, "tingg_code"))[:20] or TINGG_CODES.get(d.lower(), "")
                    ex_ = q1("SELECT id FROM routes WHERE lower(origin)=? AND lower(dest)=?", (o.lower(), d.lower()))
                    if ex_: ex("UPDATE routes SET fare=?, duration_min=?, tingg_code=COALESCE(NULLIF(?,''),tingg_code) WHERE id=?", (fare, mins, tc, ex_["id"])); upd += 1
                    else: ex("INSERT INTO routes(origin,dest,fare,duration_min,tingg_code) VALUES (?,?,?,?,?)", (o, d, fare, mins, tc)); add += 1
                else:
                    reg = " ".join(val(row, "reg").upper().split())
                    if not reg: raise ValueError("no registration")
                    cap = int(float(val(row, "capacity"))) if val(row, "capacity") else None
                    cols_ = int(float(val(row, "cols"))) if val(row, "cols") else 4
                    rows_ = int(float(val(row, "rows"))) if val(row, "rows") else (-(-cap // cols_) if cap else 12)
                    aisle = int(float(val(row, "aisle_after"))) if val(row, "aisle_after") else (cols_ // 2)
                    if not (1 <= rows_ <= 30 and 2 <= cols_ <= 6): raise ValueError("rows 1-30, seats per row 2-6")
                    if cap and not ((rows_ - 1) * cols_ < cap <= rows_ * cols_): cap = None if cap >= rows_ * cols_ else cap
                    if cap and not ((rows_ - 1) * cols_ < cap <= rows_ * cols_): raise ValueError(f"total seats {cap} does not fit {rows_} rows x {cols_}")
                    if cap == rows_ * cols_: cap = None
                    ex_ = q1("SELECT id FROM buses WHERE reg=?", (reg,))
                    if ex_: ex("UPDATE buses SET name=COALESCE(NULLIF(?,''),name), rows=?, cols=?, aisle_after=?, capacity=? WHERE id=?", (val(row, "name"), rows_, cols_, aisle, cap, ex_["id"])); upd += 1
                    else: ex("INSERT INTO buses(reg,name,rows,cols,aisle_after,capacity) VALUES (?,?,?,?,?,?)", (reg, val(row, "name"), rows_, cols_, aisle, cap)); add += 1
            except Exception as e_:
                bad.append(f"row {ln}: {str(e_)[:60]}")
        commit(); C.audit(session["u"], f"{kind}: {add} added, {upd} updated, {len(bad)} skipped")
        return add, upd, bad

    @app.route("/staff/setup/template/<kind>.xlsx")
    @staff()
    def import_template(kind):
        if kind not in ("routes", "buses"): abort(404)
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active
        if kind == "routes":
            ws.title = "Routes"; ws.append(["From", "To", "Fare", "Duration (minutes)", "Tingg code (optional)"])
            h = wb.create_sheet("How to fill"); [h.append(r) for r in (["Fill one route per row on the Routes sheet. Delete nothing from the first row."], ["Fare is in kwacha, for example 250. Duration is in minutes, for example 360."], ["A route that already exists (same From and To) has its fare and duration updated."], ["Example: Lusaka | Kitwe | 250 | 360"])]
        else:
            ws.title = "Buses"; ws.append(["Registration", "Name", "Rows", "Seats per row", "Aisle after seat", "Total seats (optional)"])
            h = wb.create_sheet("How to fill"); [h.append(r) for r in (["One bus per row on the Buses sheet. Only Registration is required."], ["If you only know the total seats, fill Total seats and leave Rows empty: the layout is worked out with 4 seats per row."], ["A bus that already exists (same registration) has its layout updated."], ["Example: ADE 6559 | Scania | 12 | 4 | 2 | 45"])]
        for c in ws[1]: c.font = openpyxl.styles.Font(bold=True)
        for col_ in "ABCDEF": ws.column_dimensions[col_].width = 22
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=f"{kind}-template.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    def get_dbrollback():
        try: D.get_db().rollback()
        except Exception: pass

    @app.route("/staff/pickups", methods=["GET", "POST"])
    @staff()
    def pickups():
        if request.method == "POST":
            if session["role"] != "admin": abort(403)
            f = request.form; a = f.get("act")
            try:
                if a == "add":
                    nm = f.get("name", "").strip()[:80]
                    if not nm or not q1("SELECT 1 FROM routes WHERE id=?", (f.get("route_id"),)): raise ValueError("Choose the route and type the boarding station name.")
                    off = int(f["offset_min"]) if f.get("offset_min", "").strip() else None
                    if off is not None and not -600 <= off <= 1440: raise ValueError("Minutes must be between -600 and 1440.")
                    ex("INSERT INTO pickups(route_id,name,offset_min,note,lat,lng,fare) VALUES (?,?,?,?,?,?,?)", (f["route_id"], nm, off, f.get("note", "").strip()[:120], _num(f.get("lat"), -90, 90), _num(f.get("lng"), -180, 180), _num(f.get("fare"), 0, 100000))); commit(); flash("Boarding station added.", "ok")
                elif a == "save":
                    ex("UPDATE pickups SET name=?, offset_min=?, note=?, lat=?, lng=?, fare=? WHERE id=?", (f["name"].strip()[:80], int(f["offset_min"]) if f.get("offset_min", "").strip() else None, f.get("note", "").strip()[:120], _num(f.get("lat"), -90, 90), _num(f.get("lng"), -180, 180), _num(f.get("fare"), 0, 100000), f["id"])); commit(); flash("Saved.", "ok")
                elif a == "seed":
                    r = q1("SELECT * FROM routes WHERE id=?", (f.get("route_id"),)) or abort(404)
                    names = C.usual_stops(r["origin"], r["dest"])
                    if not names: raise ValueError("I have no usual stops for this road. Add the stations one by one below.")
                    have = {x["name"].lower() for x in q("SELECT p.name FROM pickups p JOIN routes pr ON pr.id=p.route_id WHERE pr.origin=? AND pr.dest=?", (r["origin"], r["dest"]))}
                    n = 0
                    for nm in names:
                        if nm.lower() in have: continue
                        from .db import COORDS
                        la_, ln_ = COORDS.get(nm.lower(), (None, None))
                        ex("INSERT INTO pickups(route_id,name,offset_min,note,lat,lng) VALUES (?,?,NULL,?,?,?)", (r["id"], nm, "", la_, ln_)); n += 1
                    commit(); flash(f"Added {n} stations along {r['origin']} to {r['dest']}. Check them and add or remove any.", "ok")
                elif a == "addtyped":
                    nm = f.get("name", "").strip()[:80]; rid = f.get("route_id", type=int) if hasattr(f, "get") else None
                    if not nm or not q1("SELECT 1 FROM routes WHERE id=?", (f.get("route_id"),)): raise ValueError("Missing route or name.")
                    if not q1("SELECT 1 FROM pickups WHERE route_id=? AND LOWER(name)=?", (f["route_id"], nm.lower())):
                        ex("INSERT INTO pickups(route_id,name,offset_min,note) VALUES (?,?,NULL,?)", (f["route_id"], nm, "")); commit()
                    flash(f"{nm} is now a station. Passengers can choose it.", "ok")
                elif a == "toggle": ex("UPDATE pickups SET active=1-active WHERE id=?", (f["id"],)); commit()
                elif a == "del": ex("DELETE FROM pickups WHERE id=?", (f["id"],)); commit(); flash("Removed. Old tickets keep their boarding station.", "ok")
            except Exception as e:
                get_dbrollback(); flash("Could not save: " + str(e)[:120], "err")
            return redirect(url_for("pickups"))
        typed = q("""SELECT r.id rid, r.origin, r.dest, TRIM(SUBSTR(b.pickup, 16)) place, COUNT(*) n, MAX(b.created_at) last_at
                     FROM bookings b JOIN trips t ON t.id=b.trip_id JOIN routes r ON r.id=t.route_id
                     WHERE b.pickup LIKE 'Along the road:%' AND b.status IN ('paid','held') GROUP BY r.id, LOWER(TRIM(SUBSTR(b.pickup, 16))) ORDER BY last_at DESC LIMIT 60""")
        typed = [x for x in typed if x["place"] and not q1("SELECT 1 FROM pickups WHERE route_id=? AND LOWER(name)=?", (x["rid"], x["place"].lower()))]
        return render_template("pickups.html", typed=typed, routes=q("SELECT * FROM routes WHERE active=1 ORDER BY origin,dest"), rows=q("SELECT p.*, r.origin, r.dest FROM pickups p JOIN routes r ON r.id=p.route_id ORDER BY r.origin, r.dest, (p.offset_min IS NULL), p.offset_min, p.id"))

    @app.route("/staff/trips", methods=["GET", "POST"])
    @staff()
    def trips():
        if request.method == "POST":
            if session["role"] != "admin": abort(403)
            f = request.form; a = f.get("act")
            if a == "new":
                try:
                    r = q1("SELECT * FROM routes WHERE id=?", (f["route_id"],)); days = int(f.get("repeat", "1") or 1); d0 = datetime.strptime(f["date"], "%Y-%m-%d")
                    fare = float(f.get("fare") or r["fare"]); n = 0
                    for i in range(min(max(days, 1), 60)):
                        dt = (d0 + timedelta(days=i)).strftime("%Y-%m-%d") + " " + f["time"]
                        if q1("SELECT 1 FROM trips WHERE bus_id=? AND dep_at=? AND status<>'cancelled'", (f["bus_id"], dt)): continue
                        ex("INSERT INTO trips(route_id,bus_id,dep_at,fare,online) VALUES (?,?,?,?,?)", (f["route_id"], f["bus_id"], dt, fare, 1 if f.get("online") else 0)); n += 1
                    commit(); flash(f"{n} trip(s) created.", "ok")
                except Exception as e: get_dbrollback(); flash("Could not create trip: " + str(e)[:100], "err")
            elif a in ("close", "open", "depart"):
                ex("UPDATE trips SET status=? WHERE id=?", ({"close": "closed", "open": "open", "depart": "departed"}[a], f["id"])); commit()
            elif a == "cancel":
                n = q1("SELECT COUNT(*) c FROM tickets WHERE trip_id=? AND status IN ('valid','boarded')", (f["id"],))["c"]
                if n: flash(f"{n} paid ticket(s) exist: refund them first.", "err")
                else: ex("UPDATE trips SET status='cancelled' WHERE id=?", (f["id"],)); commit()
            elif a == "online": ex("UPDATE trips SET online=1-online WHERE id=?", (f["id"],)); commit()
            return redirect(url_for("trips"))
        rows = q("""SELECT t.*, r.origin, r.dest, b.reg, b.amenities, COALESCE(b.capacity,b.rows*b.cols) cap,(SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('valid','boarded')) sold
                    FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE substr(t.dep_at,1,10)>=? ORDER BY t.dep_at LIMIT 200""", ((date.today() - timedelta(days=1)).isoformat(),))
        return render_template("trips.html", rows=rows, routes=q("SELECT * FROM routes WHERE active=1 ORDER BY origin,dest"), buses=q("SELECT * FROM buses WHERE active=1 ORDER BY reg"), today=date.today().isoformat())

    @app.route("/staff/sell", methods=["GET", "POST"])
    @app.route("/staff/sell/<int:tid>", methods=["GET", "POST"])
    @staff("cashier")
    def sell(tid=None):
        C.expire_holds()
        if tid is None:
            rows = q("""SELECT t.*, r.origin, r.dest, b.reg, b.amenities, COALESCE(b.capacity,b.rows*b.cols) cap,(SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('held','valid','boarded')) used
                        FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE t.status='open' AND t.dep_at>=? ORDER BY t.dep_at LIMIT 60""", (datetime.now().strftime("%Y-%m-%d %H:%M"),))
            pl = {}
            for r_ in q("SELECT origin, dest FROM routes WHERE active=1"):
                for n_ in (r_["origin"], r_["dest"]): pl.setdefault(n_.strip().lower(), n_.strip())
            for r_ in q("SELECT DISTINCT p.name FROM pickups p JOIN routes r ON r.id=p.route_id WHERE p.active=1 AND r.active=1 AND COALESCE(p.fare,0)>0"): pl.setdefault(r_["name"].strip().lower(), r_["name"].strip())
            co, cd, cday = request.args.get("cfrom", ""), request.args.get("cto", ""), request.args.get("cdate", "")
            conns = C.find_connections(co, cd, cday, 10, counter=True) if (co and cd) else []
            ro, rd_, rday = request.args.get("rfrom", ""), request.args.get("rto", ""), request.args.get("rdate", "")
            rets = []
            if ro and rd_:
                for r_ in q("""SELECT t.*, r.origin, r.dest, b.reg FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE t.status='open' AND t.dep_at>=? AND (?='' OR substr(t.dep_at,1,10)=?) ORDER BY t.dep_at LIMIT 300""", (datetime.now().strftime("%Y-%m-%d %H:%M"), rday, rday)):
                    x = dict(r_); lg = C.find_leg(C.route_seq(x), ro, rd_)
                    if lg: x["lg"] = lg; rets.append(x)
                    if len(rets) >= 15: break
            return render_template("sell_pick.html", rets=rets, ro=ro, rd_=rd_, rday=rday, rsearched=bool(ro and rd_), rows=rows, places=sorted(pl.values()), co=co, cd=cd, cday=cday, conns=conns, csearched=bool(co and cd))
        t = C.trip_info(tid) or abort(404)
        if request.method == "POST":
            method = request.form.get("method", "cash")
            if method not in ("tingg", "cash"): method = "tingg"          # the counter takes cash or Tingg only
            if method == "cash" and cfg("counter_cash") == "0": method = "tingg"
            b, err = C.create_booking(tid, request.form.getlist("seat"), request.form.getlist("pax"), request.form.get("name", ""), request.form.get("phone", "") or "0970000000", "counter", session["u"], pickup_id=request.form.get("pickup"), pickup_text=request.form.get("pickup_text", ""), drop_id=request.form.get("drop"))
            if err: flash(err, "err"); return redirect(url_for("sell", tid=tid))
            ex("INSERT INTO payments(booking_id,provider,method,phone,amount,status,created_at) VALUES (?,?,?,?,?,?,?)", (b["id"], "counter", method, b["phone"], b["total"], "pending", C.NOW()))
            C.confirm_booking(b["id"], method); C.audit(session["u"], f"counter sale {b['ref']} K{b['total']:.2f} {method}")
            return redirect(url_for("ticket_print", ref=b["ref"]))
        tk_ = C.taken_seats(tid)
        return render_template("sell.html", legs=C.leg_points(t), pks=C.pickup_choices(t["route_id"], t["dep_at"]), t=t, seats=C.seat_labels(t), taken=tk_, free=C.free_seats(t, tk_), err=C.sellable(t, False), maxs=int(cfg("max_seats", "6")))

    @app.route("/staff/print/<ref>")
    @staff()
    def ticket_print(ref):
        b = bk(ref); return render_template("ticket_print.html", others=_linked(b), b=b, t=C.trip_info(b["trip_id"]), tks=q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('valid','boarded') ORDER BY seat", (b["id"],)))

    @app.route("/staff/board", methods=["GET", "POST"])
    @staff("gate")
    def board():
        res = None; tid = request.values.get("trip", type=int)
        if request.method == "POST" and request.form.get("code"):
            code = request.form["code"].strip().upper().split("/")[-1]
            tk = q1("SELECT * FROM tickets WHERE code=?", (code,))
            if not tk:
                m_ = re.fullmatch(r"(?:%s-?)?0*(\d{1,9})" % re.escape((cfg("serial_prefix") or "PT").strip().upper()), request.form["code"].strip().upper().replace(" ", ""))
                if m_: tk = q1("SELECT * FROM tickets WHERE serial=?", (int(m_.group(1)),))
            if not tk:                       # a passenger with only an SMS: booking reference, then (if several seats) the seat, e.g. "K7M2PQ4 3A" or "K7M2PQ4 EX1"
                parts = request.form["code"].strip().upper().split()
                bkg = q1("SELECT id FROM bookings WHERE ref=?", (parts[0],)) if parts else None
                if bkg:
                    cand = q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('valid','boarded') ORDER BY seat", (bkg["id"],))
                    if len(parts) > 1: cand = [k for k in cand if k["seat"] == parts[1] or C.seatname(k["seat"]).replace(" ", "").upper() == "".join(parts[1:])]
                    if len(cand) == 1: tk = cand[0]
                    elif len(cand) > 1: res = ("warn", "This booking has %d passengers. Type the reference and the seat, for example: %s %s" % (len(cand), parts[0], cand[0]["seat"]), None)
            if res: pass
            elif not tk: res = ("bad", "Unknown ticket.", None)
            else:
                t = C.trip_info(tk["trip_id"]); info = f"{t['origin']} to {t['dest']} {t['dep_at']}, seat {tk['seat']}, {tk['pax_name']}"
                if tid and tk["trip_id"] != tid: res = ("bad", "WRONG BUS / TRIP. " + info, tk)
                elif tk["status"] == "boarded": res = ("warn", f"ALREADY BOARDED at {tk['boarded_at']}. " + info, tk)
                elif tk["status"] != "valid": res = ("bad", f"Ticket is {tk['status'].upper()}. " + info, tk)
                else:
                    ex("UPDATE tickets SET status='boarded', boarded_at=? WHERE id=?", (C.NOW(), tk["id"])); commit(); C.audit(session["u"], f"boarded {code}")
                    res = ("ok", "OK, boarded. " + info, tk)
        trips_ = q("""SELECT t.id,t.dep_at,r.origin,r.dest,b.reg FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE t.status IN ('open','closed') AND substr(t.dep_at,1,10) BETWEEN ? AND ? ORDER BY t.dep_at""",
                   ((date.today() - timedelta(days=1)).isoformat(), (date.today() + timedelta(days=1)).isoformat()))
        cnt = q1("SELECT SUM(status='boarded') b, SUM(status IN ('valid','boarded')) s FROM tickets WHERE trip_id=?", (tid,)) if tid else None
        return render_template("board.html", res=res, trips=trips_, tid=tid, cnt=cnt)

    @app.route("/staff/manifest/<int:tid>")
    @staff()
    def manifest(tid):
        t = C.trip_info(tid) or abort(404)
        rows = q("""SELECT k.*, b.phone, b.ref, b.channel, b.pickup, b.pickup_time, b.drop_name, (SELECT (CASE WHEN b.link_kind='return' THEN 'Return ticket, went out from ' ELSE 'Connecting from ' END) || r0.origin || ' ' || substr(t0.dep_at,12,5) FROM bookings b0 JOIN trips t0 ON t0.id=b0.trip_id JOIN routes r0 ON r0.id=t0.route_id WHERE b0.id=b.link_to) conn_from, (SELECT (CASE WHEN b.link_kind='return' THEN 'Return bus ' ELSE 'Continues ' END) || r2.origin || '-' || r2.dest || ' ' || substr(t2.dep_at,12,5) FROM bookings b2 JOIN trips t2 ON t2.id=b2.trip_id JOIN routes r2 ON r2.id=t2.route_id WHERE b2.link_to=b.id) conn_to FROM tickets k JOIN bookings b ON b.id=k.booking_id WHERE k.trip_id=? AND k.status IN ('valid','boarded') ORDER BY (k.seat LIKE 'EX%'), CAST(k.seat AS INTEGER), k.seat""", (tid,))
        par = q("SELECT * FROM parcels WHERE trip_id=? AND status<>'delivered'", (tid,))
        return render_template("manifest.html", t=t, rows=rows, par=par)

    @app.route("/staff/pickup-list/<int:tid>")
    @staff()
    def pickup_list(tid):
        t = C.trip_info(tid) or abort(404)
        rows = q("""SELECT k.seat, k.pax_name, b.phone, b.ref, b.pickup, b.pickup_time, b.pickup_id FROM tickets k JOIN bookings b ON b.id=k.booking_id
                    WHERE k.trip_id=? AND k.status IN ('valid','boarded') ORDER BY (k.seat LIKE 'EX%'), CAST(k.seat AS INTEGER), k.seat""", (tid,))
        order = {r["id"]: i for i, r in enumerate(C.pickup_choices(t["route_id"], t["dep_at"]))}
        groups = {}
        for r in rows:
            key = r["pickup"] or "No boarding station chosen"
            g_ = groups.setdefault(key, dict(name=key, typed=key.startswith("Along the road:"), rank=(order.get(r["pickup_id"], 500) if r["pickup_id"] else (-1 if "station" in key.lower() or not r["pickup"] else 900)), time=r["pickup_time"] or "", rows=[]))
            g_["rows"].append(r)
        return render_template("pickup_list.html", t=t, groups=sorted(groups.values(), key=lambda x: (x["rank"], x["name"])), total=len(rows))

    @app.route("/staff/paylink/<int:bid>", methods=["GET", "POST"])
    @staff("cashier")
    def paylink(bid):
        b = q1("SELECT * FROM bookings WHERE id=?", (bid,)) or abort(404)
        C.expire_holds(); b = q1("SELECT * FROM bookings WHERE id=?", (bid,))
        if b["status"] != "held": flash("This booking is not waiting for payment.", "err"); return redirect(url_for("bookings", s=b["ref"]))
        base = cfg("public_url").rstrip("/"); quick = base + "/pay/" + b["ref"] + "/go"; tingg = None
        if request.method == "POST":
            act = request.form.get("act")
            if act == "tingg":
                res = G.pay_link(b, b["phone"])
                if res["ok"]: tingg = res["url"]; C.audit(session["u"], f"payment link created {b['ref']}"); commit()
                else: flash(res["message"], "err")
            elif act == "sms":
                link = request.form.get("link", "")
                if not link.startswith(("http://", "https://")): abort(400)
                C.sms(b["phone"], f"{cfg('company')}: pay K{b['total']:,.2f} for ref {b['ref']} in one tap: {link} Then enter your mobile money PIN.")
                C.audit(session["u"], f"payment link sent by SMS {b['ref']}"); commit(); flash("Payment link sent by SMS to " + b["phone"] + ".", "ok"); tingg = request.form.get("tingg") or None
        t = C.trip_info(b["trip_id"])
        return render_template("paylink.html", b=b, t=t, quick=quick, tingg=tingg, qr1=qr_svg(quick, 5), qr2=qr_svg(tingg, 5) if tingg else "", test=cfg("gateway", "test") == "test")

    @app.route("/staff/bookings", methods=["GET", "POST"])
    @staff("cashier")
    def bookings():
        s = request.values.get("s", "").strip()
        if request.method == "POST" and request.form.get("act") == "collect":
            b = q1("SELECT * FROM bookings WHERE id=?", (request.form.get("booking", type=int),)) or abort(404)
            m = request.form.get("method", "cash"); m = m if m in ("cash", "tingg") else "tingg"
            if m == "cash" and cfg("counter_cash") == "0": m = "tingg"
            C.expire_holds(); b = q1("SELECT * FROM bookings WHERE id=?", (b["id"],))
            if b["status"] in ("held", "expired") and C.confirm_booking(b["id"], m, "", session["u"]):
                C.audit(session["u"], f"payment collected at station {b['ref']} K{b['total']:.2f} {m}"); commit(); flash(f"Payment recorded for {b['ref']}. The ticket is now valid and was sent by SMS.", "ok")
            else: flash("This booking can no longer be paid here (seats were released). Sell the seats again.", "err")
            return redirect(url_for("bookings", s=request.form.get("s", "")))
        if request.method == "POST":
            e = C.refund_ticket(int(request.form["ticket"]), float(request.form.get("amount") or 0), request.form.get("reason", "Customer request"), session["u"])
            flash(e or "Refund recorded. Pay the customer back to their mobile money number.", "err" if e else "ok"); return redirect(url_for("bookings", s=s))
        rows = []
        if s:
            like = f"%{s}%"
            rows = q("SELECT * FROM bookings WHERE ref LIKE ? OR phone LIKE ? OR name LIKE ? ORDER BY id DESC LIMIT 40", (like.upper(), like, like))
        else: rows = q("SELECT * FROM bookings WHERE status IN ('paid','refunded') ORDER BY id DESC LIMIT 40")
        det = []
        for b in rows:
            det.append((b, C.trip_info(b["trip_id"]), q("SELECT * FROM tickets WHERE booking_id=? ORDER BY seat", (b["id"],)), C.refund_quote(b) if b["status"] == "paid" else None))
        waiting = q("SELECT * FROM bookings WHERE status='held' AND pay_later=1 ORDER BY expires_at") if not s else []
        waiting = [(b, C.trip_info(b["trip_id"]), q("SELECT seat FROM tickets WHERE booking_id=? ORDER BY seat", (b["id"],))) for b in waiting]
        return render_template("bookings.html", det=det, s=s, waiting=waiting)

    def _items_page(svc):
        if request.method == "POST":
            f = request.form; a = f.get("act")
            if a == "new":
                try:
                    cour = svc == "courier"
                    level = f.get("level") if (cour and f.get("level") in dict(C.parcel_levels("courier"))) else C.parcel_levels(svc)[0][0]
                    code = ("CR" if cour else "PX") + C.code(8); pin = "".join(secrets.choice("0123456789") for _ in range(4))
                    tr = C.trip_info(int(f["trip_id"])) if f.get("trip_id") else None
                    pa, da = (f.get("pickup_addr") or "").strip(), (f.get("deliver_addr") or "").strip()
                    fee = float(f.get("fee") or 0) or C.parcel_quote(f.get("weight"), level, svc, bool(pa), bool(da))
                    pid = ex("INSERT INTO parcels(code,kind,trip_id,sender,sender_phone,receiver,receiver_phone,descr,weight,fee,pay_method,created_at,by_user,level,origin,dest,pin,service,pickup_addr,deliver_addr,value) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             (code, "courier" if cour else f.get("kind", "parcel"), f.get("trip_id") or None, f["sender"], C.norm_phone(f["sender_phone"]), f["receiver"], C.norm_phone(f["receiver_phone"]), f["descr"], float(f.get("weight") or 0), fee,
                              ("cash" if f.get("pay_method") == "cash" and cfg("counter_cash") != "0" else "tingg"), C.NOW(), session["u"], level,
                              (f.get("origin") or (tr["origin"] if tr else "") or cfg("station", "")).strip(), (f.get("dest") or (tr["dest"] if tr else "")).strip(), pin, svc, pa, da, float(f.get("value") or 0)))
                    ex("INSERT INTO parcel_events(parcel_id,status,place,note,by_user,at) VALUES (?,?,?,?,?,?)", (pid, "received", cfg("station", ""), "", session["u"], C.NOW())); commit()
                    p = q1("SELECT * FROM parcels WHERE id=?", (pid,)); link = C.parcel_link(code); what = "courier item" if cour else p["kind"]
                    C.sms(p["receiver_phone"], f"{cfg('company')}: a {what} for you ({code}) is on its way from {p['sender']}. Collection code {pin}. Track: {link}")
                    if p["sender_phone"]: C.sms(p["sender_phone"], f"{cfg('company')}: we received your {what} for {p['receiver']}. Tracking number {code}. Track: {link}")
                    return redirect(url_for("parcel_print", code=code))
                except Exception as e: get_dbrollback(); flash("Could not save: " + str(e)[:100], "err")
            elif a == "bulk" and f.get("trip_id") and f.get("status") in C.PSTAT:
                n = 0
                for p in q("SELECT id FROM parcels WHERE trip_id=? AND COALESCE(service,'parcel')=? AND status NOT IN ('delivered','returned')", (f["trip_id"], svc)): C.parcel_event(p["id"], f["status"], f.get("place", ""), "", session["u"]); n += 1
                flash(f"{n} item(s) updated to: {C.PSTAT[f['status']]}.", "ok")
            return redirect(url_for("courier" if svc == "courier" else "parcels"))
        trips_ = q("""SELECT t.id,t.dep_at,r.origin,r.dest,b.reg FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE t.status IN ('open','closed') AND t.dep_at>=? ORDER BY t.dep_at LIMIT 40""", ((datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M"),))
        s = request.args.get("s", "").strip(); like = f"%{s}%"; st_ = request.args.get("st", "")
        rows = q("SELECT * FROM parcels WHERE COALESCE(service,'parcel')=? AND (?='' OR code LIKE ? OR sender LIKE ? OR receiver LIKE ? OR receiver_phone LIKE ?) AND (?='' OR status=?) ORDER BY id DESC LIMIT 80", (svc, s, like.upper(), like, like, like, st_, st_))
        counts = {r["status"]: r["n"] for r in q("SELECT status, COUNT(*) n FROM parcels WHERE COALESCE(service,'parcel')=? GROUP BY status", (svc,))}
        cour = svc == "courier"
        return render_template("parcels.html", svc=svc, rows=rows, trips=trips_, s=s, st=st_, counts=counts, levels=C.parcel_levels(svc), pstat=C.flow(svc),
                               base=float(cfg("courier_base" if cour else "parcel_base", "30") or 0), perkg=float(cfg("courier_per_kg" if cour else "parcel_per_kg", "8") or 0),
                               pfee=float(cfg("courier_pickup_fee", "30") or 0), dfee=float(cfg("courier_delivery_fee", "40") or 0))

    @app.route("/staff/parcels", methods=["GET", "POST"])
    @staff("cashier")
    def parcels(): return _items_page("parcel")

    @app.route("/staff/courier", methods=["GET", "POST"])
    @staff("cashier")
    def courier(): return _items_page("courier")

    @app.route("/staff/parcel/<code>")
    @staff()
    def parcel_print(code): return render_template("parcel_print.html", p=q1("SELECT * FROM parcels WHERE code=?", (code,)) or abort(404), link=C.parcel_link(code))

    @app.route("/staff/parcel/<code>/manage", methods=["GET", "POST"])
    @staff("cashier")
    def parcel_manage(code):
        p = q1("SELECT * FROM parcels WHERE code=?", (code,)) or abort(404)
        if request.method == "POST":
            f = request.form; a = f.get("act")
            if a == "status" and f.get("status") in C.PSTAT:
                if f["status"] == "delivered":
                    if (f.get("pin", "").strip() != (p["pin"] or "")) and not f.get("override"):
                        flash("The collection code does not match. Ask the receiver for the code in their SMS, or tick that you checked their ID.", "err"); return redirect(url_for("parcel_manage", code=code))
                    C.audit(session["u"], f"{p['service'] or 'parcel'} {code} delivered" + (" (ID checked, no code)" if f.get("override") and f.get("pin", "").strip() != (p["pin"] or "") else ""))
                C.parcel_event(p["id"], f["status"], f.get("place", ""), f.get("note", ""), session["u"]); flash("Updated and the receiver was told by SMS.", "ok")
            elif a == "resend": C.sms(p["receiver_phone"], f"{cfg('company')}: your {p['service'] or 'parcel'} item {code} is {C.PSTAT.get(p['status'], p['status']).lower()}. Collection code {p['pin']}. Track: {C.parcel_link(code)}"); flash("SMS sent.", "ok")
            elif a == "trip": ex("UPDATE parcels SET trip_id=? WHERE id=?", (f.get("trip_id") or None, p["id"])); commit(); flash("Bus changed.", "ok")
            return redirect(url_for("parcel_manage", code=code))
        trips_ = q("""SELECT t.id,t.dep_at,r.origin,r.dest,b.reg FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE t.status IN ('open','closed') AND t.dep_at>=? ORDER BY t.dep_at LIMIT 40""", ((datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M"),))
        return render_template("parcel_manage.html", p=p, svc=p["service"] or "parcel", t=C.trip_info(p["trip_id"]) if p["trip_id"] else None, ev=q("SELECT * FROM parcel_events WHERE parcel_id=? ORDER BY id DESC", (p["id"],)), pstat=C.flow(p["service"] or "parcel"), allstat=C.PSTAT, trips=trips_, link=C.parcel_link(code))

    @app.route("/parcel", methods=["GET", "POST"])
    @app.route("/parcel/<code>")
    def parcel_track(code=""):
        code = (code or request.values.get("c", "")).strip().upper().replace(" ", "")
        p = ev = t = None
        if code:
            if _limited("ptrack:" + (request.remote_addr or "?"), 30, 600): return render_template("msg.html", title="Too many searches", msg="Please wait a few minutes and try again."), 429
            p = q1("SELECT * FROM parcels WHERE code=?", (code,))
            if p: ev = q("SELECT * FROM parcel_events WHERE parcel_id=? ORDER BY id DESC", (p["id"],)); t = C.trip_info(p["trip_id"]) if p["trip_id"] else None
        return render_template("parcel_track.html", code=code, p=p, ev=ev, t=t, pstat=list(C.PSTAT.items()), searched=bool(code))

    @app.route("/staff/reports")
    @staff("cashier")
    def reports():
        f = request.args.get("from") or date.today().replace(day=1).isoformat(); t_ = request.args.get("to") or date.today().isoformat()
        base = "FROM tickets k JOIN bookings b ON b.id=k.booking_id JOIN trips t ON t.id=k.trip_id JOIN routes r ON r.id=t.route_id WHERE k.status IN ('valid','boarded') AND substr(b.created_at,1,10) BETWEEN ? AND ?"
        by_day = q(f"SELECT substr(b.created_at,1,10) d, COUNT(*) n, SUM(k.fare) v, SUM(b.channel='online') online_n FROM tickets k JOIN bookings b ON b.id=k.booking_id WHERE k.status IN ('valid','boarded') AND substr(b.created_at,1,10) BETWEEN ? AND ? GROUP BY d ORDER BY d", (f, t_))
        by_route = q(f"SELECT r.origin||' - '||r.dest x, COUNT(*) n, SUM(k.fare) v {base} GROUP BY x ORDER BY v DESC", (f, t_))
        by_pay = q(f"SELECT b.channel||' / '||COALESCE(b.pay_method,'') x, COUNT(*) n, SUM(k.fare) v {base} GROUP BY x ORDER BY v DESC", (f, t_))
        by_user = q(f"SELECT COALESCE(NULLIF(b.created_by,''),'online') x, COUNT(*) n, SUM(k.fare) v {base} GROUP BY x ORDER BY v DESC", (f, t_))
        ref = q1("SELECT COALESCE(SUM(amount),0) a, COUNT(*) n FROM refunds WHERE substr(created_at,1,10) BETWEEN ? AND ?", (f, t_))
        par = q1("SELECT COALESCE(SUM(fee),0) a, COUNT(*) n FROM parcels WHERE COALESCE(service,'parcel')='parcel' AND substr(created_at,1,10) BETWEEN ? AND ?", (f, t_)); cou = q1("SELECT COALESCE(SUM(fee),0) a, COUNT(*) n FROM parcels WHERE service='courier' AND substr(created_at,1,10) BETWEEN ? AND ?", (f, t_))
        if request.args.get("csv"):
            o = io.StringIO(); w = csv.writer(o); w.writerow(["Date", "Tickets", "Value", "Online tickets"])
            for r in by_day: w.writerow([r["d"], r["n"], r["v"], r["online_n"]])
            return Response(o.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=station-sales.csv"})
        tot = sum(r["v"] or 0 for r in by_day)
        return render_template("reports.html", f=f, t_=t_, by_day=by_day, by_route=by_route, by_pay=by_pay, by_user=by_user, ref=ref, par=par, cou=cou, tot=tot)

    @app.route("/staff/sms")
    @staff()
    def smslog(): return render_template("sms.html", rows=q("SELECT * FROM sms ORDER BY id DESC LIMIT 100"))

    @app.route("/staff/settings", methods=["GET", "POST"])
    @staff()
    def settings():
        if session["role"] != "admin": abort(403)
        keys = [k for k in D.DEFAULTS if k != "api_token"]
        secret = ("tingg_api_key", "tingg_client_secret", "momo_api_key", "momo_subscription_key", "sms_token", "tts_key")
        if request.method == "POST":
            a = request.form.get("act")
            if a == "save":
                for k in keys:
                    v = request.form.get(k)
                    if v is None or (k in secret and v == ""): continue
                    setcfg(k, v.strip())
                commit(); flash("Settings saved.", "ok")
            elif a == "newtoken": setcfg("api_token", secrets.token_urlsafe(24)); commit(); flash("New API token created. Update Powertools with it.", "ok")
            elif a == "user":
                u = request.form.get("username", "").strip().lower(); p = request.form.get("password", "")
                if len(p) < 8 or not u: flash("Username and a password of 8+ characters are required.", "err")
                else:
                    try: ex("INSERT INTO users(username,pw,role,name) VALUES (?,?,?,?)", (u, generate_password_hash(p), request.form.get("role", "cashier"), request.form.get("name", u))); commit(); flash("User added.", "ok")
                    except Exception: get_dbrollback(); flash("That username exists.", "err")
            elif a == "pw":
                p = request.form.get("password", "")
                if len(p) < 8: flash("Password must be 8+ characters.", "err")
                else: ex("UPDATE users SET pw=? WHERE id=?", (generate_password_hash(p), request.form["id"])); commit(); flash("Password changed.", "ok")
            elif a == "toggle" and request.form["id"] != str(q1("SELECT id FROM users WHERE username=?", (session["u"],))["id"]):
                ex("UPDATE users SET active=1-active WHERE id=?", (request.form["id"],)); commit()
            return redirect(url_for("settings"))
        vals = {k: ("" if k in secret and cfg(k) else cfg(k)) for k in keys}
        return render_template("settings.html", vals=vals, users=q("SELECT * FROM users ORDER BY username"), secret_set={k: bool(cfg(k)) for k in secret}, token=cfg("api_token"),
                               default_pw=bool(check_password_hash(q1("SELECT pw FROM users WHERE username='admin'")["pw"], "Admin@123")) if q1("SELECT 1 FROM users WHERE username='admin'") else False)

    # ====================================================== POWERTOOLS PLUG-IN API (read-only, token)
    def api_auth():
        t = request.headers.get("Authorization", "").replace("Bearer ", "") or request.args.get("token", "")
        if not t or not secrets.compare_digest(t, cfg("api_token")): abort(401)


    # ====================================================== BUS GPS TRACKING
    def _age(at):
        try: return int((datetime.now() - datetime.strptime(at, "%Y-%m-%d %H:%M:%S")).total_seconds())
        except Exception: return None

    def _store_ping(bus_id, lat, lng, speed=None, heading=None, src="tracker"):
        if q1("SELECT 1 FROM bus_pos WHERE bus_id=?", (bus_id,)): ex("UPDATE bus_pos SET lat=?,lng=?,speed=?,heading=?,at=?,src=? WHERE bus_id=?", (lat, lng, speed, heading, C.NOW(), src, bus_id))
        else: ex("INSERT INTO bus_pos(bus_id,lat,lng,speed,heading,at,src) VALUES (?,?,?,?,?,?,?)", (bus_id, lat, lng, speed, heading, C.NOW(), src))
        ex("INSERT INTO gps_trail(bus_id,lat,lng,at) VALUES (?,?,?,?)", (bus_id, lat, lng, C.NOW()))
        ex("DELETE FROM gps_trail WHERE bus_id=? AND id NOT IN (SELECT id FROM gps_trail WHERE bus_id=? ORDER BY id DESC LIMIT 300)", (bus_id, bus_id)); commit()

    def _num(v, lo, hi):
        try: x = float(v)
        except (TypeError, ValueError): return None
        return x if lo <= x <= hi else None

    @app.route("/staff/gps", methods=["GET", "POST"])
    @staff()
    def gps_staff():
        if request.method == "POST":
            if session["role"] not in ("admin", "operations", "cashier"): abort(403)
            a = request.form.get("act")
            if a == "busurl":
                u = request.form.get("tracker_url", "").strip()[:300]
                if u and not u.lower().startswith(("http://", "https://")): flash("The tracker link must start with https://", "err"); return redirect(url_for("gps_staff"))
                ex("UPDATE buses SET tracker_url=? WHERE id=?", (u, request.form.get("bus", type=int))); commit(); flash("Saved.", "ok"); return redirect(url_for("gps_staff"))
            tid = request.form.get("trip", type=int)
            t = C.trip_info(tid) or abort(404)
            row = q1("SELECT * FROM gps WHERE trip_id=?", (tid,))
            if a == "start":
                if row: ex("UPDATE gps SET active=1, started_at=?, by_user=? WHERE trip_id=?", (C.NOW(), session["u"], tid))
                else: ex("INSERT INTO gps(trip_id,token,active,started_at,by_user) VALUES (?,?,1,?,?)", (tid, secrets.token_urlsafe(18), C.NOW(), session["u"]))
                C.audit(session["u"], f"GPS tracking opened for trip {tid} ({t['origin']}-{t['dest']} {t['dep_at']})"); flash("Tracking is on. Send the driver link to the driver's phone.", "ok")
            elif a == "stop" and row:
                ex("UPDATE gps SET active=0 WHERE trip_id=?", (tid,)); C.audit(session["u"], f"GPS tracking closed for trip {tid}"); flash("Tracking stopped.", "ok")
            elif a == "newlink" and row:
                ex("UPDATE gps SET token=? WHERE trip_id=?", (secrets.token_urlsafe(18), tid)); flash("New driver link created. The old link no longer works.", "ok")
            commit(); return redirect(url_for("gps_staff"))
        today = date.today().isoformat()
        rows = q("""SELECT t.id, t.dep_at, t.status, r.origin, r.dest, b.reg, g.token, g.active, g.lat, g.lng, g.speed, g.at
                    FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id LEFT JOIN gps g ON g.trip_id=t.id
                    WHERE t.status<>'cancelled' AND substr(t.dep_at,1,10)>=? ORDER BY t.dep_at LIMIT 40""", (( date.today() - timedelta(days=1)).isoformat(),))
        buses_ = q("SELECT b.id, b.reg, b.tracker_url, p.lat, p.lng, p.at, p.src FROM buses b LEFT JOIN bus_pos p ON p.bus_id=b.id WHERE b.active=1 ORDER BY b.reg")
        return render_template("gps_staff.html", rows=rows, buses=buses_, age=_age, tok=cfg("api_token"))

    @app.route("/drive/<token>")
    def drive(token):
        g_ = q1("SELECT * FROM gps WHERE token=?", (token,)) or abort(404)
        t = C.trip_info(g_["trip_id"])
        return render_template("drive.html", g=g_, t=t, token=token)

    @app.route("/drive/<token>/ping", methods=["POST"])
    def drive_ping(token):
        g_ = q1("SELECT * FROM gps WHERE token=?", (token,)) or abort(404)
        if not g_["active"]: return jsonify(ok=False, message="Tracking is closed."), 409
        j = request.get_json(silent=True) or {}
        lat, lng = _num(j.get("lat"), -90, 90), _num(j.get("lng"), -180, 180)
        if lat is None or lng is None: return jsonify(ok=False, message="Bad position."), 400
        if g_["at"] and (_age(g_["at"]) if _age(g_["at"]) is not None else 99) < 3: return jsonify(ok=True, skipped=True)
        bus = q1("SELECT bus_id FROM trips WHERE id=?", (g_["trip_id"],))["bus_id"]
        _store_ping(bus, lat, lng, _num(j.get("speed"), 0, 100), _num(j.get("heading"), 0, 360), "phone")
        ex("UPDATE gps SET lat=?, lng=?, at=? WHERE trip_id=?", (lat, lng, C.NOW(), g_["trip_id"])); commit()
        return jsonify(ok=True)

    @app.route("/drive/<token>/stop", methods=["POST"])
    def drive_stop(token):
        g_ = q1("SELECT * FROM gps WHERE token=?", (token,)) or abort(404)
        ex("UPDATE gps SET active=0 WHERE trip_id=?", (g_["trip_id"],)); commit(); return jsonify(ok=True)

    def _track_data(b):
        t = C.trip_info(b["trip_id"]); bus = q1("SELECT id, tracker_url FROM buses WHERE id=(SELECT bus_id FROM trips WHERE id=?)", (b["trip_id"],))
        p = q1("SELECT * FROM bus_pos WHERE bus_id=?", (bus["id"],))
        pk = q1("SELECT name,lat,lng FROM pickups WHERE id=?", (b["pickup_id"],)) if b["pickup_id"] else None
        age = _age(p["at"]) if p else None
        # tracking is meaningful from 6 hours before departure until 36 hours after
        try: dh = (datetime.now() - datetime.strptime(t["dep_at"][:16], "%Y-%m-%d %H:%M")).total_seconds() / 3600
        except Exception: dh = 0
        window = -6 <= dh <= 36
        out = dict(has=bool(p and p["lat"] is not None), window=window, live=bool(p and age is not None and age < 900 and window), age=age,
                   route=f"{t['origin']} to {t['dest']}", dep=t["dep_at"], reg=t["reg"], pickup=b["pickup"] or "", ext=(bus["tracker_url"] or ""),
                   pickup_pos=(dict(name=pk["name"], lat=pk["lat"], lng=pk["lng"]) if pk and pk["lat"] is not None else None))
        if out["has"] and window:
            out.update(lat=p["lat"], lng=p["lng"], speed=p["speed"],
                       trail=[[r["lat"], r["lng"]] for r in q("SELECT lat,lng FROM gps_trail WHERE bus_id=? ORDER BY id DESC LIMIT 60", (bus["id"],))][::-1])
        return out

    @app.route("/track/<ref>")
    def track(ref):
        b = bk(ref)
        if b["status"] != "paid": return redirect(url_for("pay", ref=ref))
        return render_template("track.html", b=b, t=C.trip_info(b["trip_id"]), d=_track_data(b))

    @app.route("/track/<ref>.json")
    def track_json(ref):
        b = bk(ref)
        if b["status"] != "paid": abort(404)
        return jsonify(_track_data(b))

    @app.route("/api/v1/gps", methods=["POST"])
    def api_gps():
        """For the buses' GPS trackers (or the tracker company's platform): POST {reg, lat, lng, speed, heading} with the bearer token.
        Several buses at once: {"positions": [ {reg, lat, lng, ...}, ... ]}. The key names lat/lng/latitude/longitude and reg/plate/registration are all accepted."""
        api_auth(); j = request.get_json(silent=True) or {}
        items = j["positions"] if isinstance(j.get("positions"), list) else [j]
        done, miss = 0, []
        for it in items[:200]:
            if not isinstance(it, dict): continue
            reg = str(it.get("reg") or it.get("plate") or it.get("registration") or "").strip().upper().replace(" ", "")
            lat = _num(it.get("lat", it.get("latitude")), -90, 90); lng = _num(it.get("lng", it.get("lon", it.get("longitude"))), -180, 180)
            if not reg or lat is None or lng is None: miss.append(reg or "?"); continue
            bus = q1("SELECT id FROM buses WHERE REPLACE(UPPER(reg),' ','')=?", (reg,))
            if not bus: miss.append(reg); continue
            sp = _num(it.get("speed"), 0, 300)
            _store_ping(bus["id"], lat, lng, sp, _num(it.get("heading"), 0, 360), "tracker"); done += 1
        return jsonify(ok=done > 0, saved=done, not_saved=miss), (200 if done else 400)

    @app.route("/api/v1/sales")
    def api_sales():
        """Sales for one day, grouped as the Powertools cashier sheet needs them (route / channel / method)."""
        api_auth(); d = request.args.get("date") or date.today().isoformat()
        lines = q("""SELECT k.code, k.seat, k.pax_name, k.fare, b.ref, b.channel, b.pay_method, b.created_by, b.created_at, r.origin, r.dest, bu.reg, t.dep_at
                     FROM tickets k JOIN bookings b ON b.id=k.booking_id JOIN trips t ON t.id=k.trip_id JOIN routes r ON r.id=t.route_id JOIN buses bu ON bu.id=t.bus_id
                     WHERE k.status IN ('valid','boarded') AND substr(b.created_at,1,10)=? ORDER BY b.created_at""", (d,))
        refunds = q("SELECT booking_id, amount, reason, created_at FROM refunds WHERE substr(created_at,1,10)=?", (d,))
        parcels_ = q("SELECT code, kind, fee, pay_method, created_at FROM parcels WHERE substr(created_at,1,10)=?", (d,))
        tot = sum(l["fare"] for l in lines)
        return jsonify(date=d, currency="ZMW", tickets=[dict(l) for l in lines], refunds=[dict(r) for r in refunds], parcels=[dict(p) for p in parcels_],
                       totals=dict(tickets=tot, online=sum(l["fare"] for l in lines if l["channel"] == "online"), counter=sum(l["fare"] for l in lines if l["channel"] != "online"),
                                   refunds=sum(r["amount"] for r in refunds), parcels=sum(p["fee"] for p in parcels_)))

    @app.route("/api/v1/trips")
    def api_trips():
        api_auth(); d = request.args.get("date") or date.today().isoformat()
        return jsonify([dict(r) for r in q("""SELECT t.id, t.dep_at, t.status, r.origin, r.dest, b.reg, (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('valid','boarded')) sold,
                        (SELECT COALESCE(SUM(fare),0) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('valid','boarded')) value
                        FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE substr(t.dep_at,1,10)=? ORDER BY t.dep_at""", (d,))])



    # ====================================================== BUS LINE-UP (queue of buses per route, linked to trips)
    def lineup_view():
        routes = q("SELECT * FROM routes WHERE active=1 ORDER BY origin,dest")
        out = []
        for r in routes:
            ent = q("""SELECT l.*, b.reg, b.name bus_name, COALESCE(b.capacity,b.rows*b.cols) cap, t.dep_at, t.fare,
                       (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=l.trip_id AND k.status IN ('valid','boarded')) sold,
                       (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=l.trip_id AND k.status='boarded') boarded
                       FROM lineup l JOIN buses b ON b.id=l.bus_id LEFT JOIN trips t ON t.id=l.trip_id
                       WHERE l.route_id=? AND l.status IN ('loading','waiting') ORDER BY (l.status='waiting'), l.sort_key""", (r["id"],))
            out.append((r, ent))
        return out

    @app.route("/staff/lineup", methods=["GET", "POST"])
    @staff()
    def lineup():
        if request.method == "POST":
            if session["role"] not in ("admin", "operations"): abort(403)
            f = request.form; a_ = f.get("act"); me_ = session["u"]
            e = q1("SELECT * FROM lineup WHERE id=?", (f.get("id"),)) if f.get("id") else None
            try:
                if a_ == "add":
                    bus = q1("SELECT * FROM buses WHERE id=? AND active=1", (f["bus_id"],)); rt = q1("SELECT * FROM routes WHERE id=? AND active=1", (f["route_id"],))
                    if not bus or not rt: raise ValueError("Choose a bus and a route.")
                    if q1("SELECT 1 FROM lineup WHERE bus_id=? AND status IN ('waiting','loading')", (bus["id"],)): raise ValueError(f"Bus {bus['reg']} is already in the line-up.")
                    nk = (q1("SELECT COALESCE(MAX(sort_key),0)+1 m FROM lineup")["m"])
                    ex("INSERT INTO lineup(bus_id,route_id,sort_key,note,queued_at,queued_by) VALUES (?,?,?,?,?,?)", (bus["id"], rt["id"], nk, f.get("note", "").strip()[:80], C.NOW(), me_))
                    C.audit(me_, f"line-up: {bus['reg']} joined {rt['origin']}-{rt['dest']}"); commit(); flash(f"{bus['reg']} added at the back of the line.", "ok")
                elif a_ in ("up", "down") and e and e["status"] == "waiting":
                    op, order = ("<", "DESC") if a_ == "up" else (">", "ASC")
                    n = q1(f"SELECT * FROM lineup WHERE route_id=? AND status='waiting' AND sort_key{op}? ORDER BY sort_key {order}", (e["route_id"], e["sort_key"]))
                    if n:
                        ex("UPDATE lineup SET sort_key=? WHERE id=?", (n["sort_key"], e["id"])); ex("UPDATE lineup SET sort_key=? WHERE id=?", (e["sort_key"], n["id"]))
                        C.audit(me_, f"line-up: moved bus id {e['bus_id']} {a_}"); commit()
                elif a_ == "load" and e and e["status"] == "waiting":
                    first = q1("SELECT id FROM lineup WHERE route_id=? AND status='waiting' ORDER BY sort_key", (e["route_id"],))
                    if first["id"] != e["id"] and not (session["role"] == "admin" and f.get("force")): raise ValueError("It is not this bus's turn. Move it to the front or ask an admin to override.")
                    tm = f.get("time", "").strip()
                    if not re.fullmatch(r"\d{2}:\d{2}", tm): raise ValueError("Enter the departure time.")
                    dep = date.today().isoformat() + " " + tm
                    if dep < datetime.now().strftime("%Y-%m-%d %H:%M"): raise ValueError("That departure time has already passed.")
                    if q1("SELECT 1 FROM trips WHERE bus_id=? AND dep_at=? AND status<>'cancelled'", (e["bus_id"], dep)): raise ValueError("This bus already has a trip at that time.")
                    rt = q1("SELECT * FROM routes WHERE id=?", (e["route_id"],))
                    tid = ex("INSERT INTO trips(route_id,bus_id,dep_at,fare,online) VALUES (?,?,?,?,1)", (e["route_id"], e["bus_id"], dep, rt["fare"]))
                    ex("UPDATE lineup SET status='loading', trip_id=? WHERE id=?", (tid, e["id"])); C.audit(me_, f"line-up: called to load trip {tid} at {tm}"); commit()
                    flash(f"Bus called to load. Trip created for {tm}; tickets can now be sold for it.", "ok")
                elif a_ == "depart" and e and e["status"] == "loading":
                    sold = q1("SELECT COUNT(*) c FROM tickets WHERE trip_id=? AND status='valid'", (e["trip_id"],))["c"]
                    ex("UPDATE trips SET status='departed' WHERE id=?", (e["trip_id"],)); ex("UPDATE lineup SET status='departed', closed_at=? WHERE id=?", (C.NOW(), e["id"]))
                    C.audit(me_, f"line-up: departed trip {e['trip_id']} ({sold} not boarded)"); commit()
                    flash("Bus marked as departed." + (f" Warning: {sold} paid ticket(s) were not boarded." if sold else ""), "ok" if not sold else "err")
                elif a_ == "remove" and e and e["status"] in ("waiting", "loading"):
                    if e["status"] == "loading":
                        if q1("SELECT 1 FROM tickets WHERE trip_id=? AND status IN ('valid','boarded')", (e["trip_id"],)): raise ValueError("This bus has paid tickets. Refund them first, then remove it.")
                        ex("UPDATE trips SET status='cancelled' WHERE id=?", (e["trip_id"],))
                    ex("UPDATE lineup SET status='removed', closed_at=? WHERE id=?", (C.NOW(), e["id"])); C.audit(me_, f"line-up: removed entry {e['id']} ({f.get('note','')})"); commit(); flash("Bus removed from the line-up.", "ok")
            except Exception as ex_:
                get_dbrollback(); flash(str(ex_)[:160], "err")
            return redirect(url_for("lineup"))
        done = q("""SELECT l.*, b.reg, r.origin, r.dest FROM lineup l JOIN buses b ON b.id=l.bus_id JOIN routes r ON r.id=l.route_id WHERE l.status='departed' AND substr(l.closed_at,1,10)=? ORDER BY l.closed_at DESC""", (date.today().isoformat(),))
        return render_template("lineup.html", groups=lineup_view(), done=done, buses=q("SELECT * FROM buses WHERE active=1 ORDER BY reg"), routes=q("SELECT * FROM routes WHERE active=1 ORDER BY origin,dest"), now=datetime.now().strftime("%H:%M"))

    @app.route("/assistant/ask", methods=["POST"])
    def assistant_ask():
        if _limited("bot:" + (request.remote_addr or "-"), 60, 600): return jsonify(text="You are sending messages very fast. Please wait a minute and try again."), 429
        d = request.get_json(silent=True) or {}
        C.expire_holds()
        try: ans, st = CB.reply(str(d.get("q", "")), session.get("bot"), [str(x)[:300] for x in (d.get("alts") or [])[:5]])
        except Exception: ans, st = dict(text="Sorry, I could not answer that. Please try again or ask at the station counter."), session.get("bot")
        session["bot"] = {k: v for k, v in (st or {}).items() if k in ("from", "dest", "want", "ref", "ph", "name")}
        said = session.get("said", []); said.append(hashlib.sha1((ans.get("say") or ans.get("text", "")).strip().encode()).hexdigest()[:12]); session["said"] = said[-12:]
        return jsonify(text=ans.get("text", ""), say=ans.get("say", ""), heard=ans.get("heard", ""), links=ans.get("links", []), chips=ans.get("chips", []))

    _SAY = {"greet": lambda: CB._hello() + "! Welcome to " + cfg("company", "Power Tools Logistics") + ". Where would you like to travel today?",
            "listen": lambda: CB._hello() + "! I'm your travel assistant. I'm listening. Where would you like to travel?",
            "listen2": lambda: "I'm listening. Go ahead.",
            "voicetest": lambda: "Hello! This is how I sound. Is this voice friendly enough?",
            "test": lambda: "Hello! The speaker is working. Can you hear me nicely?"}
    _spent = {"day": "", "n": 0}

    @app.route("/assistant/speak", methods=["POST"])
    def assistant_speak():
        """Natural voice. Only speaks the assistant's own replies and fixed lines, never arbitrary text."""
        if not TTS.enabled(): return ("", 204)
        if _limited("tts:" + (request.remote_addr or "-"), 60, 600): return ("", 429)
        d = request.get_json(silent=True) or {}
        if d.get("k") in _SAY: text = _SAY[d["k"]]()
        else:
            text = TTS.clean(str(d.get("t", "")))
            if not text or hashlib.sha1(str(d.get("t", "")).strip().encode()).hexdigest()[:12] not in session.get("said", []): return ("", 403)
        today = date.today().isoformat()
        if _spent["day"] != today: _spent.update(day=today, n=0)
        if _spent["n"] >= int(cfg("tts_daily_cap", "3000") or 3000): return ("", 204)
        try: audio = TTS.synth(TTS.clean(text), os.path.join(os.path.dirname(app.config["DB_PATH"]), "tts"))
        except Exception: return ("", 204)
        _spent["n"] += 1
        return Response(audio, mimetype="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})

    @app.route("/lineup")
    def lineup_board():
        C.expire_holds()
        return render_template("lineup_board.html", groups=[(r, e) for r, e in lineup_view() if e])

    # ====================================================== QR CODES (scan to open booking / any page)
    def full(path): return cfg("public_url").rstrip("/") + path

    @app.route("/r/<slug>")
    def qr_go(slug):
        l = q1("SELECT * FROM qrlinks WHERE slug=? AND active=1", (slug,)) or abort(404)
        ex("UPDATE qrlinks SET scans=scans+1 WHERE id=?", (l["id"],)); commit()
        return redirect(l["target"])

    @app.route("/staff/qr", methods=["GET", "POST"])
    @staff()
    def qr_codes():
        if request.method == "POST":
            a = request.form.get("act")
            if a == "new":
                tgt = request.form.get("target", "").strip(); label = request.form.get("label", "").strip()[:80]
                if tgt.startswith("/") and not tgt.startswith("//"): pass
                elif tgt.lower().startswith(("https://", "http://")): pass
                else: flash("Target must start with / (a page on this site) or http(s)://", "err"); return redirect(url_for("qr_codes"))
                ex("INSERT INTO qrlinks(slug,label,target,created_at) VALUES (?,?,?,?)", (C.code(6).lower(), label or tgt, tgt, C.NOW())); commit(); flash("QR code created.", "ok")
            elif a == "toggle": ex("UPDATE qrlinks SET active=1-active WHERE id=?", (request.form["id"],)); commit()
            elif a == "useaddr":
                if session["role"] != "admin": abort(403)
                setcfg("public_url", request.host_url.rstrip("/")); commit(); flash("QR codes now use this address: " + request.host_url.rstrip("/"), "ok")
            return redirect(url_for("qr_codes"))
        if not q1("SELECT 1 FROM qrlinks"):
            ex("INSERT INTO qrlinks(slug,label,target,created_at) VALUES (?,?,?,?)", ("book", "Book a ticket (main poster)", "/", C.NOW())); commit()
        links = q("SELECT * FROM qrlinks ORDER BY id")
        from .banners import SIZES as banner_sizes
        pu = cfg("public_url").lower(); host = pu.split("//")[-1].split("/")[0].split(":")[0]
        if host in ("localhost", "127.0.0.1", "") : addr = ("bad", "Phones cannot open this address, because it only means this PC. Open this page from the address you want customers to use, then press the button below.")
        elif re.match(r"^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)", host): addr = ("warn", "This is a Wi-Fi address. It works for phones on the same Wi-Fi as this PC (good for testing). Do not print banners with it for the public.")
        elif host.endswith("trycloudflare.com"): addr = ("warn", "This is a temporary internet address and it changes every time you restart. Fine for testing. Do not print banners with it: they would stop working.")
        elif pu.startswith("http://"): addr = ("warn", "This address is not secure (http). Use https for customers.")
        else: addr = ("ok", "This address is permanent and safe to print.")
        return render_template("qr.html", links=links, full=full, banner_sizes=banner_sizes, addr=addr, here=request.host_url.rstrip("/"), routes=q("SELECT * FROM routes WHERE active=1 ORDER BY origin,dest"),
                               trips=q("SELECT t.id,t.dep_at,r.origin,r.dest FROM trips t JOIN routes r ON r.id=t.route_id WHERE t.status='open' AND t.dep_at>=? ORDER BY t.dep_at LIMIT 40", (datetime.now().strftime("%Y-%m-%d %H:%M"),)))

    @app.route("/staff/qr/<slug>.<ext>")
    @staff()
    def qr_file(slug, ext):
        l = q1("SELECT * FROM qrlinks WHERE slug=?", (slug,)) or abort(404)
        buf = io.BytesIO(); obj = segno.make(full("/r/" + slug), error="q")
        if ext == "png": obj.save(buf, kind="png", scale=12, border=3); return Response(buf.getvalue(), mimetype="image/png", headers={"Content-Disposition": f"attachment; filename=qr-{slug}.png"})
        obj.save(buf, kind="svg", scale=10, border=3, xmldecl=False, svgns=True); return Response(buf.getvalue(), mimetype="image/svg+xml", headers={"Content-Disposition": f"attachment; filename=qr-{slug}.svg"})

    @app.route("/staff/qr/<slug>/banner-<kind>.pdf")
    @staff()
    def qr_banner(slug, kind):
        from .banners import SIZES, make_banner
        if kind not in SIZES: abort(404)
        l = q1("SELECT * FROM qrlinks WHERE slug=?", (slug,)) or abort(404)
        route_line = sub = ""
        m = re.match(r"^/\?from=([^&]+)&to=([^&]+)", l["target"])
        if m:
            o, d = unquote(m.group(1)), unquote(m.group(2))
            route_line = f"{o} to {d}"
            r = q1("SELECT MIN(fare) f FROM routes WHERE origin=? AND dest=? AND active=1", (o, d))
            if r and r["f"]: sub = f"Fare from K{float(r['f']):,.0f}"
        pdf = make_banner(kind, full("/r/" + slug), cfg("company"), route_line, sub, motto=cfg("motto"), tingg=(cfg("gateway") == "tingg" or bool(cfg("tingg_service_code"))), logo=os.path.join(app.static_folder, "tingg-logo.png"))
        return Response(pdf, mimetype="application/pdf", headers={"Content-Disposition": f"inline; filename=banner-{slug}-{kind}.pdf"})

    @app.route("/staff/qr/<slug>/poster")
    @staff()
    def qr_poster(slug):
        l = q1("SELECT * FROM qrlinks WHERE slug=?", (slug,)) or abort(404)
        return render_template("qr_poster.html", l=l, url=full("/r/" + slug))

    @app.errorhandler(403)
    def e403(e): return render_template("msg.html", title="Not allowed", msg="Your role does not allow this."), 403
    @app.errorhandler(404)
    def e404(e): return render_template("msg.html", title="Not found", msg="That page or booking does not exist."), 404
    @app.errorhandler(400)
    def e400(e): return render_template("msg.html", title="Please try again", msg=getattr(e, "description", "Bad request")), 400
    @app.errorhandler(401)
    def e401(e): return jsonify(error="unauthorized"), 401

    @app.after_request
    def _hdr(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff"); r.headers.setdefault("X-Frame-Options", "SAMEORIGIN"); r.headers.setdefault("Referrer-Policy", "same-origin")
        return r
    return app
