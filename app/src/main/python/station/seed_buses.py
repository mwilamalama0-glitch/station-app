"""One-time addition of the buses from the 2026 fleet list.

Adds every number plate not already in Buses (spaces and capitals ignored), with the make as the bus name and the
standard 12 rows x 4 seats layout. Change the layout or seat total of each bus in Setup. Existing buses are not changed.
Runs once and can never stop the system from starting.
"""
import re
import sqlite3

KEY = "seed_fleet_buses_2026_12"
BUSES = [('AHB 42', 'SCANIA'), ('ACL 855', 'BENZ'), ('BAF 6829', 'MAN'), ('ACR 4012', 'SCANIA'), ('AGB 1488', 'SCANIA'), ('BCB 6593', 'SCANIA'), ('AJB 2827', 'SCANIA'), ('ABE 77', 'SCANIA'), ('ABG 6158', 'SCANIA'), ('ACK 8941', 'SCANIA'), ('ACK 143', 'SCANIA'), ('ACK 8940', 'SCANIA'), ('ACV 1358', 'ZHONGTONG'), ('ACV 1359', 'ZHONGTONG'), ('ADD 1477', 'IRIZAR'), ('ALT 3112', 'SCANIA'), ('ALT 2164', 'SCANIA'), ('BAL 7052', 'SCANIA'), ('ADE 1846', 'SCANIA'), ('AEB 1434', 'SCANIA'), ('BCA 4080', 'ZHONGTONG'), ('ADE 5713', 'ZHONGTONG'), ('ADE 5728', 'ZHONGTONG'), ('AIB 9868', 'ZHONGTONG'), ('ADF 1337ZM', 'ZHONGTONG'), ('ADF 1346ZM', 'ZHONGTONG'), ('AIB 5614', 'ZHONGTONG'), ('AIB 5617', 'ZHONGTONG'), ('ABM 967', 'IRIZAR'), ('ACR 6311', 'IRIZAR'), ('ABM 6210', 'IRIZAR'), ('ADD 4477', 'MAN'), ('BAH 9678', 'MERCEDES BENZ'), ('BAL 7050', 'SCANIA'), ('BAK 8900', 'SCANIA'), ('BCB 9433', 'SCANIA'), ('ACR 6314', 'SCANIA'), ('ACL 9617', 'SCANIA'), ('ABT 2419', 'SCANIA'), ('ABV 2424', 'SCANIA'), ('ALF 4810', 'SCANIA'), ('BCB 9434', 'SCANIA'), ('BAL 7051', 'SCANIA'), ('ALD 1807', 'SCANIA'), ('ALF 3703', 'SCANIA'), ('ABL 3093', 'SCANIA'), ('ADD 1476', 'SCANIA'), ('ALF 7757', 'SCANIA'), ('ALP 772', 'SCANIA'), ('BCA 7851', 'ZHONGTONG'), ('ADF 8820ZM', 'ZHONGTONG'), ('AIC 1064', 'ZHONGTONG'), ('AIB 5619', 'ZHONGTONG'), ('BCA 7850', 'ZHONGTONG'), ('AIB 5902', 'ZHONGTONG'), ('AIB 8814', 'ZHONGTONG'), ('AIB 9865', 'ZHONGTONG'), ('BCA 7853', 'ZHONGTONG'), ('AIB 9870', 'ZHONGTONG'), ('ADD 5736', 'ZHONGTONG'), ('ADE 1254', 'ZHONGTONG'), ('ACX 7614', 'ZHONGTONG'), ('ACX 7615', 'ZHONGTONG'), ('ACX 7616', 'ZHONGTONG'), ('BCA 4081', 'ZHONGTONG'), ('BCA 4082', 'ZHONGTONG'), ('ADD 3766', 'ZHONGTONG'), ('ACX 7617', 'ZHONGTONG'), ('ACX 7625', 'ZHONGTONG'), ('AIB 8815', 'ZHONGTONG'), ('AIB 8569', 'ZHONGTONG'), ('BCA 4079', 'ZHONGTONG'), ('BCA 7852', 'ZHONGTONG'), ('AIC 1393', 'ZHONGTONG'), ('AIB 9863', 'ZHONGTONG'), ('AIB 8571', 'ZHONGTONG'), ('BCA 5092', 'ZHONGTONG'), ('AIB 5904', 'ZHONGTONG'), ('AIC 5329', 'ZHONGTONG'), ('AIB 9871', 'ZHONGTONG'), ('AIB 9869', 'ZHONGTONG'), ('AIB 9864', 'ZHONGTONG'), ('AIB 5615', 'ZHONGTONG'), ('ADE 6801', 'ZHONGTONG'), ('ADE 6802', 'ZHONGTONG'), ('ADD 5737', 'ZHONGTONG'), ('ADE 6559', 'ZHONGTONG'), ('ADE 6561', 'ZHONGTONG'), ('ADE 6562', 'ZHONGTONG'), ('ADE 6569', 'ZHONGTONG'), ('BCA 7849', 'ZHONGTONG'), ('AIC 5328', 'ZHONGTONG'), ('AIC 1384', 'ZHONGTONG'), ('AIC 1385', 'ZHONGTONG'), ('AIC 1386', 'ZHONGTONG'), ('AIC 1389', 'ZHONGTONG'), ('AIB 8811', 'ZHONGTONG'), ('ADE 5710', 'ZHONGTONG'), ('ADE 5711', 'ZHONGTONG'), ('ADE 5712', 'ZHONGTONG'), ('ADE 1271', 'ZHONGTONG'), ('AIB 9867', 'ZHONGTONG'), ('ADF 1334ZM', 'ZHONGTONG'), ('ADF 1341ZM', 'ZHONGTONG'), ('AIC 1388', 'ZHONGTONG'), ('BCA 8957', 'ZHONGTONG'), ('AIB 9872', 'ZHONGTONG')]


def _norm(p):
    p = re.sub(r"\s+", "", p or "").upper()
    return p[:-2] if p.endswith("ZM") and len(p) > 4 else p


def run(db_path):
    try:
        con = sqlite3.connect(db_path)
        if con.execute("SELECT 1 FROM settings WHERE k=?", (KEY,)).fetchone():
            con.close()
            return
        have = {_norm(r[0]) for r in con.execute("SELECT reg FROM buses")}
        for plate, make in BUSES:
            if _norm(plate) in have:
                continue
            con.execute("INSERT INTO buses(reg,name) VALUES (?,?)", (plate, make))
            have.add(_norm(plate))
        con.execute("INSERT OR REPLACE INTO settings(k,v) VALUES (?, '1')", (KEY,))
        con.commit()
        con.close()
    except Exception:
        pass
