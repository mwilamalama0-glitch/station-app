"""Customer language selection: English, Bemba, Nyanja.
Text on public pages is swapped after the page is built. Anything not listed stays in English."""
import re

LANGS = {"en": "English", "bem": "Bemba", "nya": "Nyanja", "ton": "Tonga", "loz": "Lozi", "swa": "Kiswahili", "fra": "Français", "por": "Português"}

# English -> (Bemba, Nyanja). Short entries (under 12 letters) match a whole piece of text only.
T = {
"Book a ticket": ("Bokelesha tikiti", "Gulani tikiti"),
"Buses loading now": ("Amabasi yalepakila nomba", "Mabasi akukweza tsopano"),
"Find my ticket": ("Fwaya tikiti yandi", "Pezani tikiti yanga"),
"Track a parcel or courier": ("Mona parcel nelyo courier", "Tsatirani parcel kapena courier"),
"Staff": ("Ababomba", "Antchito"),
"Home": ("Ku Ng'anda", "Kunyumba"),
"Buses": ("Amabasi", "Mabasi"),
"Ticket": ("Tikiti", "Tikiti"),
"Track": ("Mona", "Tsatani"),
"Book your bus ticket": ("Bokelesha tikiti ya basi", "Gulani tikiti ya basi"),
"online": ("pa intaneti", "pa intaneti"),
"Choose your seat and pay securely with Tingg: mobile money or card.": ("Sala icipuna cenu no kulipila bwino pa Tingg: mobile money nelyo kadi.", "Sankhani mpando wanu ndipo lipirani motetezeka pa Tingg: mobile money kapena khadi."),
"Pick your seat in seconds.": ("Sala icipuna cenu mu mashondo.", "Sankhani mpando wanu mumasekondi."),
"Approve the payment on your phone.": ("Vomberesha ukulipila pa foni yenu.", "Vomerezani malipiro pa foni yanu."),
"Show your QR ticket at the door.": ("Londolola tikiti ya QR pa mulyango.", "Onetsani tikiti ya QR pa khomo."),
"Watch your bus come to you.": ("Mone ibasi ilesa kuli imwe.", "Onani basi yanu ikubwera kwa inu."),
"From": ("Ukufuma", "Kuchokera"), "To": ("Ukuya", "Kupita"),
"Any town": ("Umusumba uli onse", "Tauni iliyonse"),
"Travel date": ("Bushiku bwa mwendo", "Tsiku loyenda"),
"Return date (return tickets)": ("Bushiku bwa kubwelela (tikiti ya kubwelela)", "Tsiku lobwerera (tikiti yobwerera)"),
"Journey": ("Ulwendo", "Ulendo"),
"Any": ("Iili yonse", "Iliyonse"), "One way": ("Ukuya fye", "Njira imodzi"), "Return": ("Ukubwelela", "Kubwerera"), "Connection": ("Ukusintha", "Kusinthana"),
"Your last searches": ("Ifyo mwafwaya pa kupwa", "Zomwe munafufuza posachedwa"),
"Sort:": ("Pangila:", "Sanjani:"), "Earliest": ("Ya ntanshi", "Yoyamba"), "Cheapest": ("Iya mutengo wapamunshi", "Yotsika mtengo"), "Fastest": ("Iyabwangu", "Yachangu"), "Most seats": ("Ifipuna ifingi", "Mipando yambiri"),
"Choose your seat": ("Sala icipuna cenu", "Sankhani mpando wanu"), "Pay for your trip": ("Lipila ulwendo lwenu", "Lipirani ulendo wanu"), "Ticket details": ("Ifyakumwenu pa tikiti", "Zambiri za tikiti"), "Track a parcel": ("Mona parcel", "Tsatirani parcel"),
"Where is my bus?": ("Ibasi yandi ili kwi?", "Basi yanga ili kuti?"),
"Search trips": ("Fwaya ingendo", "Sakani maulendo"),
"One way, direct bus": ("Ukuya fye, ibasi ya mu nshila imo", "Njira imodzi, basi yolunjika"),
"Any (direct or connecting)": ("Iili yonse (ya mu nshila imo nelyo ukusintha)", "Iliyonse (yolunjika kapena yosinthana)"),
"Return ticket (go and come back)": ("Tikiti ya kubwelela (ukuya no kubwela)", "Tikiti yobwerera (kupita ndi kubwerera)"),
"With a connection (change buses)": ("Ukusintha amabasi", "Yosinthana mabasi"),
"Your journey, start to finish": ("Ulwendo lwenu, ukufuma ku kupwa", "Ulendo wanu, kuyambira mpaka kumapeto"),
"Say where you are going": ("Lombeni uko mulefwaya ukuya", "Nenani kumene mukupita"),
"Pick your seat and where to join": ("Sala icipuna na pa kwingila", "Sankhani mpando ndi pokwerera"),
"Approve on your phone": ("Vomberesha pa foni", "Vomerezani pa foni"),
"Your ticket arrives": ("Tikiti yenu ilefika", "Tikiti yanu ikubwera"),
"Ride and watch the bus": ("Yenda no kumona ibasi", "Yendani ndi kuona basi"),
"Start my journey": ("Tampa ulwendo lwandi", "Yambani ulendo wanga"),
"Already booked?": ("Mwabokelesha kale?", "Mwagula kale?"),
"Install this app on your phone": ("Ikala iyi app pa foni yenu", "Ikani app iyi pa foni yanu"),
"Updates every 30 seconds. Book a seat on a loading bus below.": ("Ilesintuka pa mashondo 30 onse. Bokelesha icipuna pa basi ilepakila.", "Imasinthidwa masekondi 30 aliwonse. Gulani mpando pa basi yomwe ikukweza."),
"No buses are in the line-up right now.": ("Takuli amabasi mu mulongo nomba.", "Palibe mabasi pamzere pano."),
"Search scheduled trips": ("Fwaya ingendo shapangwa", "Sakani maulendo okonzedwa"),
"LOADING": ("ILEPAKILA", "IKUKWEZA"), "Full": ("Yaisula", "Yadzaza"),
"Choose seat": ("Sala icipuna", "Sankhani mpando"),
"Next in line:": ("Ilukonkapo:", "Yotsatira:"),
"Booking reference": ("Inambala ya kubokelesha", "Nambala ya booking"),
"Phone used to book": ("Foni mwabomfya ukubokelesha", "Foni yomwe mwagwiritsa ntchito"),
"Show ticket": ("Londolola tikiti", "Onetsani tikiti"),
"per seat": ("pa cipuna conse", "pa mpando uliwonse"),
"seats left": ("ifipuna ifisheleko", "mipando yotsala"),
"seats free": ("ifipuna ifisheleko", "mipando yotsala"),
"Choose seats": ("Sala ifipuna", "Sankhani mipando"),
"Leaves": ("Alefuma", "Ananyamuka"),
"Fare": ("Indalama ya mwendo", "Ndalama ya ulendo"),
"Bus": ("Ibasi", "Basi"),
"This bus is full.": ("Ibasi yaisula.", "Basi iyi yadzaza."),
"Book a return ticket": ("Bokelesha tikiti ya kubwelela", "Gulani tikiti yobwerera"),
"1. Where should the bus pick you up?": ("1. Ibasi ikutole kwi?", "1. Basi ikunyamulireni kuti?"),
"At the bus station": ("Pa siteshoni ya mabasi", "Pa siteshoni ya mabasi"),
"Another place along the road": ("Apo napamo mu nshila", "Malo ena m'mbali mwa msewu"),
"Where do you get off?": ("Mulefwaya ukushika kwi?", "Mudzatsika kuti?"),
"3. Your details": ("3. Ifintu fyenu", "3. Zambiri zanu"),
"Your name": ("Ishina lyenu", "Dzina lanu"),
"Mobile number (ticket is sent here)": ("Inambala ya foni (tikiti ilatumwa kuno)", "Nambala ya foni (tikiti imatumizidwa kuno)"),
"Total:": ("Fyonse:", "Chiwerengero:"),
"Continue to payment": ("Landilila ku kulipila", "Pitirizani ku malipiro"),
"How do you want to pay?": ("Mulefwaya ukulipila shani?", "Mukufuna kulipira bwanji?"),
"Pay at the station": ("Lipila pa siteshoni", "Lipirani pa siteshoni"),
"Mobile money number": ("Inambala ya mobile money", "Nambala ya mobile money"),
"Pay": ("Lipila", "Lipirani"),
"Cancel booking": ("Leka ukubokelesha", "Letsani booking"),
"Waiting for payment": ("Tulelolela ukulipila", "Tikudikira malipiro"),
"Payment received": ("Ukulipila kwafika", "Malipiro alandiridwa"),
"Seats reserved": ("Ifipuna fyasungwa", "Mipando yasungidwa"),
"Back": ("Bwelela", "Bwerera"), "Cash": ("Indalama", "Ndalama"),
"BUS TICKET": ("TIKITI YA BASI", "TIKITI YA BASI"),
"Passenger": ("Umuyendi", "Wokwera"),
"Date": ("Bushiku", "Tsiku"), "Departs": ("Alefuma", "Ananyamuka"),
"Boarding station": ("Apo bakutolela", "Malo onyamulira"),
"Get off at": ("Shika pa", "Tsikani pa"),
"SEAT": ("ICIPUNA", "MPANDO"),
"Save ticket (PDF)": ("Sunga tikiti (PDF)", "Sungani tikiti (PDF)"),
"Share on WhatsApp": ("Tuma pa WhatsApp", "Tumizani pa WhatsApp"),
"Add to calendar": ("Twala ku kalenda", "Onjezani ku kalendala"),
"Track my bus": ("Mona ibasi yandi", "Tsatani basi yanga"),
"Change travel date": ("Sintha bushiku bwa mwendo", "Sinthani tsiku loyenda"),
"Track a parcel or courier item": ("Mona parcel nelyo courier", "Tsatirani parcel kapena courier"),
"Tracking number": ("Inambala ya kumona", "Nambala yotsatira"),
"Where is my bus?": ("Ibasi yandi ili kwi?", "Basi yanga ili kuti?"),
"Filters": ("Ifya kusefya", "Zosefera"),
"Clear filters": ("Fumyapo ifya kusefya", "Chotsani zosefera"),
"Departure time": ("Inshita ya kufuma", "Nthawi yonyamuka"),
"No trips match. Try another date or route.": ("Takuli ingendo. Eba bushiku bumbi nelyo inshila imbi.", "Palibe maulendo. Yesani tsiku lina kapena njira ina."),
"seat left": ("icipuna cisheleko", "mpando wotsala"),
"Welcome": ("Mwaiseni", "Takulandirani"), "Choose your language": ("Sala ululimi lwenu", "Sankhani chilankhulo chanu"), "Choose how it looks": ("Sala ifyo mulefwaya ukumona", "Sankhani momwe chikuwonekera"),
"Dark": ("Dark", "Mdima"), "Light": ("Light", "Kuwala"), "Continue": ("Landilila", "Pitirizani"),
}
KEYS = list(T)
from . import i18n_more as M
for _n, _l in (("FRA", M.FRA), ("POR", M.POR), ("SWA", M.SWA)):
    assert len(_l) == len(KEYS), (_n, len(_l), len(KEYS))
D = {"bem": {k: v[0] for k, v in T.items()}, "nya": {k: v[1] for k, v in T.items()},
     "fra": dict(zip(KEYS, M.FRA)), "por": dict(zip(KEYS, M.POR)), "swa": dict(zip(KEYS, M.SWA)), "ton": dict(M.TON), "loz": dict(M.LOZ)}
from . import i18n_extra as _X
for _c, _d in _X.X.items():
    for _k, _v in _d.items(): D[_c].setdefault(_k, _v)
IDX = {c: c for c in D}
_LONG = {c: sorted((k for k in d if len(k) >= 12), key=len, reverse=True) for c, d in D.items()}
_TEXT = re.compile(r"(^|>)([^<>]+)(?=<|$)")
_ATTR = re.compile(r'(placeholder|title|aria-label)="([^"]+)"')


def pick(code):
    return code if code in LANGS else "en"


def _tr(txt, code):
    s = txt.strip()
    if not s: return txt
    d = D[code]
    if s in d: return txt.replace(s, d[s])
    out = txt
    for k in _LONG[code]:
        if k in out: out = out.replace(k, d[k])
    return out


def translate(html, code):
    if code not in D: return html
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>|<svg\b.*?</svg>)", html, flags=re.S)
    for n in range(0, len(parts), 2):
        p = _TEXT.sub(lambda m: m.group(1) + _tr(m.group(2), code), parts[n])
        parts[n] = _ATTR.sub(lambda m: f'{m.group(1)}="{_tr(m.group(2), code)}"', p)
    return "".join(parts)
