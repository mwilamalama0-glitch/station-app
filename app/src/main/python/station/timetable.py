"""The departure time slots. Every day the system makes sure the next two weeks of trips exist at these times,
so every phone and every browser always has trips to book. Nothing already there is changed or duplicated.

Mpulungu: 1 bus at 19:00, from both ends.   Nakonde: 2 buses, 10:30 and 19:00, from both ends.
Chipata: 03:00, 07:00 and 12:30.            The 18:00 bus goes on to Mfuwe.
Switch it off with the setting 'timetable_auto' = 0.
"""
import sqlite3
from datetime import datetime, timedelta

DAYS = 14
SLOTS = [
    ("Lusaka", "Mpulungu", "19:00"), ("Mpulungu", "Lusaka", "19:00"),
    ("Lusaka", "Nakonde", "10:30"), ("Lusaka", "Nakonde", "19:00"),
    ("Nakonde", "Lusaka", "10:30"), ("Nakonde", "Lusaka", "19:00"),
    ("Lusaka", "Chipata", "03:00"), ("Lusaka", "Chipata", "07:00"), ("Lusaka", "Chipata", "12:30"),
    ("Chipata", "Lusaka", "03:00"), ("Chipata", "Lusaka", "07:00"), ("Chipata", "Lusaka", "12:30"),
    ("Lusaka", "Mfuwe", "18:00"), ("Mfuwe", "Lusaka", "18:00"),
]
TIMES = sorted({s[2] for s in SLOTS})
_last = {"day": None}


def ensure(db_path, days=DAYS, force=False):
    """Creates the missing trips. Safe to call often: it only does work once a day (or when forced)."""
    today = datetime.now().strftime("%Y-%m-%d")
    if not force and _last["day"] == today:
        return 0
    made = 0
    try:
        con = sqlite3.connect(db_path, timeout=10)
        try:
            on = con.execute("SELECT v FROM settings WHERE k='timetable_auto'").fetchone()
            if on and str(on[0]).strip() in ("0", "off", "no"):
                _last["day"] = today
                return 0
            for o, d, hm in SLOTS:        # make sure the return routes exist too
                if not con.execute("SELECT 1 FROM routes WHERE lower(origin)=? AND lower(dest)=?", (o.lower(), d.lower())).fetchone():
                    base = con.execute("SELECT fare FROM routes WHERE lower(origin)=? AND lower(dest)=?", (d.lower(), o.lower())).fetchone()
                    if base:
                        con.execute("INSERT INTO routes(origin,dest,fare,duration_min) VALUES (?,?,?,0)", (o, d, base[0]))
            buses = [r[0] for r in con.execute("SELECT id FROM buses WHERE active=1 ORDER BY id")]
            if not buses:
                return 0
            now = datetime.now()
            for dd in range(days + 1):
                day = (now + timedelta(days=dd)).strftime("%Y-%m-%d")
                used = {r[0] for r in con.execute("SELECT bus_id FROM trips WHERE substr(dep_at,1,10)=?", (day,))}
                k = (int(now.strftime("%j")) + dd) * 3
                for o, d, hm in SLOTS:
                    dep = f"{day} {hm}"
                    if dep < now.strftime("%Y-%m-%d %H:%M"):
                        continue
                    r = con.execute("SELECT id, fare FROM routes WHERE lower(origin)=? AND lower(dest)=? AND active=1", (o.lower(), d.lower())).fetchone()
                    if not r:
                        continue
                    if con.execute("SELECT 1 FROM trips WHERE route_id=? AND dep_at=?", (r[0], dep)).fetchone():
                        continue
                    free = [b for b in buses if b not in used] or buses
                    bus = free[k % len(free)]; k += 1; used.add(bus)
                    con.execute("INSERT INTO trips(route_id,bus_id,dep_at,fare,online) VALUES (?,?,?,?,1)", (r[0], bus, dep, r[1]))
                    made += 1
            con.commit()
            _last["day"] = today
        finally:
            con.close()
    except Exception:
        pass
    return made
