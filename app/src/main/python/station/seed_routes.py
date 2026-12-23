"""One-time set-up of the main routes and the stops along them, with fares, from the 2026 fare charts.

The buses go to four places: Mfuwe, Chipata, Mpulungu and Nakonde (and back from Nakonde). Every other town on the
charts is a stop on the way from Lusaka, so it is added under "Stations along the route" with its fare from Lusaka,
not as a route of its own. Routes you already have are kept, and so are fares you changed. The routes that the
earlier 40-route update added (for example Lusaka to Kasama) are removed again when no trip uses them.
Runs once and can never stop the system from starting.
"""
import sqlite3

KEY = "seed_main_routes_2026_12"
OLD_KEY = "seed_fare_routes_2026_12"
DATA = {'routes': [['Lusaka', 'Mfuwe', 525], ['Lusaka', 'Chipata', 470], ['Lusaka', 'Mpulungu', 620], ['Lusaka', 'Nakonde', 620], ['Nakonde', 'Lusaka', 600]], 'stops': {'Lusaka|Mfuwe': [('Kacholola', 370), ('Nyimba', 400), ('Petauke', 435), ('Sinda', 450), ('Katete', 460), ('Chipata', 470), ('Gondar', 470), ('Chipalamba', 475), ('Mambwe', 485)], 'Lusaka|Chipata': [('Kacholola', 370), ('Nyimba', 400), ('Petauke', 435), ('Sinda', 450), ('Katete', 460)], 'Lusaka|Nakonde': [('Mkushi', 420), ('Mukando', 460), ('Serenje', 460), ("Shiwa Ng'andu", 530), ('Matumbo', 535), ('Chinsali', 545), ('Isoka', 570)], 'Lusaka|Mpulungu': [('Mkushi', 420), ('Chansa', 450), ('Chitambo', 460), ('Mukando', 460), ('Serenje', 460), ('Munuga', 470), ('Chilonga', 480), ('Mpika', 480), ('Mempo', 500), ('Chalebesa', 550), ('Kasama', 550), ('Mutamba', 550), ('Nseluka', 570), ('Nondo', 590), ('Senga Hill', 595), ('Mbala', 605)]}}
OLD40 = [['lusaka', 'mfuwe'], ['lusaka', 'mambwe'], ['lusaka', 'chipalamba'], ['lusaka', 'gondar'], ['lusaka', 'chipata'], ['lusaka', 'katete'], ['lusaka', 'petauke'], ['lusaka', 'sinda'], ['lusaka', 'nyimba'], ['lusaka', 'kacholola'], ['lusaka', 'mpulungu'], ['lusaka', 'mbala'], ['lusaka', 'senga/hill'], ['lusaka', 'nondo'], ['lusaka', 'nseluka'], ['lusaka', 'kasama'], ['lusaka', 'mutamba'], ['lusaka', 'chalebesa'], ['lusaka', 'mempo'], ['lusaka', 'chilonga'], ['lusaka', 'mpika'], ['lusaka', 'munuga/q'], ['lusaka', 'chitambo'], ['lusaka', 'chansa'], ['lusaka', 'mukando'], ['lusaka', 'serenje'], ['lusaka', 'mkushi'], ['lusaka', "shiwa ng'andu"], ['lusaka', 'matumbo'], ['lusaka', 'chinsali'], ['lusaka', 'isoka'], ['lusaka', 'nakonde'], ['nakonde', 'isoka'], ['nakonde', 'chinsali'], ['nakonde', 'mukando'], ['nakonde', 'serenje'], ['nakonde', 'mkushi'], ['nakonde', 'kapiri'], ['nakonde', 'kabwe'], ['nakonde', 'lusaka']]
KEEP = {("lusaka", "mfuwe"), ("lusaka", "chipata"), ("lusaka", "mpulungu"), ("lusaka", "nakonde"), ("nakonde", "lusaka")}
CODES = {"kitwe": "15528", "chipata": "16840", "nakonde": "18603", "mpulungu": "18602"}


def run(db_path):
    try:
        con = sqlite3.connect(db_path)
        if con.execute("SELECT 1 FROM settings WHERE k=?", (KEY,)).fetchone():
            con.close()
            return
        if con.execute("SELECT 1 FROM settings WHERE k=?", (OLD_KEY,)).fetchone():       # take back the 40-route list
            for rid, o, d in con.execute("SELECT id, origin, dest FROM routes").fetchall():
                if (o.lower(), d.lower()) in KEEP or [o.lower(), d.lower()] not in OLD40:
                    continue
                if not con.execute("SELECT 1 FROM trips WHERE route_id=?", (rid,)).fetchone() and not con.execute("SELECT 1 FROM pickups WHERE route_id=?", (rid,)).fetchone():
                    con.execute("DELETE FROM routes WHERE id=?", (rid,))
        cols = [r[1] for r in con.execute("PRAGMA table_info(routes)")]
        ids = {}
        for o, d, fare in DATA["routes"]:
            r = con.execute("SELECT id FROM routes WHERE lower(origin)=? AND lower(dest)=?", (o.lower(), d.lower())).fetchone()
            if r:
                ids[(o, d)] = r[0]
                continue
            if "tingg_code" in cols:
                cur = con.execute("INSERT INTO routes(origin,dest,fare,duration_min,tingg_code) VALUES (?,?,?,0,?)", (o, d, fare, CODES.get(d.lower(), "")))
            else:
                cur = con.execute("INSERT INTO routes(origin,dest,fare,duration_min) VALUES (?,?,?,0)", (o, d, fare))
            ids[(o, d)] = cur.lastrowid
        pcols = [r[1] for r in con.execute("PRAGMA table_info(pickups)")]
        if "fare" not in pcols:
            con.execute("ALTER TABLE pickups ADD COLUMN fare REAL")
        for key, lst in DATA["stops"].items():
            o, d = key.split("|")
            rid = ids.get((o, d))
            if not rid:
                continue
            have = {r[0].lower(): r[1] for r in con.execute("SELECT name, id FROM pickups WHERE route_id=?", (rid,))}
            for nm, fare in lst:
                if nm.lower() in have:
                    con.execute("UPDATE pickups SET fare=? WHERE id=? AND COALESCE(fare,0)=0", (fare, have[nm.lower()]))
                else:
                    con.execute("INSERT INTO pickups(route_id,name,offset_min,note,fare) VALUES (?,?,NULL,'',?)", (rid, nm, fare))
        con.execute("INSERT OR REPLACE INTO settings(k,v) VALUES (?, '1')", (KEY,))
        con.commit()
        con.close()
    except Exception:
        pass


RETURNS = [("Mfuwe", "Lusaka", 525), ("Chipata", "Lusaka", 470), ("Mpulungu", "Lusaka", 620)]
NAKONDE_BACK = [("Isoka", 250), ("Chinsali", 300), ("Mukando", 380), ("Serenje", 400), ("Mkushi", 450), ("Kapiri Mposhi", 500), ("Kabwe", 550)]
KEY2 = "seed_return_routes_2026_12"


def run_returns(db_path):
    """The buses also come back: Mfuwe, Chipata and Mpulungu to Lusaka, and Nakonde to Lusaka with the fares from the Nakonde chart.
    The return routes use the same stops as the way out, in reverse. Nothing you already have is changed."""
    try:
        con = sqlite3.connect(db_path)
        if con.execute("SELECT 1 FROM settings WHERE k=?", (KEY2,)).fetchone():
            con.close()
            return
        cols = [r[1] for r in con.execute("PRAGMA table_info(routes)")]
        for o, d, fare in RETURNS:
            if not con.execute("SELECT 1 FROM routes WHERE lower(origin)=? AND lower(dest)=?", (o.lower(), d.lower())).fetchone():
                if "tingg_code" in cols:
                    con.execute("INSERT INTO routes(origin,dest,fare,duration_min,tingg_code) VALUES (?,?,?,0,'')", (o, d, fare))
                else:
                    con.execute("INSERT INTO routes(origin,dest,fare,duration_min) VALUES (?,?,?,0)", (o, d, fare))
        nk = con.execute("SELECT id FROM routes WHERE lower(origin)='nakonde' AND lower(dest)='lusaka'").fetchone()
        if nk:
            pcols = [r[1] for r in con.execute("PRAGMA table_info(pickups)")]
            if "fare" not in pcols:
                con.execute("ALTER TABLE pickups ADD COLUMN fare REAL")
            have = {r[0].lower() for r in con.execute("SELECT name FROM pickups WHERE route_id=?", (nk[0],))}
            for nm, fare in NAKONDE_BACK:
                if nm.lower() not in have:
                    con.execute("INSERT INTO pickups(route_id,name,offset_min,note,fare) VALUES (?,?,NULL,'',?)", (nk[0], nm, fare))
        con.execute("INSERT OR REPLACE INTO settings(k,v) VALUES (?, '1')", (KEY2,))
        con.commit()
        con.close()
    except Exception:
        pass
