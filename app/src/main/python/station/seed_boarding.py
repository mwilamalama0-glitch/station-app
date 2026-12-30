"""Adds 6 Miles and 10 Miles bus stations as boarding stations on every route that starts in Lusaka (once).
Their times are about 15 and 25 minutes after the bus leaves; change them on the Boarding stations page.
Runs once and can never stop the system from starting."""
import sqlite3

KEY = "seed_boarding_6_10_miles_2026_12"
STATIONS = [("6 Miles Bus Station", 15), ("10 Miles Bus Station", 25)]
NOTE = "Same fare as Intercity"


def run(db_path):
    try:
        con = sqlite3.connect(db_path)
        if con.execute("SELECT 1 FROM settings WHERE k=?", (KEY,)).fetchone():
            con.close()
            return
        for (rid,) in con.execute("SELECT id FROM routes WHERE lower(origin)='lusaka'").fetchall():
            have = {r[0].strip().lower() for r in con.execute("SELECT name FROM pickups WHERE route_id=?", (rid,))}
            for nm, off in STATIONS:
                if nm.lower() not in have:
                    con.execute("INSERT INTO pickups(route_id,name,offset_min,note,fare) VALUES (?,?,?,?,NULL)", (rid, nm, off, NOTE))
        con.execute("INSERT OR REPLACE INTO settings(k,v) VALUES (?, '1')", (KEY,))
        con.commit()
        con.close()
    except Exception:
        pass
