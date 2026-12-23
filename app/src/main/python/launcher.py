"""Starts the Station system inside the phone so the app shows the real screens, offline."""
import os, sqlite3, threading, time
from datetime import datetime, timedelta

_server = None


def _seed_demo(db_path):
    con = sqlite3.connect(db_path)
    try:
        if con.execute("SELECT 1 FROM trips LIMIT 1").fetchone():
            return
        from werkzeug.security import generate_password_hash
        for u, p, role, name in (("cashier", "Cashier@123", "cashier", "Demo Cashier"),
                                 ("seller", "Seller@123", "seller", "Demo Ticket Seller"),
                                 ("manager", "Manager@123", "md", "Demo Manager")):
            try:
                con.execute("INSERT INTO users(username,pw,role,name) VALUES (?,?,?,?)", (u, generate_password_hash(p), role, name))
            except Exception:
                pass
        routes = con.execute("SELECT id,fare FROM routes WHERE active=1 ORDER BY id").fetchall()
        buses = [r[0] for r in con.execute("SELECT id FROM buses WHERE active=1 ORDER BY id LIMIT 12").fetchall()]
        if routes and buses:
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            k = 0
            for d in range(0, 7):
                day = (today + timedelta(days=d)).strftime("%Y-%m-%d")
                for ri, (rid, fare) in enumerate(routes):
                    for t in ("06:00", "14:00"):
                        bus = buses[k % len(buses)]; k += 1
                        con.execute("INSERT INTO trips(route_id,bus_id,dep_at,fare,online) VALUES (?,?,?,?,1)", (rid, bus, day + " " + t, fare))
        con.commit()
    finally:
        con.close()


def start(base_dir, port):
    """Called from the app. Returns True when the web server is up."""
    global _server
    if _server is not None:
        return True
    os.environ["STATION_ADMIN_PASSWORD"] = "Admin@12345"
    os.environ.pop("STATION_ENV", None)
    from station import create_app
    app = create_app(base_dir)
    _seed_demo(app.config["DB_PATH"])
    from werkzeug.serving import make_server
    _server = make_server("127.0.0.1", int(port), app, threaded=True)
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    time.sleep(0.2)
    return True
