"""Printable QR banners (PDF, vector) for posters, roll-up banners and counter cards."""
import io, os

import segno
from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas
from .pdffonts import DISP, SANS_B, SANS

YEL, BLK, GREY = HexColor("#f5b800"), HexColor("#111111"), HexColor("#444444")

# name: (label, width mm, height mm)
SIZES = {
    "a4": ("A4 poster (210 x 297 mm)", 210, 297),
    "a3": ("A3 poster (297 x 420 mm)", 297, 420),
    "rollup": ("Roll-up banner (850 x 2000 mm)", 850, 2000),
    "card": ("A6 counter card / window sticker (105 x 148 mm)", 105, 148),
}


def _qr(c, text, x, y, size):
    """Draw a QR code as vector squares; (x, y) is the bottom-left corner."""
    m = segno.make(text, error="q", micro=False).matrix
    n = len(m)
    cell = size / n
    c.setFillColor(BLK)
    for r, row in enumerate(m):
        for k, v in enumerate(row):
            if v:
                c.rect(x + k * cell, y + size - (r + 1) * cell, cell + 0.02, cell + 0.02, stroke=0, fill=1)


def _fit(c, text, font, size, maxw):
    while size > 4 and c.stringWidth(text, font, size) > maxw:
        size -= 1
    return size


def make_banner(kind, url, company, route_line="", sub_line="", sample=False, tingg=False, logo="", motto=""):
    label, wmm, hmm = SIZES[kind]
    mm = 72 / 25.4
    W, H = wmm * mm, hmm * mm
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"{company} QR banner")
    has_logo = bool(logo and os.path.exists(logo))
    extra = ((0.13 if not has_logo else 0.20) - 0.07) if tingg else 0
    T = (1.95 if route_line else 1.80) + extra          # content height in units of the design width
    dw = min(W, H / T * 0.97)
    x0 = (W - dw) / 2
    # full bleed bands
    hh, fh = dw * 0.20, dw * 0.13
    c.setFillColor(BLK); c.rect(0, H - hh, W, hh, stroke=0, fill=1)
    c.setFillColor(YEL); c.rect(0, 0, W, fh, stroke=0, fill=1)
    c.rect(0, H - hh - dw * 0.025, W, dw * 0.025, stroke=0, fill=1)
    # header
    c.setFillColor(YEL)
    s = _fit(c, company.upper(), DISP, dw * 0.085, dw * 0.9)
    c.setFont(DISP, s); c.drawCentredString(W / 2, H - hh / 2 - s * 0.32 + (hh * 0.11 if motto else 0), company.upper())
    if motto:
        ms = _fit(c, motto.upper(), SANS_B, dw * 0.034, dw * 0.86); c.setFont(SANS_B, ms); c.setFillColor(white)
        c.drawCentredString(W / 2, H - hh + hh * 0.17, motto.upper())
    # blocks laid out top to bottom with even gaps
    blocks = [dw * 0.30, dw * 0.80, dw * 0.07, dw * 0.25, dw * ((0.20 if has_logo else 0.13) if tingg else 0.07)] + ([dw * 0.13] if route_line else [])
    top, bottom = H - hh - dw * 0.025, fh
    gap = (top - bottom - sum(blocks)) / (len(blocks) + 1)
    y = top - gap
    # headline
    c.setFillColor(BLK)
    y -= blocks[0]
    s = _fit(c, "SCAN TO BOOK", DISP, dw * 0.15, dw * 0.92)
    c.setFont(DISP, s); c.drawCentredString(W / 2, y + blocks[0] * 0.52, "SCAN TO BOOK")
    s2 = _fit(c, "YOUR BUS TICKET", DISP, dw * 0.11, dw * 0.92)
    c.setFont(DISP, s2); c.drawCentredString(W / 2, y + blocks[0] * 0.10, "YOUR BUS TICKET")
    y -= gap
    # QR in a yellow frame
    y -= blocks[1]
    fr = blocks[1]
    c.setFillColor(YEL); c.roundRect(W / 2 - fr / 2, y, fr, fr, fr * 0.04, stroke=0, fill=1)
    inner = fr * 0.90
    c.setFillColor(white); c.roundRect(W / 2 - inner / 2, y + (fr - inner) / 2, inner, inner, fr * 0.03, stroke=0, fill=1)
    q = inner * 0.90
    _qr(c, url, W / 2 - q / 2, y + (fr - q) / 2, q)
    y -= gap
    y -= blocks[2]
    c.setFillColor(BLK)
    s = _fit(c, "Point your phone camera at the code", DISP, dw * 0.05, dw * 0.9)
    c.setFont(DISP, s); c.drawCentredString(W / 2, y + blocks[2] * 0.25, "Point your phone camera at the code")
    y -= gap
    # three steps
    y -= blocks[3]
    stepw = dw * 0.30
    steps = [("1", "Scan the code"), ("2", "Choose your seat"), ("3", "Pay with mobile money")]
    for i, (n, t) in enumerate(steps):
        cx = W / 2 + (i - 1) * dw * 0.325
        r = dw * 0.045
        c.setFillColor(BLK); c.circle(cx, y + blocks[3] - r, r, stroke=0, fill=1)
        c.setFillColor(YEL); c.setFont(DISP, r * 1.3); c.drawCentredString(cx, y + blocks[3] - r - r * 0.45, n)
        c.setFillColor(BLK)
        words = t.split(" ")
        lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [t]
        fs = dw * 0.04
        for j, ln in enumerate(lines):
            fs2 = _fit(c, ln, DISP, fs, stepw)
            c.setFont(DISP, fs2)
            c.drawCentredString(cx, y + blocks[3] - r * 2 - fs * 1.3 * (j + 1), ln)
    y -= gap
    # payment line
    y -= blocks[4]
    c.setFillColor(GREY)
    pay = "Pay with Tingg  |  Mobile money or card"
    s = _fit(c, pay, DISP, dw * 0.042, dw * 0.94)
    if tingg:
        bh = blocks[4]
        c.setFont(DISP, s); c.drawCentredString(W / 2, y + bh - dw * 0.045, pay)
        if has_logo:
            try: c.drawImage(logo, W / 2 - dw * 0.09, y + dw * 0.055, width=dw * 0.18, height=dw * 0.075, preserveAspectRatio=True, mask="auto")
            except Exception: pass
        lab = "Mobile money payments processed securely by Tingg"
        s2 = _fit(c, lab, SANS, dw * 0.034, dw * 0.9)
        c.setFillColor(GREY); c.setFont(SANS, s2); c.drawCentredString(W / 2, y + dw * 0.012, lab)
    else:
        c.setFont(DISP, s); c.drawCentredString(W / 2, y + blocks[4] * 0.3, pay)
    if route_line:
        y -= gap
        y -= blocks[5]
        c.setFillColor(BLK); c.roundRect(W / 2 - dw * 0.46, y, dw * 0.92, blocks[5], blocks[5] * 0.3, stroke=0, fill=1)
        c.setFillColor(YEL)
        s = _fit(c, route_line, DISP, dw * 0.06, dw * 0.86)
        c.setFont(DISP, s); c.drawCentredString(W / 2, y + blocks[5] * 0.5 - s * 0.33 + (s * 0.25 if sub_line else 0), route_line)
        if sub_line:
            c.setFillColor(white); s3 = _fit(c, sub_line, SANS, dw * 0.035, dw * 0.86)
            c.setFont(SANS, s3); c.drawCentredString(W / 2, y + blocks[5] * 0.16, sub_line)
    # footer
    c.setFillColor(BLK)
    msg = "Safe travel. Show your e-ticket QR at boarding."
    s = _fit(c, msg, DISP, dw * 0.04, dw * 0.94)
    c.setFont(DISP, s); c.drawCentredString(W / 2, fh / 2 - s * 0.3, msg)
    if sample:
        c.saveState(); c.setFillColor(HexColor("#c0392b")); c.setFillAlpha(0.28)
        c.translate(W / 2, H / 2); c.rotate(35); c.setFont(DISP, dw * 0.22)
        c.drawCentredString(0, 0, "SAMPLE"); c.restoreState()
    c.showPage(); c.save()
    return buf.getvalue()
