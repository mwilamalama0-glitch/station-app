"""Customer chat assistant for the public pages.

Rule based: it reads the station's own database and settings, so every answer
(trips, fares, seats, boarding stations, payment, refunds, ticket and parcel status)
comes from live data. Nothing is sent to any outside service.
Privacy: a booking is only shown when the customer gives BOTH the reference and the phone number on it.
"""
import re, difflib, threading
from datetime import datetime, timedelta, date
from .db import q, q1, cfg
from . import core as C

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
STOP = set("the a an to from for and in on at of is are do you i me my we what how when where which can will does bus buses ticket tickets seat seats trip trips go going travel book booking need want please there any much price fare cost".split())

CHIPS = ["Buses to Kitwe tomorrow", "Fares", "How do I pay?", "Boarding stations", "Refund policy", "Find my ticket"]


def _hello(state=None):
    try:
        from zoneinfo import ZoneInfo
        h = datetime.now(ZoneInfo("Africa/Lusaka")).hour
    except Exception:
        h = datetime.now().hour
    part = "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"
    nm = (state or {}).get("name")
    return part + (", " + nm if nm else "")


def _money(v):
    return cfg("currency", "K") + format(float(v or 0), ",.2f").rstrip("0").rstrip(".")


def _towns():
    s = {}
    for r in q("SELECT origin, dest FROM routes WHERE active=1"):
        for n in (r["origin"], r["dest"]):
            if n: s[n.strip().lower()] = n.strip()
    return s


_L = threading.local()
ALIAS = {"lusarka": "lusaka", "lusacker": "lusaka", "lusaker": "lusaka", "lousaka": "lusaka", "loosaka": "lusaka", "lusucka": "lusaka", "lusakka": "lusaka",
         "looseacar": "lusaka", "loosecar": "lusaka", "lusackar": "lusaka", "kitway": "kitwe", "kitwey": "kitwe", "kitwi": "kitwe", "keetwe": "kitwe",
         "cheepata": "chipata", "chipatta": "chipata", "shipata": "chipata", "chipater": "chipata", "nakondi": "nakonde", "nakondeh": "nakonde",
         "naconde": "nakonde", "nakonday": "nakonde", "pulungu": "mpulungu", "mpulunju": "mpulungu", "mpolungu": "mpulungu", "pulunju": "mpulungu"}


def _skel(w):
    """Sound skeleton of a word: tolerant of the vowel and consonant swaps that accents cause (ch/sh, r/l, d/t, b/p, g/k, nasal starts)."""
    w = re.sub(r"[^a-z]", "", w.lower())
    w = re.sub(r"^m(?=[pb])|^n(?=[dg])", "", w)
    for a, b in (("ph", "f"), ("ck", "k"), ("sh", "c"), ("ch", "c"), ("x", "ks"), ("c", "k"), ("q", "k"), ("w", "u")):
        w = w.replace(a, b)
    w = w[:1] + re.sub(r"[aeiouy]", "", w[1:])
    w = w.translate(str.maketrans("rzvdbgj", "lsftpkc"))
    return re.sub(r"(.)\1+", r"\1", w)


def _close(word, key):
    if word == key: return 1.0
    if ALIAS.get(word) == key: return 0.98
    if len(word) < 4 or word[0] != key[0] and _skel(word)[:1] != _skel(key)[:1]: return 0.0
    r = difflib.SequenceMatcher(None, word, key).ratio()
    sw, sk = _skel(word), _skel(key)
    if len(sk) >= 3 and sw == sk and abs(len(word) - len(key)) <= 3: r = max(r, 0.9)
    elif len(sk) >= 3: r = max(r, 0.8 * difflib.SequenceMatcher(None, sw, sk).ratio())
    return r if r >= 0.8 else 0.0


def _find_towns(text, towns):
    """Towns named in the text, in the order said. Tolerates accent-driven mishearings (Kit way = Kitwe) and joined/split words."""
    toks = re.findall(r"[a-z']+", text.lower()); found = {}; used = set()
    for n in (3, 2, 1):
        for i in range(len(toks) - n + 1):
            if any(j in used for j in range(i, i + n)): continue
            if toks[i] in STOP or (n > 1 and toks[i + n - 1] in STOP): continue
            joined = "".join(toks[i:i + n]).replace("'", "")
            best, br = None, 0.0
            for k, name in towns.items():
                if name in found: continue
                key = k.replace(" ", "")
                r = _close(joined, key)
                if r > br: best, br = name, r
            if best and br >= 0.8:
                found[best] = i; used.update(range(i, i + n))
                if br < 1.0 and hasattr(_L, "c"): _L.c.append((" ".join(toks[i:i + n]), best))
    return [n for n, _ in sorted(found.items(), key=lambda kv: kv[1])]


def _parse_date(text):
    t = text.lower(); today = date.today()
    if re.search(r"\bday after tomorrow\b", t): return today + timedelta(days=2), "day after tomorrow"
    if re.search(r"\b(tomorrow|tmrw|tomorow)\b", t): return today + timedelta(days=1), "tomorrow"
    if re.search(r"\b(today|tonight|now)\b", t): return today, "today"
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        try: return date(int(m[1]), int(m[2]), int(m[3])), None
        except ValueError: pass
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?(" + "|".join(x[:3] for x in MONTHS) + r")[a-z]*\b", t)
    if m:
        mo = [x[:3] for x in MONTHS].index(m[2]) + 1
        try:
            d = date(today.year, mo, int(m[1]))
            if d < today: d = date(today.year + 1, mo, int(m[1]))
            return d, None
        except ValueError: pass
    for i, dn in enumerate(DAYS):
        if re.search(r"\b" + dn[:3] + r"[a-z]*\b", t) and re.search(r"\b" + dn[:3], t):
            delta = (i - today.weekday()) % 7
            return today + timedelta(days=delta or 7), None
    return None, None


def _fmt_day(d):
    return d.strftime("%a %d %b")


def _trips(origin, dest, day):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    sql = """SELECT t.id, t.dep_at, t.fare, r.origin, r.dest, COALESCE(b.capacity,b.rows*b.cols) cap,
             (SELECT COUNT(*) FROM tickets k WHERE k.trip_id=t.id AND k.status IN ('held','valid','boarded')) used
             FROM trips t JOIN routes r ON r.id=t.route_id JOIN buses b ON b.id=t.bus_id
             WHERE t.status='open' AND t.online=1 AND t.dep_at>=? AND (?='' OR r.origin=?) AND (?='' OR r.dest=?) AND (?='' OR substr(t.dep_at,1,10)=?)
             ORDER BY t.dep_at LIMIT 6"""
    return q(sql, (now, origin, origin, dest, dest, day, day))


def _link(t, u): return {"t": t, "u": u}


def _search_url(o, d, day):
    parts = []
    if o: parts.append("from=" + o.replace(" ", "+"))
    if d: parts.append("to=" + d.replace(" ", "+"))
    if day: parts.append("date=" + day)
    return "/?" + "&".join(parts) if parts else "/"


def _ticket(ref, phone):
    b = q1("SELECT * FROM bookings WHERE ref=? AND phone=?", (ref, C.norm_phone(phone)))
    if not b:
        return dict(text="I could not find a booking with that reference and phone number. Check both and try again, e.g. **ABC1234 0971234567**.",
                    chips=["Find my ticket", "Help"])
    t = C.trip_info(b["trip_id"])
    seats = ", ".join(r["seat"] for r in q("SELECT seat FROM tickets WHERE booking_id=? AND status IN ('held','valid','boarded') ORDER BY seat", (b["id"],))) or "none"
    when = datetime.strptime(t["dep_at"][:16], "%Y-%m-%d %H:%M").strftime("%a %d %b, %H:%M")
    head = f"**{b['ref']}** · {t['origin']} to {t['dest']} · {when} · seat(s) {seats}."
    st = b["status"]; links = []
    if st == "paid":
        txt = head + " Your ticket is **paid and confirmed**. Please arrive 30 minutes early."
        links = [_link("Open my ticket", f"/t/{b['ref']}"), _link("Track the bus", f"/track/{b['ref']}")]
    elif st in ("held", "pending"):
        txt = head + " It is **not paid yet**, so the seats are only held for a short time."
        links = [_link("Pay now", f"/pay/{b['ref']}")]
    elif st == "refunded": txt = head + " This booking has been **refunded** (" + _money(b["refunded"]) + ")."
    elif st == "cancelled": txt = head + " This booking was **cancelled**."
    elif st == "expired": txt = head + " The hold **expired** because payment was not completed. You can book again."; links = [_link("Book again", "/")]
    else: txt = head + f" Status: {st}."
    return dict(text=txt, links=links)


def _parcel(code):
    p = q1("SELECT code, kind, status, receiver, trip_id FROM parcels WHERE code=?", (code,))
    if not p: return dict(text="I could not find a parcel with code **" + code + "**. Check the code on your receipt.")
    txt = f"Parcel **{p['code']}** is **{p['status']}**."
    if p["trip_id"]:
        t = C.trip_info(p["trip_id"])
        if t: txt += f" It travels {t['origin']} to {t['dest']} on {t['dep_at'][:16].replace('-', '/')}."
    return dict(text=txt)


KEYWORDS = r"\b(to|from|tomorrow|today|bus|buses|ticket|pay|refund|fare|fares|seat|seats|pick|parcel|help|hello|track|price|cost|how|much)\b"


def _score(t, towns):
    refm = len(re.findall(r"[A-Za-z0-9]{7}", t)) and re.search(r"\d{6,}", t) is not None
    return 3 * len(_find_towns(t, towns)) + len(re.findall(KEYWORDS, t.lower())) + (4 if refm else 0)


def _ob():
    from .core import overbook_on
    return overbook_on(True)


def reply(text, state, alts=None):
    """Pick the best of the speech recogniser's alternatives, answer it, and say what was understood if a spelling was corrected."""
    _L.c = []
    try:
        cands = [text] + [a for a in (alts or []) if a and a != text][:4]
        if len(cands) > 1:
            towns = _towns(); text = max(cands, key=lambda c: _score(c, towns)) if max(_score(c, towns) for c in cands) > _score(cands[0], towns) else cands[0]
        _L.c = []
        ans, st = _reply(text, state)
        corr = list(dict.fromkeys(n for _, n in _L.c))
        if corr and ans.get("text") and not ans["text"].startswith("Hello"):
            ans["text"] = "I understood " + " and ".join(f"**{n}**" for n in corr) + ". " + ans["text"]
            if ans.get("say"): ans["say"] = "I understood " + " and ".join(corr) + ". " + ans["say"]
        ans["heard"] = text
        return ans, st
    finally:
        _L.c = []


def _reply(text, state):
    """Return (answer dict, new state). answer = {text, links, chips}."""
    text = (text or "").strip()[:300]
    low = text.lower(); state = dict(state or {})
    if not text: return dict(text="Type a question, for example **buses from Lusaka to Kitwe tomorrow**.", chips=CHIPS), state

    # ---- ticket lookup (needs reference + phone)
    refm = pm = None
    for tok in re.findall(r"[A-Za-z0-9]{7,8}", text):
        u = tok.upper()
        if not (any(ch.isdigit() for ch in tok) or tok.isupper()): continue
        if len(u) == 8 and u[0] == "P" and re.fullmatch(r"P[A-HJ-NP-Z2-9]{7}", u): pm = re.fullmatch(r"(.*)", u)
        elif len(u) == 7 and re.fullmatch(r"[A-HJ-NP-Z2-9]{7}", u) and not refm: refm = re.fullmatch(r"(.*)", u)
    rest = re.sub(r"[A-Za-z0-9]{7,8}", lambda m: " " if refm and m.group().upper() == refm.group() else m.group(), text)
    ph = re.search(r"(?:\+?260|0)?\s?\d[\d\s]{7,12}\d", rest)
    phone = C.norm_phone(ph.group()) if ph else ""
    if pm: return _parcel(pm.group()), state
    if refm and phone:
        state["want"] = None; return _ticket(refm.group(), phone), state
    if re.search(r"\b(my|find|check|view|show|get)\b.*\b(ticket|booking|reservation|reference)\b|\bticket status\b|\bref(erence)?\b", low) and not refm:
        state["want"] = "ticket"
        return dict(text="Send me your **booking reference** and the **phone number** you booked with, in one message. Example: **ABC1234 0971234567**.",
                    links=[_link("Find ticket page", "/find")]), state
    if state.get("want") == "ticket" and (refm or phone):
        if refm and state.get("ref") is None: state["ref"] = refm.group()
        if phone and state.get("ph") is None: state["ph"] = phone
        if state.get("ref") and state.get("ph"):
            r, p = state["ref"], state["ph"]; state.update(want=None, ref=None, ph=None); return _ticket(r, p), state
        return dict(text="Thanks. Now send the " + ("phone number" if state.get("ref") else "booking reference") + " as well."), state
    if re.search(r"\b(parcel|package|luggage delivery|send (a )?(box|goods|package))\b", low):
        return dict(text="Parcels are handled at the station counter: staff weigh the item, record the sender and receiver and give you a **parcel code** (starts with P). Send me that code any time and I will tell you where it is.",
                    chips=["Find my ticket", "Help"]), state

    # ---- where is my bus
    if re.search(r"\b(where|track|location|gps|eta|arrive)\b.*\b(bus|driver)\b|\btrack\b", low) and not _find_towns(text, _towns()):
        return dict(text="Open your ticket and tap **Track the bus** to see it on the map. Tracking starts once your trip is paid and the bus has left. Send me your reference and phone number and I will give you the link.",
                    links=[_link("Find ticket page", "/find")]), state

    # ---- loading now / line-up
    if re.search(r"\b(loading|boarding|line ?up|leaving now|next bus|leaves soon)\b", low):
        rows = q("""SELECT r.origin, r.dest, l.status FROM lineup l JOIN routes r ON r.id=l.route_id
                    WHERE l.status IN ('waiting','loading','boarding') ORDER BY l.sort_key LIMIT 6""")
        if rows:
            lines = "\n".join(f"- {x['origin']} to {x['dest']} ({x['status']})" for x in rows)
            return dict(text="Buses lined up at the station right now:\n" + lines, links=[_link("Live line-up board", "/lineup")]), state
        return dict(text="No buses are lined up at the moment. Check the live board for updates.", links=[_link("Live line-up board", "/lineup")]), state

    # ---- policy / how-to
    if re.search(r"\b(refund|cancel|money back|change my)\b", low):
        return dict(text=f"If you cancel at least **{cfg('refund_cutoff_hours', '2')} hours** before departure you get **{cfg('refund_pct', '90')}%** of the fare back. "
                         "Closer to departure there is no refund. Refunds go back to the mobile money number used to pay."), state
    if re.search(r"\b(pay|payment|tingg|mtn|airtel|zamtel|momo|mobile money|cash|ussd|pin)\b", low):
        txt = ("Pay with **mobile money through Tingg** (MTN, Airtel or Zamtel). After you choose your seats, a payment prompt is sent to your phone: just enter your mobile money PIN to approve. "
               "Your ticket appears as soon as the payment is confirmed.")
        if cfg("pay_later") == "1":
            txt += f" Prefer to pay later? Choose **Pay at the station** to reserve; it must be paid at the counter (cash or Tingg) before departure."
        txt += f" Seats are held for **{cfg('hold_minutes', '10')} minutes** while you pay."
        return dict(text=txt, chips=["Refund policy", "Buses to Kitwe tomorrow"]), state
    if re.search(r"\b(hold|how long|expire|timeout)\b", low):
        return dict(text=f"Unpaid seats are held for **{cfg('hold_minutes', '10')} minutes**, then released for other passengers."), state
    if re.search(r"\b(max|maximum|group)\b|how many seats (can|could) i", low):
        return dict(text=f"You can book up to **{cfg('max_seats', '6')} seats** in one booking."), state
    nmm = re.search(r"\b(?:my name is|i am|i'm|im|call me|this is)\s+([A-Za-z][A-Za-z'-]{1,20})\b", text, re.I)
    if nmm and nmm.group(1).lower() not in STOP | {"looking", "trying", "going", "travelling", "traveling", "fine", "good", "ok", "okay", "here", "sorry", "not", "so", "very", "back"} and len(low) < 50:
        state["name"] = nmm.group(1).capitalize()
        return dict(text=f"Nice to meet you, **{state['name']}**! How can I help with your trip today?", chips=CHIPS), state
    loc = re.search(r"\b(muli shani|mwashibukeni|mwaiseni|mwapoleni|muli bwanji|moni|mwadzuka bwanji|mwauka bwanji|shani)\b", low)
    if loc and len(low) < 40:
        w = loc.group(1)
        bem = w in ("muli shani", "mwashibukeni", "mwaiseni", "shani", "mwapoleni")
        local = ("Ndi bwino, natotela. " if bem else "Ndili bwino, zikomo. ") if "muli" in w or "mwa" in w else ""
        return dict(text=f"{local}{_hello(state)}! Welcome to {cfg('company', 'Power Tools Logistics')}. Where would you like to travel?", chips=CHIPS), state
    if re.search(r"\b(hello|hi|hey|hallo|howdy|good (morning|afternoon|evening|day)|how are you|how r u|what'?s up|sup)\b", low) and len(low) < 40:
        how = "I'm well, thank you! " if re.search(r"how are you|how r u|what'?s up", low) else ""
        return dict(text=f"{_hello(state)}! {how}I'm the {cfg('company', 'Power Tools Logistics')} assistant. I can find buses and fares, show boarding stations, explain payment and refunds, and check your ticket or parcel. Where are you travelling?", chips=CHIPS), state
    if re.fullmatch(r"\W*(help|menu|options|what can you do)\W*", low):
        return dict(text="Try asking:\n- **Buses from Lusaka to Kitwe tomorrow**\n- **How much to Nakonde?**\n- **Boarding stations for Chipata**\n- **How do I pay?**\n- **Refund policy**\n- **ABC1234 0971234567** (check a ticket)\n- **Parcel code** starting with P", chips=CHIPS), state
    if re.search(r"\b(thank|thanks|thx|ok(ay)?|great|cool)\b", low) and len(low) < 30:
        return dict(text="You're welcome! Safe travels. Ask me anything else about your trip.", chips=["Buses to Kitwe tomorrow", "Find my ticket"]), state
    if re.search(r"\b(bye|goodbye)\b", low):
        return dict(text="Goodbye, safe travels!"), state

    towns = _towns(); named = _find_towns(text, towns); day, dword = _parse_date(text)

    # ---- boarding stations
    if re.search(r"\b(pick ?-?\s?up|stops?|stations?|board(ing)? point|get on)\b", low) and not re.search(r"\bbuses?\b.*\bfrom\b", low):
        t = named[-1] if named else state.get("dest")
        if t:
            rows = q("""SELECT DISTINCT p.name, p.offset_min FROM pickups p JOIN routes r ON r.id=p.route_id
                        WHERE p.active=1 AND (r.dest=? OR r.origin=?) ORDER BY (p.offset_min IS NULL), p.offset_min""", (t, t))
            names = [x["name"] for x in rows if x["name"].strip().lower() != t.strip().lower()]
            if names:
                return dict(text=f"Boarding stations on the **{t}** road: " + ", ".join(names) + ". You choose yours when you book, and you can pick the one closest to you.",
                            links=[_link("Search buses", _search_url("", t, ""))]), state
        return dict(text="Boarding stations are every station along the route, and you choose yours when you book. Which route are you travelling? e.g. **boarding stations for Kitwe**.",
                    chips=[f"Boarding stations for {n}" for n in list(dict.fromkeys(x['dest'] for x in q("SELECT dest FROM routes WHERE active=1 LIMIT 4")))][:4]), state

    # ---- fares / routes
    fare_q = re.search(r"\b(fare|fares|price|prices|cost|how much|charge)\b", low)
    if (fare_q or re.search(r"\b(routes?|destinations?|where do you go|places)\b", low)) and not day and len(named) < 2:
        rows = q("SELECT origin, dest, fare, duration_min FROM routes WHERE active=1 ORDER BY origin, dest")
        if named: rows = [r for r in rows if r["origin"] in named or r["dest"] in named] or rows
        if not rows: return dict(text="No routes are set up yet."), state
        lines = "\n".join(f"- {r['origin']} to {r['dest']}: **{_money(r['fare'])}**" + (f" ({r['duration_min'] // 60} h {r['duration_min'] % 60:02d} min)" if r["duration_min"] else "") for r in rows[:12])
        return dict(text="Standard fares per seat:\n" + lines, chips=["Buses to Kitwe tomorrow", "How do I pay?"]), state

    # ---- trip search
    if named or day or re.search(r"\b(buses?|trips?|depart|leav|schedule|timetable|seats? available|available)\b", low):
        o = d = ""
        m = re.search(r"\bfrom\s+(\S+)", low)
        if len(named) >= 2:
            o, d = named[0], named[1]
            if m and difflib.get_close_matches(m[1], [named[1].lower()], 1, 0.8): o, d = named[1], named[0]
        elif len(named) == 1:
            if m and difflib.get_close_matches(m[1], [named[0].lower()], 1, 0.8): o = named[0]
            else: d = named[0]
        else:
            o, d = state.get("from", ""), state.get("dest", "")
        if not named and not (state.get("from") or state.get("dest")):
            return dict(text="Where are you travelling? For example **Lusaka to Kitwe tomorrow**.", chips=CHIPS[:3]), state
        state.update({"from": o, "dest": d})
        ds = day.isoformat() if day else ""
        rows = _trips(o, d, ds)
        # one-town query that matched nothing as destination: try as origin
        if not rows and named and len(named) == 1 and not o:
            o2, d2 = named[0], ""; rows = _trips(o2, d2, ds)
            if rows: o, d = o2, d2
        label = (f"{o} to {d}" if o and d else f"from {o}" if o else f"to {d}" if d else "all routes")
        when = (" " + (dword or _fmt_day(day))) if day else ""
        if not rows:
            alt = _trips(o, d, "")
            msg = f"I found no open buses {label}{when}."
            if alt: msg += f" The next ones are on {_fmt_day(datetime.strptime(alt[0]['dep_at'][:10], '%Y-%m-%d').date())}."
            return dict(text=msg + " Try another day or check the search page.", links=[_link("Search buses", _search_url(o, d, ds))], chips=CHIPS[:3]), state
        lines = []; links = []; spoken = []
        for t in rows:
            left = max(0, int(t["cap"] or 0) - int(t["used"] or 0))
            dt = datetime.strptime(t["dep_at"][:16], "%Y-%m-%d %H:%M")
            lines.append(f"- {t['origin']} to {t['dest']} · {dt.strftime('%a %d %b %H:%M')} · {_money(t['fare'])} · " + (f"{left} seats left" if left else ("**seats full, extra places available**" if _ob() else "**full**")))
            if len(spoken) < 3: spoken.append(f"at {dt.strftime('%H:%M')} for {_money(t['fare'])}, with " + (f"{left} seats left" if left else ("no seats left, but extra places can be booked" if _ob() else "no seats left")))
            if len(links) < 3 and (left or _ob()): links.append(_link(f"Book {dt.strftime('%a %H:%M')}" if not day else f"Book {dt.strftime('%H:%M')}", f"/trip/{t['id']}"))
        say = (f"Good news, I found {len(rows)} bus{'es' if len(rows) != 1 else ''} {label}{when}. " if len(rows) else "") + ("It leaves " if len(rows) == 1 else "They leave ") + ("; ".join(spoken)) + ". Tap Book to choose your seat."
        return dict(text=f"Open buses {label}{when}:\n" + "\n".join(lines), say=say, links=links + [_link("See all", _search_url(o, d, ds))]), state

    return dict(text="I'm not sure about that one. I can help with buses, fares, boarding stations, payment, refunds, and checking a ticket or parcel. For anything else, please ask at the station counter.",
                chips=CHIPS), state
