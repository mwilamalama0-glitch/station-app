"""Starts the Station system inside the phone so the app shows the real screens, offline."""
import os, sqlite3, threading, time
from datetime import datetime, timedelta

_server = None


def _seed_demo(db_path):
    con = sqlite3.connect(db_path)
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        con.execute("""DELETE FROM trips WHERE dep_at>=? AND substr(dep_at,12,5) IN ('06:00','14:00')
                       AND id NOT IN (SELECT trip_id FROM tickets)""", (now,))      # the old demo times
        con.commit()
        if con.execute("SELECT 1 FROM users WHERE username='cashier'").fetchone():
            return
        from werkzeug.security import generate_password_hash
        for u, p, role, name in (("cashier", "Cashier@123", "cashier", "Demo Cashier"),
                                 ("seller", "Seller@123", "seller", "Demo Ticket Seller"),
                                 ("manager", "Manager@123", "md", "Demo Manager")):
            try:
                con.execute("INSERT INTO users(username,pw,role,name) VALUES (?,?,?,?)", (u, generate_password_hash(p), role, name))
            except Exception:
                pass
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
