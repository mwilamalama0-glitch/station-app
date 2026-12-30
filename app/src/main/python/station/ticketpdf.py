"""Ticket PDF: one A5 landscape page per passenger, easy to save on a phone or print."""
import io

from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas
from .pdffonts import DISP, SANS_B, SANS

from .banners import _fit, _qr

YEL, BLK, GREY, LINE = HexColor("#f5b800"), HexColor("#111111"), HexColor("#666666"), HexColor("#bbbbbb")
W, H = 595.28, 419.53  # A5 landscape in points


def _sn(s):
    import re as _r
    m = _r.match(r'^EX(\d+)$', s or '')
    return ('Extra %d' % int(m.group(1))) if m else s

def _label(c, x, y, text, value, size=15, maxw=250):
    c.setFillColor(GREY); c.setFont(SANS_B, 7.5); c.drawString(x, y, text.upper())
    c.setFillColor(BLK); s = _fit(c, value, DISP, size, maxw); c.setFont(DISP, s); c.drawString(x, y - 17, value)


def make_ticket_pdf(company, station, b, t, tickets, dep_date, dep_time, money, demo=False, motto="", prefix="PT"):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(W, H)); c.setTitle(f"Ticket {b['ref']}")
    for k in tickets:
        # header
        c.setFillColor(BLK); c.rect(0, H - 58, W, 58, stroke=0, fill=1)
        c.setFillColor(YEL); s = _fit(c, company.upper(), DISP, 22, 330); c.setFont(DISP, s); c.drawString(30, H - 37, company.upper())
        if motto: c.setFillColor(white); c.setFont(SANS, 7.2); c.drawString(30, H - 51, motto.upper()[:60])
        c.setFillColor(white); c.setFont(SANS_B, 11); c.drawRightString(W - 30, H - 33, "BUS TICKET")
        c.setFillColor(YEL); c.setFont(SANS, 8.5); c.drawRightString(W - 30, H - 46, f"Booking {b['ref']}")
        # route band
        c.setFillColor(YEL); c.rect(0, H - 112, W, 54, stroke=0, fill=1)
        route = f"{t['origin'].upper()}   TO   {t['dest'].upper()}"
        c.setFillColor(BLK); s = _fit(c, route, DISP, 28, W - 60); c.setFont(DISP, s); c.drawCentredString(W / 2, H - 94, route)
        # details
        x1, x2, y = 34, 200, H - 150
        _label(c, x1, y, "Passenger", k["pax_name"] or "Passenger", 15, 280)
        _label(c, x1, y - 52, "Date", dep_date, 15, 150); _label(c, x2, y - 52, "Departs", dep_time, 15, 100)
        _label(c, x1, y - 104, "Bus", t["reg"], 15, 150); _label(c, x2, y - 104, "Fare paid", money(k["fare"]), 15, 120)
        if b["pickup"]:
            _label(c, x1, y - 156, "Boarding station", (f"{b['pickup']}  at  {b['pickup_time']}" if b["pickup_time"] else b["pickup"]), 14, 330)
        # seat block
        c.setFillColor(BLK); c.roundRect(305, y - 100, 92, 112, 8, stroke=0, fill=1)
        c.setFillColor(YEL); c.setFont(SANS_B, 8); c.drawCentredString(351, y - 3, "SEAT")
        s = _fit(c, _sn(k["seat"]), DISP, 46, 78); c.setFont(DISP, s); c.drawCentredString(351, y - 62, _sn(k["seat"]))
        # perforation
        c.setStrokeColor(LINE); c.setDash(4, 4); c.line(418, 78, 418, H - 112); c.setDash()
        c.setFillColor(white); c.circle(418, H - 112, 8, stroke=0, fill=1); c.circle(418, 78, 8, stroke=0, fill=1)
        # QR stub
        c.setStrokeColor(BLK); c.setLineWidth(1.4); c.roundRect(436, 112, 130, 130, 6, stroke=1, fill=0); c.setLineWidth(1)
        _qr(c, k["code"], 443, 119, 116)
        c.setFillColor(BLK); c.setFont(SANS_B, 12); c.drawCentredString(501, 96, k["code"])
        if k["serial"]:
            c.setFillColor(GREY); c.setFont(SANS_B, 8.5); c.drawCentredString(501, 83, "S/N %s-%06d" % (prefix.strip().upper(), int(k["serial"])))
        c.setFillColor(GREY); c.setFont(SANS, 8); c.drawCentredString(501, 255, "Scan at the bus door")
        # footer
        c.setFillColor(YEL); c.rect(0, 0, W, 44, stroke=0, fill=1)
        c.setFillColor(BLK); c.setFont(SANS_B, 8.5)
        c.drawString(30, 26, "Arrive 30 minutes before departure. Show this QR code at boarding. One passenger, one seat.")
        c.setFont(SANS, 7.5); c.drawString(30, 13, f"{station}   |   Powered by Valinor" if station else "Powered by Valinor")
        c.setFont(SANS_B, 7.5); c.drawRightString(W - 30, 13, f"Paid {money(b['total'])}  |  {b['pay_method'] or 'mobile money'}")
        if demo:
            c.saveState(); c.setFillColor(HexColor("#c0392b")); c.setFillAlpha(0.25); c.translate(W / 2, H / 2 - 20); c.rotate(25); c.setFont(DISP, 60)
            c.drawCentredString(0, 0, "DEMO TICKET"); c.restoreState()
        c.showPage()
    c.save(); return buf.getvalue()
