"""Payment gateways. 'test' works with no credentials. 'momo' (MTN MoMo Collections 'requesttopay')
and 'tingg' are wired to the providers' documented flows but need your merchant credentials
(Settings) and a check against the provider's current docs before going live."""
import uuid, base64
from .db import cfg, q1
from .core import network_of

class Result(dict): pass

def methods():
    return [("tingg", "Pay with Tingg")]

def start(booking, method, phone):
    g = cfg("gateway", "test")
    if g == "test": return Result(ok=True, ext_ref="TEST-" + uuid.uuid4().hex[:10], provider="test", mode="sim",
                                  message="Test mode: approve the payment on the next screen.")
    if g in ("tingg", "momo"): return _tingg_start(booking, method, phone)
    return Result(ok=False, message="Payments are not configured.")

def check(payment):
    g = payment["provider"]
    if g == "momo": return _momo_check(payment)
    if g == "tingg": return _tingg_check(payment)
    return "pending"

# ---------------- MTN MoMo Collections ----------------
def _momo_token():
    import requests
    base = cfg("momo_base").rstrip("/")
    cred = base64.b64encode(f"{cfg('momo_api_user')}:{cfg('momo_api_key')}".encode()).decode()
    r = requests.post(base + "/collection/token/", headers={"Authorization": "Basic " + cred, "Ocp-Apim-Subscription-Key": cfg("momo_subscription_key")}, timeout=15)
    r.raise_for_status(); return r.json()["access_token"]

def _momo_start(b, phone):
    import requests
    try:
        ref = str(uuid.uuid4()); tok = _momo_token()
        r = requests.post(cfg("momo_base").rstrip("/") + "/collection/v1_0/requesttopay", timeout=20, json={
            "amount": f"{b['total']:.2f}", "currency": cfg("momo_currency", "ZMW"), "externalId": b["ref"],
            "payer": {"partyIdType": "MSISDN", "partyId": phone}, "payerMessage": "Bus ticket " + b["ref"], "payeeNote": "Ticket " + b["ref"]},
            headers={"Authorization": "Bearer " + tok, "X-Reference-Id": ref, "X-Target-Environment": cfg("momo_env", "sandbox"),
                     "Ocp-Apim-Subscription-Key": cfg("momo_subscription_key")})
        if r.status_code == 202: return Result(ok=True, ext_ref=ref, provider="momo", mode="push", message="Approve the payment prompt on your phone.")
        return Result(ok=False, message=f"MTN did not accept the request (HTTP {r.status_code}).")
    except Exception as e:
        return Result(ok=False, message="Could not reach MTN MoMo: " + str(e)[:100])

def _momo_check(p):
    import requests
    try:
        tok = _momo_token()
        r = requests.get(cfg("momo_base").rstrip("/") + "/collection/v1_0/requesttopay/" + p["ext_ref"], timeout=15,
                         headers={"Authorization": "Bearer " + tok, "X-Target-Environment": cfg("momo_env", "sandbox"), "Ocp-Apim-Subscription-Key": cfg("momo_subscription_key")})
        s = r.json().get("status", "PENDING")
        return {"SUCCESSFUL": "success", "FAILED": "failed", "REJECTED": "failed", "TIMEOUT": "failed"}.get(s, "pending")
    except Exception:
        return "pending"

# ---------------- Tingg (Cellulant) Checkout v3, Express Checkout ----------------
# Flow: get an OAuth token, create an express checkout request, send the customer to Tingg's hosted
# page (mobile money or card), Tingg posts the result to /pay/callback/tingg and we confirm it with
# Tingg's "query request status" API before issuing the ticket.
_tok = {"v": "", "exp": 0}

def _t_host():
    custom = cfg("tingg_base").strip().rstrip("/")
    if custom: return custom
    return "https://api.tingg.africa" if cfg("tingg_env", "sandbox") == "production" else "https://api-approval.tingg.africa"

def _t_headers(tok=None):
    h = {"apiKey": cfg("tingg_api_key"), "Content-Type": "application/json"}
    if tok: h["Authorization"] = "Bearer " + tok
    return h

def _tingg_token():
    import requests, time
    if _tok["v"] and time.time() < _tok["exp"] - 30: return _tok["v"]
    r = requests.post(_t_host() + "/v1/oauth/token/request", headers=_t_headers(), timeout=20,
                      json={"client_id": cfg("tingg_client_id"), "client_secret": cfg("tingg_client_secret"), "grant_type": "client_credentials"})
    r.raise_for_status(); j = r.json()
    _tok["v"] = j["access_token"]; _tok["exp"] = time.time() + int(j.get("expires_in", 300))
    return _tok["v"]

def find_key(o, key):
    """Find a key anywhere in a JSON structure (Tingg wraps results differently per call)."""
    if isinstance(o, dict):
        if key in o: return o[key]
        for v in o.values():
            r = find_key(v, key)
            if r is not None: return r
    elif isinstance(o, list):
        for v in o:
            r = find_key(v, key)
            if r is not None: return r
    return None

def _e164(phone):
    p = "".join(ch for ch in (phone or "") if ch.isdigit())
    if p.startswith("0"): p = "260" + p[1:]
    return p

def svc_code(ref):
    """Tingg service/pay code for the route of this booking; falls back to the one in Settings."""
    r = q1("SELECT r.tingg_code c FROM bookings b JOIN trips t ON t.id=b.trip_id JOIN routes r ON r.id=t.route_id WHERE b.ref=?", (ref,))
    return ((r["c"] if r else "") or "").strip() or cfg("tingg_service_code").strip()

def _tingg_push(b, method, phone, code):
    """Tingg Custom Checkout: create the checkout request, then charge it, so Tingg sends the USSD/STK prompt for the exact amount to the customer's number."""
    import requests
    base = cfg("public_url").rstrip("/"); names = (b["name"] or "Customer").split(None, 1); tok = _tingg_token(); ms = _e164(phone)
    pay = {"merchant_transaction_id": b["ref"], "service_code": svc_code(b["ref"]), "country_code": "ZM", "currency_code": "ZMW", "request_amount": round(float(b["total"]), 2),
           "request_description": ("Bus ticket " + b["ref"])[:100], "account_number": b["ref"][:15], "msisdn": ms, "payment_option_code": code,
           "customer_first_name": names[0][:40], "customer_last_name": (names[1] if len(names) > 1 else "Passenger")[:40], "payer_mode": "MOBILE", "language_code": "en",
           "callback_url": base + "/pay/callback/tingg?k=" + cfg("api_token"), "success_redirect_url": base + "/pay/" + b["ref"], "fail_redirect_url": base + "/pay/" + b["ref"]}
    r = requests.post(_t_host() + "/v3/checkout-api/checkout-request/custom-request", headers=_t_headers(tok), json=pay, timeout=25)
    j = r.json() if r.content else {}; cid = find_key(j, "checkout_request_id")
    if not (r.ok and cid): return Result(ok=False, message=f"Tingg did not accept the payment request (HTTP {r.status_code}). Try again or pay at the counter.")
    ch = {"checkout_request_id": cid, "payment_option_code": code, "msisdn": ms, "merchant_transaction_id": b["ref"], "service_code": svc_code(b["ref"]),
          "amount": round(float(b["total"]), 2), "currency_code": "ZMW"}
    r2 = requests.post(_t_host() + "/v3/checkout-api/checkout-request/charge", headers=_t_headers(tok), json=ch, timeout=25)
    j2 = r2.json() if r2.content else {}; sc = find_key(j2, "status_code")
    if r2.ok and str(sc) in ("200", "139", "None", ""): return Result(ok=True, ext_ref=b["ref"], provider="tingg", mode="push", message="Check your phone: a payment prompt for " + f"K{b['total']:.2f}" + " is on its way. Enter your PIN to pay.")
    return Result(ok=False, message="The payment prompt could not be sent: " + str(find_key(j2, "status_description") or f"HTTP {r2.status_code}")[:120])

def _tingg_start(b, method, phone):
    import requests
    if not (cfg("tingg_api_key") and cfg("tingg_client_id") and cfg("tingg_client_secret") and svc_code(b["ref"])):
        return Result(ok=False, message="Tingg is not set up yet. An admin must enter the Tingg keys in Settings.")
    base = cfg("public_url").rstrip("/")
    names = (b["name"] or "Customer").split(None, 1)
    try:
        net = method if method in ("mtn", "airtel", "zamtel") else network_of(phone)
        code = cfg("tingg_code_" + net).strip() if net else ""
        if code: return _tingg_push(b, method, phone, code)
        tok = _tingg_token()
        payload = {"customer_first_name": names[0][:40], "customer_last_name": (names[1] if len(names) > 1 else "Passenger")[:40], "msisdn": _e164(phone),
                   "account_number": b["ref"][:15], "request_amount": f"{b['total']:.2f}", "merchant_transaction_id": b["ref"], "service_code": svc_code(b["ref"]),
                   "country_code": "ZMB", "currency_code": "ZMW", "request_description": ("Bus ticket " + b["ref"])[:100],
                   "callback_url": base + "/pay/callback/tingg?k=" + cfg("api_token"),
                   "success_redirect_url": base + "/pay/" + b["ref"], "fail_redirect_url": base + "/pay/" + b["ref"]}
        r = requests.post(_t_host() + "/v3/checkout-api/checkout-request/express-request", headers=_t_headers(tok), json=payload, timeout=25)
        j = r.json() if r.content else {}
        url = find_key(j, "short_url") or find_key(j, "long_url")
        if r.ok and url: return Result(ok=True, ext_ref=b["ref"], provider="tingg", mode="redirect", url=url, message="Taking you to Tingg to pay...")
        return Result(ok=False, message=f"Tingg did not give a payment page (HTTP {r.status_code}). Ask the cashier or try again.")
    except Exception as e:
        return Result(ok=False, message="Could not reach Tingg: " + str(e)[:100])

def pay_link(b, phone):
    """A Tingg payment page link with the customer's number and the exact amount already filled in (and the mobile money
    option already chosen when its code is known). The customer only approves and enters the PIN."""
    import requests
    base = cfg("public_url").rstrip("/")
    quick = base + "/pay/" + b["ref"] + "/go"
    if cfg("gateway", "test") == "test" or not (cfg("tingg_api_key") and cfg("tingg_client_id") and cfg("tingg_client_secret") and svc_code(b["ref"])):
        return Result(ok=True, url=quick, mode="link", message="Test mode: this link opens the payment page of the booking (real Tingg links need the Tingg keys in Settings).")
    names = (b["name"] or "Customer").split(None, 1)
    try:
        net = network_of(phone); code = cfg("tingg_code_" + net).strip() if net else ""
        payload = {"customer_first_name": names[0][:40], "customer_last_name": (names[1] if len(names) > 1 else "Passenger")[:40], "msisdn": _e164(phone),
                   "account_number": b["ref"][:15], "request_amount": f"{b['total']:.2f}", "merchant_transaction_id": b["ref"], "service_code": svc_code(b["ref"]),
                   "country_code": "ZMB", "currency_code": "ZMW", "request_description": ("Bus ticket " + b["ref"])[:100],
                   "callback_url": base + "/pay/callback/tingg?k=" + cfg("api_token"),
                   "success_redirect_url": base + "/pay/" + b["ref"], "fail_redirect_url": base + "/pay/" + b["ref"]}
        if code: payload["payment_option_code"] = code
        if b["expires_at"]: payload["due_date"] = b["expires_at"][:19].replace("T", " ")
        r = requests.post(_t_host() + "/v3/checkout-api/checkout-request/express-request", headers=_t_headers(_tingg_token()), json=payload, timeout=25)
        j = r.json() if r.content else {}
        url = find_key(j, "short_url") or find_key(j, "long_url")
        if r.ok and url: return Result(ok=True, url=url, mode="link", message="Tingg payment link ready.")
        return Result(ok=False, message=f"Tingg did not give a payment link (HTTP {r.status_code}).")
    except Exception as e:
        return Result(ok=False, message="Could not reach Tingg: " + str(e)[:100])

def tingg_query(ref):
    """Ask Tingg for the real status of a booking's request. Returns (status_code or None, amount_paid)."""
    import requests
    try:
        tok = _tingg_token()
        r = requests.get(f"{_t_host()}/v3/checkout-api/query/{svc_code(ref)}/{ref}", headers=_t_headers(tok), timeout=20)
        if not r.ok: return None, 0.0
        j = r.json(); code = find_key(j, "request_status_code"); amt = find_key(j, "amount_paid")
        try: amt = float(amt or 0)
        except Exception: amt = 0.0
        return (int(code) if code is not None else None), amt
    except Exception:
        return None, 0.0

def _tingg_check(p):
    code, _ = tingg_query(p["ext_ref"])
    if code == 178: return "success"
    if code in (129, 99, 101, 102, 179): return "failed"
    return "pending"
