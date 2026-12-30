import secrets, string, re, json
from datetime import datetime, timedelta
from .db import q, q1, ex, commit, cfg, setcfg, get_db

NOW = lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S")
ALPH = string.ascii_uppercase + string.digits
ALPH = "".join(c for c in ALPH if c not in "O0I1L")

def code(n=8): return "".join(secrets.choice(ALPH) for _ in range(n))

def capacity(bus):
    full = bus["rows"] * bus["cols"]
    cap = bus["capacity"] if "capacity" in bus.keys() else None
    return cap if cap and (bus["rows"] - 1) * bus["cols"] < cap <= full else full

EXTRA_RE = re.compile(r"^EX(\d{1,3})$")

def is_extra(s): return bool(EXTRA_RE.match(s or ""))

def seatname(s):
    m = EXTRA_RE.match(s or "")
    return f"Extra {int(m.group(1))}" if m else s

def overbook_on(online=False):
    """Selling more passengers than the seats (extra / standing places)."""
    return cfg("overbook", "1") != "0" and (not online or cfg("overbook_online", "1") != "0")

def free_seats(t, taken):
    return max(0, int(t["cap"] or 0) - sum(1 for s in taken if not is_extra(s)))

def seat_labels(bus):
    letters = string.ascii_uppercase[: bus["cols"]]
    grid = [[f"{r}{l}" for l in letters] for r in range(1, bus["rows"] + 1)]
    extra = bus["rows"] * bus["cols"] - capacity(bus)      # seats missing from the last row (e.g. door or toilet)
    if extra: grid[-1] = grid[-1][: bus["cols"] - extra]
    return grid

def audit(who, what):
    ex("INSERT INTO audit(at,who,what) VALUES (?,?,?)", (NOW(), who, what))

def norm_phone(p):
    d = re.sub(r"\D", "", p or "")
    if d.startswith("260") and len(d) == 12: return d
    if d.startswith("0") and len(d) == 10: return "26" + d
    if len(d) == 9: return "260" + d
    return ""

def network_of(phone):
    d = norm_phone(phone)[3:5] if norm_phone(phone) else ""
    return {"96": "mtn", "76": "mtn", "86": "mtn", "97": "airtel", "77": "airtel", "87": "airtel", "95": "zamtel", "75": "zamtel"}.get(d, "")

def expire_holds():
    rows = q("SELECT id FROM bookings WHERE status='held' AND expires_at<?", (NOW(),))
    for r in rows:
        for lk in q("SELECT id FROM bookings WHERE link_to=? AND status='held'", (r["id"],)):
            ex("UPDATE bookings SET status='expired' WHERE id=?", (lk["id"],)); ex("UPDATE tickets SET status='expired' WHERE booking_id=? AND status='held'", (lk["id"],))
        ex("UPDATE bookings SET status='expired' WHERE id=?", (r["id"],))
        ex("UPDATE tickets SET status='expired' WHERE booking_id=? AND status='held'", (r["id"],))
        ex("UPDATE payments SET status='failed', note='hold expired' WHERE booking_id=? AND status='pending'", (r["id"],))
    if rows: commit()

def trip_info(tid):
    return q1("""SELECT t.*, r.origin, r.dest, r.duration_min, b.reg, b.amenities, b.name bus_name, b.rows, b.cols, b.aisle_after, b.capacity, COALESCE(b.capacity, b.rows*b.cols) cap
                 FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id WHERE t.id=?""", (tid,))

def taken_seats(tid):
    expire_holds()
    return {r["seat"]: r["status"] for r in q("SELECT seat,status FROM tickets WHERE trip_id=? AND status IN ('held','valid','boarded')", (tid,))}

def sellable(t, online):
    if not t or t["status"] != "open": return "This trip is not open for sale."
    if online and not t["online"]: return "Online sales are closed for this trip."
    if t["dep_at"] < datetime.now().strftime("%Y-%m-%d %H:%M"): return "This trip has already departed."
    return ""

STOPS = {   # usual towns along each road, in order from Lusaka (names only: times differ with traffic)
    "kitwe": ["Chibombo", "Kabwe", "Kapiri Mposhi", "Ndola", "Kitwe"],
    "ndola": ["Chibombo", "Kabwe", "Kapiri Mposhi", "Ndola"],
    "chipata": ["Chongwe", "Rufunsa", "Luangwa Bridge", "Nyimba", "Petauke", "Katete", "Chipata"],
    "nakonde": ["Chibombo", "Kabwe", "Kapiri Mposhi", "Serenje", "Mpika", "Chinsali", "Isoka", "Nakonde"],
    "mpulungu": ["Chibombo", "Kabwe", "Kapiri Mposhi", "Serenje", "Mpika", "Kasama", "Mbala", "Mpulungu"],
    "livingstone": ["Kafue", "Mazabuka", "Monze", "Choma", "Kalomo", "Livingstone"],
}

def usual_stops(origin, dest):
    o, d = (origin or "").strip().lower(), (dest or "").strip().lower()
    if o == "lusaka" and d in STOPS: return list(STOPS[d])
    if d == "lusaka" and o in STOPS: return list(reversed(STOPS[o]))
    return []

def pickup_choices(route_id, dep_at):
    """Stops along the road for this route, in road order. A route with none borrows the reverse route's stops."""
    def fetch(direct):
        cond = "r.origin=pr.origin AND r.dest=pr.dest" if direct else "r.origin=pr.dest AND r.dest=pr.origin"
        return q(f"SELECT p.* FROM pickups p JOIN routes pr ON pr.id=p.route_id JOIN routes r ON {cond} WHERE r.id=? AND p.active=1 ORDER BY (p.offset_min IS NULL), p.offset_min, p.id", (route_id,))
    rows, rev = fetch(True), False
    if not rows: rows, rev = list(reversed(fetch(False))), True
    rt = q1("SELECT origin, dest FROM routes WHERE id=?", (route_id,))
    skip = {(rt["origin"] or "").strip().lower(), (rt["dest"] or "").strip().lower()} if rt else set()
    out = []
    for r in rows:
        if r["name"].strip().lower() in skip: continue     # nobody joins at the bus's own start or end town
        if rev and (r["note"] or "").startswith("Same fare as Intercity"): continue   # 6 Miles and 10 Miles: only for buses leaving Lusaka
        tm = ""
        if r["offset_min"] is not None and not rev:
            tm = (datetime.strptime(dep_at[:16], "%Y-%m-%d %H:%M") + timedelta(minutes=int(r["offset_min"]))).strftime("%H:%M")
        out.append(dict(id=r["id"], name=r["name"], time=tm, note=r["note"] or "", lat=r["lat"], lng=r["lng"], fare=r["fare"]))
    return out

def leg_points(t):
    """Position of each stop along the road in kwacha from the start of this trip: {stop id: amount}. Empty when the stops have no fares."""
    tf = float(t["fare"] or 0); rt = q1("SELECT * FROM routes WHERE id=?", (t["route_id"],))
    if not rt or not tf: return {}
    rows = q("SELECT p.id, p.fare FROM pickups p WHERE p.route_id=? AND p.active=1 AND COALESCE(p.fare,0)>0", (rt["id"],))
    if rows and rt["fare"]: return {r["id"]: float(r["fare"]) * tf / float(rt["fare"]) for r in rows}
    rv = q1("SELECT * FROM routes WHERE lower(origin)=lower(?) AND lower(dest)=lower(?) AND active=1", (rt["dest"], rt["origin"]))
    if rv and rv["fare"]:
        rows = q("SELECT p.id, p.fare FROM pickups p WHERE p.route_id=? AND p.active=1 AND COALESCE(p.fare,0)>0", (rv["id"],))
        return {r["id"]: (float(rv["fare"]) - float(r["fare"])) * tf / float(rv["fare"]) for r in rows}
    return {}

def route_seq(t):
    """The towns this trip passes, in road order, as [(name, amount from the start, key)]; key is 'station', a stop id or 'end'."""
    pts = leg_points(t); ch = pickup_choices(t["route_id"], t["dep_at"])
    mid = sorted(((c["name"], pts[c["id"]], str(c["id"])) for c in ch if c["id"] in pts), key=lambda x: x[1])
    return [(t["origin"], 0.0, "station")] + mid + [(t["dest"], float(t["fare"]), "end")]

def find_leg(seq, o, d):
    """Match a search 'from o to d' against a trip's towns. Returns (board, alight, fare) or None."""
    o, d = (o or "").strip().lower(), (d or "").strip().lower()
    names = [s[0].strip().lower() for s in seq]
    bi = names.index(o) if o in names else (0 if not o else None)
    if bi is None or bi >= len(seq) - 1: return None
    di = None
    for i in range(bi + 1, len(seq)):
        if (not d and i == len(seq) - 1) or names[i] == d: di = i; break
    if di is None: return None
    return seq[bi], seq[di], round(seq[di][1] - seq[bi][1], 2)

def _reach(t, pos):
    """When this bus reaches the point that is `pos` kwacha along its road. With no travel time set, one minute per kwacha of fare is assumed."""
    dep = datetime.strptime(t["dep_at"][:16], "%Y-%m-%d %H:%M"); tot = float(t["fare"]) or 1.0
    mins = int(t["duration_min"] or 0) or int(tot)
    return dep + timedelta(minutes=mins * pos / tot)

def find_connections(o, d, day="", limit=8, counter=False):
    """Two-bus journeys from o to d through a hub town (Lusaka, Kapiri Mposhi...). Returns a list of dicts, earliest first."""
    if not (o and d): return []
    hubs = [h.strip() for h in (cfg("connect_hubs", "Lusaka") or "").split(",") if h.strip()]
    minw = int(cfg("connect_min_wait", "90") or 90); maxw = float(cfg("connect_max_wait_h", "12") or 12) * 60
    disc = max(0.0, min(90.0, float(cfg("through_discount", "10") or 0)))
    rows = q("""SELECT t.*, r.origin, r.dest, r.duration_min, b.reg FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id
                WHERE t.status='open' AND (t.online=1 OR ?) AND t.dep_at>=? ORDER BY t.dep_at LIMIT 600""", (1 if counter else 0, datetime.now().strftime("%Y-%m-%d %H:%M"),))
    trips = []
    for r in rows:
        x = dict(r); x["seq"] = route_seq(x); trips.append(x)
    out = []
    for hub in hubs:
        if hub.lower() in (o.lower(), d.lower()): continue
        A = [(x, find_leg(x["seq"], o, hub)) for x in trips if (not day or x["dep_at"][:10] == day)]
        A = [(x, l) for x, l in A if l]
        B = [(y, find_leg(y["seq"], hub, d)) for y in trips]
        B = [(y, l) for y, l in B if l]
        for a, la in A:
            arr = _reach(a, la[1][1])
            for b, lb in B:
                if b["id"] == a["id"]: continue
                dep_b = datetime.strptime(b["dep_at"][:16], "%Y-%m-%d %H:%M"); gap = (dep_b - arr).total_seconds() / 60
                if gap < minw or gap > maxw: continue
                f1, f2 = la[2], lb[2]; tot = round((f1 + f2) * (100 - disc) / 100)
                out.append(dict(a=a, b=b, la=la, lb=lb, hub=hub, arr=arr.strftime("%H:%M"), arr_next=(arr.date() - datetime.strptime(a["dep_at"][:10], "%Y-%m-%d").date()).days,
                                gap=int(gap), full=round(f1 + f2, 2), total=tot, saved=round(f1 + f2 - tot, 2), disc=disc, est=not int(a["duration_min"] or 0)))
    out.sort(key=lambda z: (z["a"]["dep_at"], z["gap"]))
    return out[:limit]

def create_connection(ta, tb, o, d, hub, seats_a, seats_b, names, name, phone, channel, user=""):
    """Book two linked buses at once with the through-fare discount. Returns (booking of the first bus, error)."""
    a, b = trip_info(ta), trip_info(tb)
    if not a or not b: return None, "Trip not found."
    la, lb = find_leg(route_seq(a), o, hub), find_leg(route_seq(b), hub, d)
    if not la or not lb: return None, "These two buses do not make this journey."
    gap = (datetime.strptime(b["dep_at"][:16], "%Y-%m-%d %H:%M") - _reach(a, la[1][1])).total_seconds() / 60
    if gap < int(cfg("connect_min_wait", "90") or 90): return None, "The second bus leaves too soon after the first arrives."
    if len([s for s in seats_a if s.strip()]) != len([s for s in seats_b if s.strip()]): return None, "Choose the same number of seats on both buses."
    mult = 1 - max(0.0, min(90.0, float(cfg("through_discount", "10") or 0))) / 100
    b1, e = create_booking(ta, seats_a, names, name, phone, channel, user, pickup_id=la[0][2], drop_id=la[1][2], fare_mult=mult, promos_ok=False)
    if e: return None, "First bus: " + e
    b2, e = create_booking(tb, seats_b, names, name, phone, channel, user, pickup_id=lb[0][2], drop_id=lb[1][2], fare_mult=mult, promos_ok=False)
    if e:
        cancel_hold(b1["id"]); return None, "Second bus: " + e
    ex("UPDATE bookings SET link_to=?, total=0, expires_at=? WHERE id=?", (b1["id"], b1["expires_at"], b2["id"]))
    ex("UPDATE bookings SET total=? WHERE id=?", (b1["total"] + b2["total"], b1["id"])); commit()
    return q1("SELECT * FROM bookings WHERE id=?", (b1["id"],)), ""

def create_return(ta, tb, o, d, seats_a, seats_b, names, name, phone, channel, user=""):
    """Book a going bus and a coming-back bus together (a return ticket) with the return discount."""
    a, b = trip_info(ta), trip_info(tb)
    if not a or not b: return None, "Trip not found."
    la, lb = find_leg(route_seq(a), o, d), find_leg(route_seq(b), d, o)
    if not la or not lb: return None, "These two buses do not make this return journey."
    if b["dep_at"] <= a["dep_at"]: return None, "The bus coming back must leave after the bus going."
    if len([s for s in seats_a if s.strip()]) != len([s for s in seats_b if s.strip()]): return None, "Choose the same number of seats going and coming back."
    mult = 1 - max(0.0, min(90.0, float(cfg("return_discount", "5") or 0))) / 100
    b1, e = create_booking(ta, seats_a, names, name, phone, channel, user, pickup_id=la[0][2], drop_id=la[1][2], fare_mult=mult, promos_ok=False)
    if e: return None, "Going bus: " + e
    b2, e = create_booking(tb, seats_b, names, name, phone, channel, user, pickup_id=lb[0][2], drop_id=lb[1][2], fare_mult=mult, promos_ok=False)
    if e:
        cancel_hold(b1["id"]); return None, "Return bus: " + e
    ex("UPDATE bookings SET link_to=?, link_kind='return', total=0, expires_at=? WHERE id=?", (b1["id"], b1["expires_at"], b2["id"]))
    ex("UPDATE bookings SET total=?, link_kind='return' WHERE id=?", (b1["total"] + b2["total"], b1["id"])); commit()
    return q1("SELECT * FROM bookings WHERE id=?", (b1["id"],)), ""

def move_booking(bid, target, by="", kind="staff", fee=0.0, seats=None, note="", online=False):
    """Move a booking (all its passengers) to another trip on the same route. Keeps the same seats when they are free, otherwise picks free ones.
    Returns (booking, error)."""
    b = q1("SELECT * FROM bookings WHERE id=?", (bid,))
    if not b or b["status"] not in ("paid", "held"): return None, "Only paid bookings can be moved."
    tks = q("SELECT * FROM tickets WHERE booking_id=? AND status IN ('held','valid','boarded') ORDER BY id", (bid,))
    if not tks: return None, "This booking has no active tickets."
    if any(k["status"] == "boarded" for k in tks): return None, "A passenger has already boarded, so this booking cannot be moved."
    t, nt = trip_info(b["trip_id"]), trip_info(int(target or 0))
    if not nt: return None, "Choose the bus to move to."
    if nt["id"] == t["id"]: return None, "Choose a different bus."
    if nt["route_id"] != t["route_id"]: return None, "A booking can only move to a bus on the same route."
    e = sellable(nt, online)
    if e: return None, e
    taken = taken_seats(nt["id"]); labels = [x for row in seat_labels(nt) for x in row]; free = [x for x in labels if x not in taken]
    n = len(tks)
    if seats:
        seats = [s.strip().upper() for s in seats if s.strip()]
        if len(seats) != n or len(set(seats)) != n: return None, f"Choose exactly {n} different seat(s)."
        if any(s not in free for s in seats): return None, "One of those seats is not free on that bus."
    else:
        seats = []
        for k in tks:
            if k["seat"] in free and k["seat"] not in seats: seats.append(k["seat"])
        for x in free:
            if len(seats) >= n: break
            if x not in seats: seats.append(x)
        if len(seats) < n: return None, "That bus does not have enough free seats."
        # keep each passenger on the old seat number when it is free, otherwise hand out the remaining seats in order
        keep = {k["id"]: k["seat"] for k in tks if k["seat"] in seats}; rest = [x for x in seats if x not in keep.values()]
        seats = [keep.get(k["id"]) or rest.pop(0) for k in tks]
    for k, s_ in zip(tks, seats): ex("UPDATE tickets SET trip_id=?, seat=? WHERE id=?", (nt["id"], s_, k["id"]))
    ex("UPDATE bookings SET trip_id=? WHERE id=?", (nt["id"], bid))
    try:                                   # the boarding station time follows the new departure
        chs = pickup_choices(nt["route_id"], nt["dep_at"]); m = next((c_ for c_ in chs if b["pickup_id"] and c_["id"] == b["pickup_id"]), None)
        if m: ex("UPDATE bookings SET pickup_time=? WHERE id=?", (m["time"], bid))
        elif b["pickup"] and b["pickup"] == (cfg("station") or "Bus station"): ex("UPDATE bookings SET pickup_time=? WHERE id=?", (nt["dep_at"][11:16], bid))
    except Exception: pass
    ex("INSERT INTO moves(booking_id,from_trip,to_trip,kind,fee,by_user,note,created_at) VALUES (?,?,?,?,?,?,?,?)", (bid, t["id"], nt["id"], kind, float(fee or 0), by, note[:200], NOW()))
    audit(by or "passenger", f"booking {b['ref']} {kind} move trip {t['id']} -> {nt['id']} seats {','.join(seats)} fee K{float(fee or 0):.2f}")
    commit()
    return q1("SELECT * FROM bookings WHERE id=?", (bid,)), ""

def leg_fare(t, board, drop):
    """Fare for one seat from where the passenger gets on to where they get off. Returns (fare, error)."""
    tf = float(t["fare"]); pts = leg_points(t); board = str(board or ""); drop = str(drop or "")
    b = pts.get(int(board), 0.0) if board.isdigit() else 0.0
    if not drop or drop == "end": d = tf
    elif drop.isdigit() and int(drop) in pts: d = pts[int(drop)]
    else: return None, "Choose where you want to get off."
    if d <= b + 0.5: return None, "Your drop-off must be further along the road than where you get on."
    return round(d - b, 2), ""

def promos_active(route_id=None):
    """Offers that can be used today (dicts with a ready-to-show badge, route text and end date)."""
    today = datetime.now().strftime("%Y-%m-%d"); out = []
    for p in q("SELECT p.*, r.origin o, r.dest d FROM promos p LEFT JOIN routes r ON r.id=p.route_id WHERE p.active=1 AND (IFNULL(p.starts,'')='' OR p.starts<=?) AND (IFNULL(p.ends,'')='' OR p.ends>=?) ORDER BY p.id DESC", (today, today)):
        p = dict(p)
        if route_id is not None and p["route_id"] and int(p["route_id"]) != int(route_id): continue
        if p["max_uses"] and promo_used(p["id"]) >= int(p["max_uses"]): continue
        v = float(p["value"] or 0)
        p["badge"] = (f"{v:g}% OFF" if p["kind"] == "pct" else f"{cfg('currency','K')}{v:g} OFF")
        p["where"] = f"{p['o']} to {p['d']}" if p["route_id"] and p["o"] else "All routes"
        try: p["until"] = datetime.strptime(p["ends"], "%Y-%m-%d").strftime("%d %b %Y") if p["ends"] else ""
        except Exception: p["until"] = ""
        p["code"] = (p["code"] or "").strip().upper()
        out.append(p)
    return out

def promo_used(pid):
    return q1("SELECT COUNT(*) c FROM bookings WHERE promo_id=? AND status NOT IN ('expired','cancelled')", (pid,))["c"]

def promo_per_seat(p, fare):
    d = fare * float(p["value"] or 0) / 100.0 if p["kind"] == "pct" else float(p["value"] or 0)
    return round(max(0.0, min(d, fare)), 2)

def promo_pick(code, route_id, fare, nseats):
    """Returns (promo or None, error text). A typed code must be valid; with no code the best automatic offer is used."""
    code = (code or "").strip().upper()
    cands = [p for p in promos_active(route_id) if nseats >= int(p["min_seats"] or 1)]
    if code:
        m = [p for p in cands if p["code"] == code]
        if not m: return None, "That promo code is not valid for this trip, or the offer has ended."
        return m[0], ""
    auto = [p for p in cands if not p["code"]]
    return (max(auto, key=lambda p: promo_per_seat(p, fare)), "") if auto else (None, "")

def create_booking(tid, seats, names, name, phone, channel, user="", pickup_id=None, pickup_text="", drop_id=None, fare_mult=1.0, promo_code="", promos_ok=True):
    """Reserve seats. Returns (booking_row, error)."""
    t = trip_info(tid); err = sellable(t, channel == "online")
    if err: return None, err
    seats = [s.strip().upper() for s in seats if s.strip()]
    if not seats: return None, "Choose at least one seat."
    if len(set(seats)) != len(seats): return None, "Duplicate seats selected."
    if len(seats) > int(cfg("max_seats", "6")): return None, f"You can book at most {cfg('max_seats','6')} seats at a time."
    valid = {s for row in seat_labels(t) for s in row}
    if any(s not in valid and not is_extra(s) for s in seats): return None, "Unknown seat."
    xs = [s for s in seats if is_extra(s)]
    if xs:
        if not overbook_on(channel == "online"): return None, "All seats are taken. Extra places are not on sale for this trip."
        mx = int(cfg("overbook_max", "0") or 0)
        if mx:
            now_x = q1("SELECT COUNT(*) c FROM tickets WHERE trip_id=? AND seat LIKE 'EX%' AND status IN ('held','valid','boarded')", (tid,))["c"]
            if now_x + len(xs) > mx: return None, f"Only {max(0, mx - now_x)} extra place(s) are left on this trip."
    ph = norm_phone(phone)
    if not ph: return None, "Enter a valid Zambian phone number, for example 0971234567."
    pk = pkt = ""; pkid = None
    chs = pickup_choices(t["route_id"], t["dep_at"])
    sel = str(pickup_id or "")
    if sel == "station": pk, pkt = (cfg("station") or "Bus station"), t["dep_at"][11:16]
    elif sel == "custom":
        txt = " ".join((pickup_text or "").split())[:80]
        if len(txt) < 3: return None, "Type the place along the road where you want to be picked up."
        pk, pkt = "Along the road: " + txt, ""
    elif sel:
        m = next((c for c in chs if str(c["id"]) == sel), None)
        if not m: return None, "Choose where you want to be picked up."
        pk, pkt, pkid = m["name"], m["time"], m["id"]
    elif channel == "online": return None, "Choose where you want to be picked up."
    fare, ferr = leg_fare(t, pickup_id if (str(pickup_id or "").isdigit()) else "", drop_id)
    if ferr: return None, ferr
    fare = round(fare * fare_mult, 2)
    promo = None; per = 0.0
    if promos_ok and channel == "online":
        promo, perr = promo_pick(promo_code, t["route_id"], fare, len(seats))
        if perr: return None, perr
        if promo: per = promo_per_seat(promo, fare)
    elif (promo_code or "").strip() and channel == "online": return None, "Promo codes cannot be used on connecting or return tickets."
    full_fare = fare; fare = round(fare - per, 2)
    dname = ""; did = None
    if str(drop_id or "").isdigit():
        dr = q1("SELECT id, name FROM pickups WHERE id=?", (int(drop_id),))
        if dr: dname, did = dr["name"], dr["id"]
    ref = code(7); mins = int(cfg("hold_minutes", "10"))
    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        expire_holds_inline(db)
        bid = db.execute("INSERT INTO bookings(ref,trip_id,name,phone,channel,status,total,expires_at,created_at,created_by,pickup,pickup_time,pickup_id,drop_name,drop_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (ref, tid, (name or "").strip()[:80], ph, channel, "held", fare * len(seats),
                          (datetime.now() + timedelta(minutes=mins)).strftime("%Y-%m-%d %H:%M:%S"), NOW(), user, pk, pkt, pkid, dname, did)).lastrowid
        for i, s in enumerate(seats):
            pn = (names[i] if i < len(names) and names[i].strip() else name or "").strip()[:80]
            db.execute("INSERT INTO tickets(booking_id,trip_id,seat,pax_name,code,status,fare) VALUES (?,?,?,?,?,?,?)",
                       (bid, tid, s, pn, code(10), "held", fare))
        if promo: db.execute("UPDATE bookings SET promo_id=?, discount=? WHERE id=?", (promo["id"], round(per * len(seats), 2), bid))
        db.commit()
    except Exception as e:
        db.rollback()
        return None, "Sorry, one of those seats was just taken. Please choose again."
    return q1("SELECT * FROM bookings WHERE id=?", (bid,)), ""

def reserve_pay_later(b):
    """Keep the seats without payment until shortly before departure. Returns an error text or None."""
    if cfg("pay_later", "1") != "1": return "Paying at the station is not offered. Please pay now."
    t = trip_info(b["trip_id"])
    cut = int(cfg("pay_later_cutoff_min", "60") or 60)
    try: limit = datetime.strptime(t["dep_at"][:16], "%Y-%m-%d %H:%M") - timedelta(minutes=cut)
    except Exception: return "Cannot reserve this trip. Please pay now."
    if limit < datetime.now() + timedelta(minutes=15): return f"This bus leaves too soon to reserve. Please pay now, or come to the station at least {cut} minutes before departure."
    mx = int(cfg("pay_later_max", "2") or 2)
    n = q1("SELECT COUNT(*) c FROM bookings WHERE phone=? AND pay_later=1 AND status='held' AND id<>?", (b["phone"], b["id"]))["c"]
    if n >= mx: return f"You already have {n} reservations waiting to be paid. Please pay for them first."
    ex("UPDATE bookings SET pay_later=1, expires_at=? WHERE id=?", (limit.strftime("%Y-%m-%d %H:%M:%S"), b["id"])); commit()
    when = limit.strftime("%d %b %H:%M")
    sms(b["phone"], f"{cfg('company')}: seats reserved, ref {b['ref']}. Pay at {cfg('station')} (cash or Tingg) before {when} or they are released. Ticket: {cfg('public_url').rstrip('/')}/pay/{b['ref']}")
    return None

def expire_holds_inline(db):
    for r in db.execute("SELECT id FROM bookings WHERE status='held' AND expires_at<?", (NOW(),)).fetchall():
        db.execute("UPDATE bookings SET status='expired' WHERE id=?", (r["id"],))
        db.execute("UPDATE tickets SET status='expired' WHERE booking_id=? AND status='held'", (r["id"],))

def assign_serials():
    """Give every paid ticket its own sequential serial number (never reused)."""
    rows = q("SELECT id FROM tickets WHERE serial IS NULL AND status IN ('valid','boarded') ORDER BY id")
    if not rows: return
    n = max(int(cfg("serial_next", "1") or 1), (q1("SELECT COALESCE(MAX(serial),0)+1 n FROM tickets")["n"]))
    for r in rows:
        ex("UPDATE tickets SET serial=? WHERE id=?", (n, r["id"])); n += 1
    setcfg("serial_next", str(n))

def confirm_booking(bid, method, ext_ref="", who=""):
    b = q1("SELECT * FROM bookings WHERE id=?", (bid,))
    if not b: return False
    if b["status"] == "paid": return True
    if b["status"] != "held":
        # paid after the hold lapsed: try to re-take the seats
        if b["status"] == "expired":
            try:
                ex("UPDATE tickets SET status='valid' WHERE booking_id=? AND status='expired'", (bid,))
            except Exception:
                get_db().rollback(); return False
        else:
            return False
    ex("UPDATE tickets SET status='valid' WHERE booking_id=? AND status IN ('held','expired')", (bid,))
    ex("UPDATE bookings SET status='paid', pay_method=? WHERE id=?", (method, bid))
    for lk in q("SELECT id FROM bookings WHERE link_to=?", (bid,)):
        ex("UPDATE tickets SET status='valid' WHERE booking_id=? AND status IN ('held','expired')", (lk["id"],))
        ex("UPDATE bookings SET status='paid', pay_method=? WHERE id=?", (method, lk["id"]))
    ex("UPDATE payments SET status='success', ext_ref=COALESCE(NULLIF(?,''),ext_ref) WHERE booking_id=? AND status='pending'", (ext_ref, bid))
    assign_serials()
    commit()
    send_ticket_sms(bid)
    return True

def cancel_hold(bid):
    ex("UPDATE bookings SET status='cancelled' WHERE id=? AND status='held'", (bid,))
    ex("UPDATE tickets SET status='cancelled' WHERE booking_id=? AND status='held'", (bid,))
    commit()

def refund_quote(b):
    t = trip_info(b["trip_id"])
    paid_valid = q1("SELECT COALESCE(SUM(fare),0) s FROM tickets WHERE booking_id=? AND status='valid'", (b["id"],))["s"]
    hrs = (datetime.strptime(t["dep_at"], "%Y-%m-%d %H:%M") - datetime.now()).total_seconds() / 3600
    pct = float(cfg("refund_pct", "90")) if hrs >= float(cfg("refund_cutoff_hours", "2")) else 0.0
    return round(paid_valid * pct / 100, 2), paid_valid, pct

def refund_ticket(tid_ticket, amount, reason, user):
    tk = q1("SELECT * FROM tickets WHERE id=?", (tid_ticket,))
    if not tk or tk["status"] != "valid": return "Only a valid, unboarded ticket can be refunded."
    b = q1("SELECT * FROM bookings WHERE id=?", (tk["booking_id"],))
    amount = max(0.0, min(float(amount), tk["fare"]))
    ex("UPDATE tickets SET status='refunded' WHERE id=?", (tid_ticket,))
    ex("UPDATE bookings SET refunded=refunded+? WHERE id=?", (amount, b["id"]))
    ex("INSERT INTO refunds(booking_id,amount,reason,by_user,created_at) VALUES (?,?,?,?,?)", (b["id"], amount, reason[:200], user, NOW()))
    left = q1("SELECT COUNT(*) c FROM tickets WHERE booking_id=? AND status IN ('valid','boarded')", (b["id"],))["c"]
    if not left: ex("UPDATE bookings SET status='refunded' WHERE id=?", (b["id"],))
    audit(user, f"refund ticket {tk['code']} K{amount:.2f} ({reason})"); commit()
    sms(b["phone"], f"{cfg('company')}: ticket {tk['seat']} cancelled. Refund K{amount:,.2f} will be sent to this number. Ref {b['ref']}.")
    return ""

def sms(to, body):
    if not to or str(to).endswith('970000000'): return       # counter sale with no phone number: nothing to send
    mode = cfg("sms_mode", "outbox"); status, info = "queued", ""
    if mode == "http" and cfg("sms_url"):
        try:
            import requests
            r = requests.post(cfg("sms_url"), json={"to": to, "message": body, "sender": cfg("sms_sender")},
                              headers={"Authorization": "Bearer " + cfg("sms_token")}, timeout=10)
            status, info = ("sent" if r.ok else "failed"), f"HTTP {r.status_code}"
        except Exception as e:
            status, info = "failed", str(e)[:150]
    ex("INSERT INTO sms(to_no,body,status,created_at,info) VALUES (?,?,?,?,?)", (to, body, status, NOW(), info)); commit()

def send_ticket_sms(bid):
    b = q1("SELECT * FROM bookings WHERE id=?", (bid,)); t = trip_info(b["trip_id"])
    seats = ",".join(seatname(r["seat"]) for r in q("SELECT seat FROM tickets WHERE booking_id=? AND status='valid'", (bid,)))
    nxt = ""
    lk = q1("SELECT * FROM bookings WHERE link_to=?", (bid,))
    if lk:
        t2 = trip_info(lk["trip_id"]); s2 = ",".join(seatname(r["seat"]) for r in q("SELECT seat FROM tickets WHERE booking_id=? AND status='valid'", (lk["id"],)))
        nxt = f" {'RETURN' if lk['link_kind'] == 'return' else 'THEN'} {t2['origin']}-{t2['dest']} {t2['dep_at']}, bus {t2['reg']}, seat {s2}."
    sms(b["phone"], f"{cfg('company')} ticket {b['ref']}: {t['origin']}-{t['dest']} {t['dep_at']}, bus {t['reg']}, seat {seats}. Show this SMS at the gate.{nxt}{(' Boarding station: ' + b['pickup'] + (' ' + b['pickup_time'] if b['pickup_time'] else '') + '.') if b['pickup'] else ''}{(' Get off at ' + b['drop_name'] + '.') if b['drop_name'] else ''} Show: {cfg('public_url').rstrip('/')}/t/{b['ref']}")


# ---------------- parcels (carried on the buses) and courier (door to door) ----------------
PARCEL_FLOW = [("received", "Received at the station"), ("loaded", "Loaded on the bus"), ("in_transit", "On the way"), ("arrived", "Arrived, ready for collection"), ("delivered", "Collected by the receiver"), ("returned", "Returned to the sender")]
COURIER_FLOW = [("received", "Booked and received"), ("collected", "Collected from the sender"), ("loaded", "Loaded on the bus"), ("in_transit", "On the way"), ("arrived", "Arrived at the destination station"),
                ("out", "Out for delivery"), ("attempted", "Delivery attempted, receiver not available"), ("delivered", "Delivered"), ("returned", "Returned to the sender")]
PSTAT = dict(COURIER_FLOW + PARCEL_FLOW)
def flow(service): return COURIER_FLOW if service == "courier" else PARCEL_FLOW

def parcel_levels(service="courier"):
    if service != "courier": return [("Standard", 1.0)]
    out = []
    for part in (cfg("courier_levels", "Standard=1") or "Standard=1").split(","):
        if not part.strip(): continue
        n, _, m = part.partition("=")
        try: out.append((n.strip(), float(m or 1)))
        except ValueError: out.append((n.strip(), 1.0))
    return out or [("Standard", 1.0)]

def parcel_quote(weight, level="Standard", service="parcel", pickup=False, deliver=False):
    try: w = max(0.0, float(weight or 0))
    except ValueError: w = 0.0
    if service == "courier":
        mult = dict(parcel_levels("courier")).get(level, 1.0)
        v = (float(cfg("courier_base", "60") or 0) + float(cfg("courier_per_kg", "12") or 0) * w) * mult
        if pickup: v += float(cfg("courier_pickup_fee", "30") or 0)
        if deliver: v += float(cfg("courier_delivery_fee", "40") or 0)
        return round(v, 2)
    return round(float(cfg("parcel_base", "30") or 0) + float(cfg("parcel_per_kg", "8") or 0) * w, 2)

def parcel_link(code): return cfg("public_url").rstrip("/") + "/parcel/" + code

def parcel_event(pid, status, place="", note="", by=""):
    """Record a step in an item's journey, update its status and tell the receiver (and the sender when it is delivered or returned)."""
    p = q1("SELECT * FROM parcels WHERE id=?", (pid,))
    if not p or status not in PSTAT: return None
    ex("INSERT INTO parcel_events(parcel_id,status,place,note,by_user,at) VALUES (?,?,?,?,?,?)", (pid, status, (place or "")[:80], (note or "")[:200], by, NOW()))
    ex("UPDATE parcels SET status=?, place=? WHERE id=?", (status, (place or "")[:80], pid))
    if status == "delivered": ex("UPDATE parcels SET delivered_at=? WHERE id=?", (NOW(), pid))
    commit()
    co, link = cfg("company"), parcel_link(p["code"]); where = f" at {place}" if place else ""; what = "courier item" if p["service"] == "courier" else "parcel"
    t = trip_info(p["trip_id"]) if p["trip_id"] else None
    msg_r = {"collected": f"{co}: we collected your {what} {p['code']} from {p['sender']}. Track: {link}",
             "loaded": (f"{co}: your {what} {p['code']} is loaded on the {t['origin']}-{t['dest']} bus of {t['dep_at']}. Track: {link}" if t else f"{co}: your {what} {p['code']} is loaded on the bus. Track: {link}"),
             "in_transit": f"{co}: your {what} {p['code']} is on the way. Track: {link}",
             "arrived": f"{co}: your {what} {p['code']} has arrived{where}. " + (f"We will deliver it to you. Collection code {p['pin']}." if p["deliver_addr"] else f"Collect it with code {p['pin']} and your ID.") + f" Track: {link}",
             "out": f"{co}: your {what} {p['code']} is out for delivery. Give the rider code {p['pin']}. Track: {link}",
             "attempted": f"{co}: we tried to deliver {what} {p['code']} but could not reach you. Please call us. Track: {link}",
             "delivered": f"{co}: {what} {p['code']} was delivered. Thank you.",
             "returned": f"{co}: {what} {p['code']} is being returned to the sender."}.get(status)
    if msg_r and p["receiver_phone"]: sms(p["receiver_phone"], msg_r)
    if status in ("delivered", "returned", "attempted") and p["sender_phone"]:
        sms(p["sender_phone"], f"{co}: {what} {p['code']} to {p['receiver']}: {PSTAT[status].lower()}.")
    return p
