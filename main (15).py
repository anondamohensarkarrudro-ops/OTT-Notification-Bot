"""
AS Notifier Bot — v10  (ZEE5 + SonyLIV + SunNXT • প্রোমো/স্পয়লার • Replit-রেডি)

Render-এ চালানোর নিয়ম (নিচে Replit-এর মতোই Environment Variables-এ BOT_TOKEN দিন):
  1) এই ফাইলটা main.py নামে রাখুন
  2) বাঁদিকের 🔒 Secrets-এ BOT_TOKEN বসান (কোডে টোকেন লিখবেন না)
     দরকার হলে PROXY_URL ও OWNER_ID ও Secrets-এ দিতে পারেন
  3) Run চাপুন (requests লাইব্রেরি Replit নিজেই ইনস্টল করে নেয়)

কমান্ড: /start /latest /shows /settings /notify /status /help
অ্যাডমিনের জন্য: /add /remove /test /extras /restart /backupmenu /backup /restore
          (বটে সরাসরি ZEE5/SonyLIV/SunNXT সিরিয়ালের লিংক পাঠালেও সিরিয়াল যোগ হয়ে যাবে)
"""

import base64
import hashlib
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html import escape, unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, quote, urljoin, urlparse, urlunparse

import requests
from requests.adapters import HTTPAdapter

# ======================= শুধু এই অংশ বদলান =======================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()          # Replit Secrets থেকে আসবে
OWNER_ID = int(os.getenv("OWNER_ID", "8032210356"))      # আপনার Telegram ID

# সিরিয়ালের লিংক এখানে দিন (প্রতিটা আলাদা লাইনে, শেষে কমা)।
# নতুন সিরিয়াল চাইলে বটে লিংক পাঠিয়েও যোগ করা যায় — কোড খুলতে হবে না।
SHOW_LINKS = [
    "https://www.zee5.com/tv-shows/details/sashuri-boumar-rannaghar/0-6-4z5990769",
    "https://www.zee5.com/tv-shows/details/kamala-nibas/0-6-4z5906917",
    "https://www.sonyliv.com/shows/bade-achhe-lagte-hai-bengali-1790007692",
    "https://www.sonyliv.com/shows/kailasher-mahagatha-1790007852",
    "https://www.sunnxt.com/suntv-bengali-serial-chhanagiri-episodeno94-Nov10-2026/detail/269634/282860",
    # "https://www.zee5.com/tv-shows/details/নাম/0-6-xxxxxxxx",
    # "https://www.sonyliv.com/shows/নাম-1790000000",
    # "https://www.sunnxt.com/নাম/detail/123456/0",
]

SUNNXT_INTERVAL = float(os.getenv("SUNNXT_INTERVAL", "1"))
ZEE5_INTERVAL = float(os.getenv("ZEE5_INTERVAL", "2"))       # ZEE5 চেক (সেকেন্ড)
SONY_INTERVAL = float(os.getenv("SONY_INTERVAL", "2"))       # SonyLIV চেক (সেকেন্ড)   # SunNXT আলাদা ও ফাস্ট চেক (সেকেন্ড)
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "5"))  # কত সেকেন্ড পরপর চেক (কম = ফাস্ট, ব্লকের ঝুঁকি বেশি)
WORKERS = 12                                              # একসাথে কয়টা শো চেক হবে
PROXY_URL = os.getenv("PROXY_URL", "")                    # ZEE5 ব্লক করলে ইন্ডিয়ান প্রক্সি, নইলে ফাঁকা
TZ_HOURS = float(os.getenv("TZ_HOURS", "6"))              # সময় দেখানোর জন্য: বাংলাদেশ = 6, ভারত = 5.5
BRAND = "AS Notifier Bot"
STATE_FILE = "state.json"
HASHTAGS = "#NewEpisode #{platform} #ASNotifierBot"
PAGE_SIZE = 8                                             # সিরিয়াল তালিকার প্রতি পেজে কয়টা
KEEPALIVE_PORT = int(os.getenv("PORT", "8080"))           # Replit-এর জন্য ছোট ওয়েব সার্ভার
ADMIN_IDS = {OWNER_ID} | {int(x) for x in re.findall(r"\d+", os.getenv("ADMIN_IDS", ""))}   # এক্সট্রা অ্যাডমিন চাইলে Secrets-এ ADMIN_IDS (কমা দিয়ে)
EXTRAS_INTERVAL = float(os.getenv("EXTRAS_INTERVAL", "10"))   # প্রোমো/স্পয়লার কত সেকেন্ড পরপর চেক হবে (কম = ফাস্ট)
SPOILER_WORDS = ("spoiler", "sneak peek", "sneak-peek")      # এই শব্দ থাকলে "এপিসোড স্পয়লার" ধরা হবে
PROMO_WORDS = ("promo", "teaser", "trailer", "preview")      # এই শব্দ থাকলে "প্রোমো" ধরা হবে
# ===============================================================

BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"
LAUNCH_URL = "https://launchapi.zee5.com/launch"
API = "https://gwapi.zee5.com/content/tvshow"
MAX_PAGES = 15
ZEE5_ON_AIR = os.getenv("ZEE5_ON_AIR", "true").strip().lower() not in ("false", "0", "no", "off")   # false দিলে on_air ফিল্টার বন্ধ (টেস্টের জন্য)
LINE = "━━━━━━━━━━━━━━━━"
LOCAL_TZ = timezone(timedelta(hours=TZ_HOURS))
ZLINK_RE = re.compile(r"https?://(?:www\.)?zee5\.com/(?:tv-shows|web-series|kids/kids-shows|kids/kids-show)/details/[^\s<>\"']+")
SLINK_RE = re.compile(r"https?://(?:www\.)?sonyliv\.com/shows/[^\s<>\"']+")
NLINK_RE = re.compile(r"https?://(?:www\.)?sunnxt\.com/[^\s<>\"'/]+/detail/\d+[^\s<>\"']*")
SUN_ID_RE = re.compile(r"sunnxt\.com/[^\s<>\"'/?#]+/detail/(\d+)")
ANY_LINK_RE = re.compile(ZLINK_RE.pattern + "|" + SLINK_RE.pattern + "|" + NLINK_RE.pattern)
SONY_ID_RE = re.compile(r"sonyliv\.com/shows/[^/?#\s]*?-(\d{10})(?:[/?#]|$)")

Z_HEADERS = {
    "Origin": "https://www.zee5.com",
    "Referer": "https://www.zee5.com/",
    "Cache-Control": "no-cache, no-store, max-age=0",
    "Pragma": "no-cache",
    "Sec-CH-UA-Platform": '"Android"',
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 8.0.0; SM-G955U Build/R16NW) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/87.0.4280.141 Mobile Safari/537.36"
    ),
}
PROXIES = {"http": PROXY_URL, "https": PROXY_URL} if PROXY_URL else None

# SonyLIV ভারতের বাইরে ব্লক করে। আলাদা প্রক্সি দিতে চাইলে SONY_PROXY_URL, নইলে PROXY_URL-ই ব্যবহার হবে
SONY_PROXY_URL = os.getenv("SONY_PROXY_URL", "") or PROXY_URL
SONY_PROXIES = {"http": SONY_PROXY_URL, "https": SONY_PROXY_URL} if SONY_PROXY_URL else None
SONY_API = "https://apiv2.sonyliv.com/AGL"
SONY_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.sonyliv.com",
    "Referer": "https://www.sonyliv.com",
    "Cache-Control": "no-cache, no-store, max-age=0",
    "Pragma": "no-cache",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
}

# SunNXT (সান এনএক্সটি) — লগইন ছাড়াই চলে, শুধু এই হেডারগুলো লাগে। প্রক্সি লাগলে SUNNXT_PROXY_URL দিন
SUNNXT_PROXY_URL = os.getenv("SUNNXT_PROXY_URL", "")
SUNNXT_PROXIES = {"http": SUNNXT_PROXY_URL, "https": SUNNXT_PROXY_URL} if SUNNXT_PROXY_URL else None
SUNNXT_API = "https://api.sunnxt.com/content/v3/vods"
SUNNXT_WEB = "https://www.sunnxt.com"
SUNNXT_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": SUNNXT_WEB,
    "Referer": SUNNXT_WEB + "/",
    "ContentLanguage": "bengali",
    "accept-language": "en",
    "x-ucv": "7",
    "Cache-Control": "no-cache, no-store, max-age=0",      # CDN-এর পুরনো কপি যেন না আসে (দেরির বড় কারণ)
    "Pragma": "no-cache",
    "X-myplex-platform": "browser",
    "User-Agent": ("Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"),
}

LANGUAGE_NAMES = {
    "bengali": "Bengali (বাংলা)", "hindi": "Hindi (हिन्दी)", "tamil": "Tamil (தமிழ்)",
    "telugu": "Telugu (తెలుగు)", "malayalam": "Malayalam (മലയാളം)", "kannada": "Kannada (ಕನ್ನಡ)",
    "marathi": "Marathi (मराठी)",
    "bn": "Bengali (বাংলা)", "en": "English", "gu": "Gujarati (ગુજરાતી)",
    "hi": "Hindi (हिन्दी)", "kn": "Kannada (ಕನ್ನಡ)", "ml": "Malayalam (മലയാളം)",
    "mr": "Marathi (मराठी)", "or": "Odia (ଓଡ଼ିଆ)", "pa": "Punjabi (ਪੰਜਾਬੀ)",
    "ta": "Tamil (தமிழ்)", "te": "Telugu (తెలుగు)", "ur": "Urdu (اردو)",
    "ben": "Bengali (বাংলা)", "hin": "Hindi (हिन्दी)", "eng": "English", "tam": "Tamil (தமிழ்)",
    "tel": "Telugu (తెలుగు)", "mal": "Malayalam (മലയാളം)", "kan": "Kannada (ಕನ್ನಡ)",
    "mar": "Marathi (मराठी)", "guj": "Gujarati (ગુજરાતી)", "pun": "Punjabi (ਪੰਜਾਬੀ)", "pan": "Punjabi (ਪੰਜਾਬੀ)",
    "ori": "Odia (ଓଡ଼ିଆ)", "odi": "Odia (ଓଡ଼ିଆ)", "urd": "Urdu (اردو)", "english": "English",
    "gujarati": "Gujarati (ગુજરાતી)", "punjabi": "Punjabi (ਪੰਜਾਬੀ)", "odia": "Odia (ଓଡ଼ିଆ)", "urdu": "Urdu (اردو)",
}

lock = threading.RLock()
season_cache = {}
runtime = {"last_check": None, "cycle": 0.0, "started": time.time(), "sent": 0}
blocks = {p: {"until": 0.0, "wait": 20, "alerted": False} for p in ("zee5", "sony", "sunnxt")}
PNAME = {"zee5": "ZEE5", "sony": "SonyLIV", "sunnxt": "SunNXT"}


def is_sony(sid):
    return isinstance(sid, str) and sid.startswith("sl-")


def is_sun(sid):
    return isinstance(sid, str) and sid.startswith("sn-")


def provider(sid):
    if is_sun(sid):
        return "sunnxt"
    return "sony" if is_sony(sid) else "zee5"


def ptag(sid):
    if is_sun(sid):
        return "SN"
    return "SL" if is_sony(sid) else "Z5"


def track_breakdown():
    n_s = sum(1 for s in SHOW_SLUGS if is_sony(s))
    n_n = sum(1 for s in SHOW_SLUGS if is_sun(s))
    return f"ZEE5 {len(SHOW_SLUGS) - n_s - n_n}, SonyLIV {n_s}, SunNXT {n_n}"

state = {"seen": {}, "subs": {}, "names": {}, "latest": {}, "links": [], "removed": [], "seen_x": {}, "imgs": {}}
SHOW_SLUGS = {}    # শো আইডি -> লিংকের slug (ক্রম অনুযায়ী)

# থ্রেড পুল (একবারই বানানো হয়, বারবার নয় — তাই ফাস্ট)
check_pool = ThreadPoolExecutor(int(os.getenv("CHECK_THREADS", "40")), thread_name_prefix="check")
notify_pool = ThreadPoolExecutor(4, thread_name_prefix="notify")
fan_pool = ThreadPoolExecutor(12, thread_name_prefix="fan")
handler_pool = ThreadPoolExecutor(8, thread_name_prefix="handler")


class AccessDenied(RuntimeError):
    pass


def make_session(headers=None, proxy=False):
    """কানেকশন-পুলসহ সেশন: বারবার নতুন কানেকশন না খুলে আগেরটা ব্যবহার করে (দ্রুত)।"""
    s = requests.Session()
    ad = HTTPAdapter(pool_connections=32, pool_maxsize=64, max_retries=0)
    s.mount("https://", ad)
    s.mount("http://", ad)
    if headers:
        s.headers.update(headers)
    if proxy and PROXIES:
        s.proxies = PROXIES
    return s


tg_http = make_session()
owner_send_lock = threading.RLock()      # পিন-নোটিস মোছার সময় অন্য মেসেজ যেন মাঝে না ঢোকে
_tg_post = tg_http.post


def _locked_post(url, *a, **k):
    body = k.get("json") or k.get("data") or {}
    cid = body.get("chat_id") if isinstance(body, dict) else None
    if str(cid) == str(OWNER_ID) and ("/send" in url or "/copy" in url or "/forward" in url):
        with owner_send_lock:
            return _tg_post(url, *a, **k)
    return _tg_post(url, *a, **k)


tg_http.post = _locked_post
launch_http = make_session(proxy=True)
img_http = make_session(Z_HEADERS, proxy=True)


# ---------------------------------------------------------------- সেভ/লোড
_dirty = threading.Event()


def mark_dirty():
    _dirty.set()


def _is_hs(k, v):
    """পুরনো সেভ/ব্যাকআপে থেকে যাওয়া JioHotstar ডেটা চেনে।"""
    if str(k).startswith("hs-") or ":hs-" in str(k):
        return True
    if isinstance(v, str):
        return v.startswith("hs-") or "hotstar.com" in v
    return isinstance(v, dict) and (v.get("platform") == "JioHotstar" or str(v.get("sid", "")).startswith("hs-"))


def _drop_hs(o):
    if isinstance(o, dict):
        return {k: _drop_hs(v) for k, v in o.items() if not _is_hs(k, v)}
    if isinstance(o, list):
        return [_drop_hs(v) for v in o if not _is_hs("", v)]
    return o


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                state.update(json.load(f))
        except Exception as e:
            print("state লোড করা যায়নি:", e)
    for k in ("seen", "subs", "names", "latest", "seen_x", "imgs", "seen_cat", "syn", "cfg", "recent", "backfilled"):
        state.setdefault(k, {})
    for k in ("links", "removed"):
        state.setdefault(k, [])
    state["subs"].setdefault(str(OWNER_ID), {"on": True, "name": "Owner", "muted": []})


def save_state():
    with lock:
        data = json.dumps(state, ensure_ascii=False)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(data)
    os.replace(tmp, STATE_FILE)


def saver():
    """ডিস্কে সেভ ব্যাকগ্রাউন্ডে হয়, তাই চেকিং কখনো আটকে থাকে না।"""
    while True:
        _dirty.wait()
        time.sleep(0.5)
        _dirty.clear()
        try:
            save_state()
        except Exception as e:
            print("[সেভ ত্রুটি]", e)


def ensure_sub(chat_id, name=""):
    with lock:
        s = state["subs"].setdefault(str(chat_id), {"on": True, "name": name, "muted": []})
        s.setdefault("muted", [])
        s.setdefault("on", True)
        s.setdefault("promo", True)
        s.setdefault("spoiler", True)
        return s


# ---------------------------------------------------------------- Telegram
def tg(method, _t=30, **params):
    clean = {}
    for k, v in params.items():
        if v is None:
            continue
        clean[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
    for attempt in range(3):
        try:
            j = tg_http.post(f"{BASE}/{method}", data=clean, timeout=_t).json()
        except Exception as e:
            if method != "getUpdates":
                print(f"[Telegram {method} ত্রুটি] {e}")
            return {}
        if j.get("ok"):
            return j
        if j.get("error_code") == 429 and attempt < 2:
            time.sleep(j.get("parameters", {}).get("retry_after", 1) + 0.5)
            continue
        desc = j.get("description", "")
        if "not modified" not in desc:
            print(f"[Telegram {method}] {desc}")
        return j
    return {}


# ---------------------------------------------------------------- 🔙 Back (প্রতিটা স্ক্রিনে)
_nav = {}          # (chat_id, msg_id) -> {"cur": (text, markup), "stack": [পিছনের স্ক্রিনগুলো]}
_NAV_MAX = 2000


def _has_cb(markup, names):
    try:
        return any(b.get("callback_data") in names for row in markup["inline_keyboard"] for b in row)
    except Exception:
        return False


def _add_back(markup):
    """মূল মেনু ছাড়া প্রতিটা ইনলাইন স্ক্রিনের নিচে 🔙 Back বাটন যোগ করে।"""
    if not isinstance(markup, dict) or "inline_keyboard" not in markup:
        return markup
    if _has_cb(markup, {"toggle", "nav"}):
        return markup
    return {"inline_keyboard": list(markup["inline_keyboard"]) + [[{"text": "🔙 Back", "callback_data": "nav"}]]}


def _nav_state(key):
    st = _nav.get(key)
    if st is None:
        if len(_nav) >= _NAV_MAX:
            _nav.pop(next(iter(_nav)), None)
        st = _nav[key] = {"cur": None, "stack": []}
    return st


def send_text(chat_id, text, markup=None):
    show = _add_back(markup) if _has_cb(markup, {"home"}) else markup
    j = tg("sendMessage", chat_id=chat_id, text=text, parse_mode="HTML",
           disable_web_page_preview=True, reply_markup=show)
    try:
        mid = (j.get("result") or {}).get("message_id")
        if mid and markup:
            _nav_state((chat_id, mid))["cur"] = (text, markup)
    except Exception:
        pass
    return j


def edit_text(chat_id, msg_id, text, markup=None, _push=True):
    st = _nav_state((chat_id, msg_id))
    prev = st["cur"]
    if _push and prev and prev[0].split("\n", 1)[0] != text.split("\n", 1)[0]:
        st["stack"].append(prev)                     # অন্য স্ক্রিনে গেলে আগেরটা জমা; একই স্ক্রিন রিফ্রেশ হলে নয়
        del st["stack"][:-12]
    st["cur"] = (text, markup)
    return tg("editMessageText", chat_id=chat_id, message_id=msg_id, text=text,
              parse_mode="HTML", disable_web_page_preview=True, reply_markup=_add_back(markup))


def tg_upload_photo(chat_id, data, caption, markup):
    try:
        form = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
        if markup:
            form["reply_markup"] = json.dumps(markup)
        r = tg_http.post(f"{BASE}/sendPhoto", data=form,
                         files={"photo": ("thumb.jpg", data)}, timeout=60)
        return r.json()
    except Exception as e:
        print("[ছবি আপলোড ত্রুটি]", e)
        return {}


def photo_file_id(j):
    try:
        return j["result"]["photo"][-1]["file_id"]
    except Exception:
        return None


sony_img_http = make_session(SONY_HEADERS)
if SONY_PROXIES:
    sony_img_http.proxies = SONY_PROXIES
sn_img_http = make_session(SUNNXT_HEADERS)
if SUNNXT_PROXIES:
    sn_img_http.proxies = SUNNXT_PROXIES


def download_image(url):
    try:
        if "slivcdn" in url or "sonyliv" in url:
            r = sony_img_http.get(url, timeout=(5, 20))
        elif "sunnxt.com" in url:
            r = sn_img_http.get(url, timeout=(5, 20))
        else:
            r = img_http.get(url, timeout=(5, 20))
        ct = r.headers.get("Content-Type", "")
        if r.ok and ct.startswith("image") and 0 < len(r.content) <= 10 * 1024 * 1024:
            return r.content
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- হেল্পার
def show_name(sid):
    n = state["names"].get(sid)
    if n:
        return n
    slug = SHOW_SLUGS.get(sid, "")
    return slug.replace("-", " ").title() if slug else sid


def is_on(chat_id):
    return state["subs"].get(str(chat_id), {}).get("on", False)


def selected_count(chat_id):
    muted = set(ensure_sub(chat_id)["muted"])
    return sum(1 for s in SHOW_SLUGS if s not in muted)


def fmt_dt(ts):
    return datetime.fromtimestamp(ts, LOCAL_TZ).strftime("%d %b, %I:%M:%S %p")


def fmt_uptime(sec):
    sec = int(sec)
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m = r // 60
    return (f"{d} দিন " if d else "") + f"{h} ঘণ্টা {m} মিনিট"


# ---------------------------------------------------------------- OTT গ্রুপ • অ্যাডমিন • বাটন
OTT_ORDER = ("zee5", "sony", "sunnxt")
OTT_ICON = {"zee5": "🟣", "sony": "🔵", "sunnxt": "🟠"}
OTT_SHORT = {"z": "zee5", "s": "sony", "n": "sunnxt"}
OTT_CODE = {v: k for k, v in OTT_SHORT.items()}
KIND_META = {
    "episode": {"head": "🔔 <b>NEW EPISODE</b> ✨", "tag": "#NewEpisode", "word": "Episode", "title": "🔔 New Episode ✨"},
    "promo": {"head": "🎬 <b>NEW PROMO</b> ✨", "tag": "#NewPromo", "word": "Promo", "title": "🎞 New Promo 🔥"},
    "spoiler": {"head": "👀 <b>EPISODE SPOILER</b> ✨", "tag": "#EpisodeSpoiler", "word": "Spoiler", "title": "👀 Episode Spoiler ⚡"},
    "movie": {"head": "🎬 <b>NEW MOVIE</b> ✨", "tag": "#NewMovie", "word": "Movie", "title": "🎬 New Movie ✨",
              "icon": "🎬", "noun": "Movie"},
    "webseries": {"head": "🕸 <b>NEW WEB SERIES</b> ✨", "tag": "#NewWebSeries", "word": "Web Series", "title": "🕸 New Web Series 🔥",
                  "icon": "📺", "noun": "Web Series"},
    "cartoon": {"head": "🧸 <b>NEW CARTOON</b> ✨", "tag": "#NewCartoon", "word": "Cartoon", "title": "🧸 New Cartoon 🎈",
                "icon": "🧸", "noun": "Cartoon"},
}
KIND_META["trailer"] = {"head": "🎞 <b>NEW TRAILER</b> ✨", "tag": "#NewTrailer", "word": "Trailer", "title": "🎞 New Trailer 🔥",
                        "icon": "🎞", "noun": "Trailer/Promo"}
CATALOG_KINDS = ("movie", "webseries", "cartoon", "trailer")      # ক্যাপশন-ডিজাইন যেগুলোর (নাম-ভিত্তিক)
CATALOG_CONTENT = ("movie", "webseries", "cartoon")               # ক্যাটালগে যে ধরনগুলো খোঁজা হয়
TRAILER_WORDS = ("trailer", "teaser", "promo", "first look", "sneak peek", "glimpse", "announcement")


def _is_trailer(title="", sub=""):
    t = f"{title} {sub}".lower()
    return any(w in t for w in TRAILER_WORDS) or str(sub).upper() in ("TRAILER", "PROMO", "CLIP", "TEASER")
poll_state = {"offset": None}


def is_admin(uid):
    return uid in ADMIN_IDS


def grouped_ids(ids=None):
    """সিরিয়ালগুলো OTT ধরে সাজানো (ZEE5 -> SonyLIV), প্রতিটার ভেতরে আগের ক্রম।"""
    ids = list(SHOW_SLUGS) if ids is None else list(ids)
    return sorted(ids, key=lambda s: OTT_ORDER.index(provider(s)))


def count_by_ott():
    return {p: sum(1 for s in SHOW_SLUGS if provider(s) == p) for p in OTT_ORDER}


def ott_header_row(p, n):
    return [{"text": f"{OTT_ICON[p]} ━━ {PNAME[p]} ({n}) ━━", "callback_data": "noop"}]


SYN_KEYS = ("synopsis", "long_description", "longDesc", "description", "short_description",
            "shortDesc", "briefDescription", "storyline", "summary", "desc")
SYN_NESTED = ("metadata", "generalInfo", "content", "episode_details", "details", "content_info", "emfAttributes")


def clean_syn(v):
    if not isinstance(v, str):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", v)).split())


def trim_syn(t, n=350):
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(",;:-") + "…"


def find_synopsis(ep, title=""):
    """এপিসোডের নিজস্ব সারাংশ (OTT যে ফিল্ডে দেয় সেখান থেকে)। না পেলে ফাঁকা — কিছু বানানো হয় না।"""
    if not isinstance(ep, dict):
        return ""
    tn = (title or "").strip().lower()
    best = ""
    for d in [ep] + [ep[k] for k in SYN_NESTED if isinstance(ep.get(k), dict)]:
        for k in SYN_KEYS:
            t = clean_syn(d.get(k))
            if len(t) >= 25 and t.lower() != tn and len(t) > len(best):
                best = t
    return best                                   # কেটে ছোট করা হয় না — পুরোটাই


CLOSE_MARKUP = {"inline_keyboard": [[{"text": "✖ Close", "callback_data": "cl"}]]}


def syn_message(show, label, syn, scope="episode", part=None):
    head = "📖 <b>Episode Synopsis</b>" if scope == "episode" else "📖 <b>Serial Synopsis</b>"
    if part:
        head += f" <i>({part})</i>"
    t = f"{head}\n{LINE}\n<b>{escape(show or '')}</b>\n"
    if label and scope == "episode":
        t += f"🎞 <code>{escape(label)}</code>\n"
    body = escape(syn)
    return t + (f"\n<blockquote expandable>{body}</blockquote>" if len(syn) > 700 else f"\n<blockquote>{body}</blockquote>")


def _split_text(t, n=3000):
    out = []
    while len(t) > n:
        cut_at = max(t.rfind("\n", 0, n), t.rfind("। ", 0, n), t.rfind(". ", 0, n), t.rfind(" ", 0, n))
        if cut_at < n // 2:
            cut_at = n
        out.append(t[:cut_at + 1].strip())
        t = t[cut_at + 1:]
    if t.strip():
        out.append(t.strip())
    return out


def send_syn_full(chat_id, show, label, syn, scope="episode"):
    """সারাংশ যত বড়ই হোক পুরোটা পাঠায় — বেশি লম্বা হলে কয়েক অংশে।"""
    chunks = _split_text(syn)
    for n, ch in enumerate(chunks, 1):
        part = f"{n}/{len(chunks)}" if len(chunks) > 1 else None
        send_text(chat_id, syn_message(show, label, ch, scope, part),
                  CLOSE_MARKUP if n == len(chunks) else None)


def send_synopsis(chat_id, key):
    """নোটিফিকেশনের 📖 বাটন — সারাংশ আলাদা স্টোরে জমানো (অনেক পুরনো নোটিফিকেশনেও কাজ করে), কোনো API কল নেই।"""
    info = state.get("syn", {}).get(key) or state.get("imgs", {}).get(key)
    if not info or not info.get("syn"):
        send_text(chat_id, "ℹ️ এই কনটেন্টের সারাংশ OTT প্ল্যাটফর্ম দেয়নি, তাই দেখানো গেল না।", CLOSE_MARKUP)
        return
    send_syn_full(chat_id, info.get("show"), info.get("label"), info["syn"], info.get("scope") or "episode")


def send_synopsis_latest(chat_id, sid):
    v = latest_entry(sid) or {}
    if not v.get("synopsis"):
        send_text(chat_id, "ℹ️ এই এপিসোডের সারাংশ OTT প্ল্যাটফর্ম দেয়নি, তাই দেখানো গেল না।", CLOSE_MARKUP)
        return
    send_syn_full(chat_id, v.get("show"), v.get("label"), v["synopsis"], v.get("syn_scope") or "episode")


def make_key(sid, kind, eid):
    return hashlib.md5(f"{sid}|{kind}|{eid}".encode("utf-8")).hexdigest()[:10]


def store_img(info):
    """'Get Image' বাটনের জন্য ছবির লিংক/টাইটেল মনে রাখে (সর্বশেষ ৪০০টা)।"""
    with lock:
        imgs = state.setdefault("imgs", {})
        imgs.pop(info["key"], None)
        imgs[info["key"]] = {"images": info["images"], "cap": info["img_cap"],
                             "title": info["title"], "link": info["link"],
                             "syn": info.get("synopsis", ""), "scope": info.get("syn_scope", "episode"),
                             "show": info.get("show", ""),
                             "label": info["label"] if info.get("kind") == "episode" else ""}
        while len(imgs) > 1500:
            imgs.pop(next(iter(imgs)))
        if info.get("synopsis"):                                   # সারাংশ আলাদা স্টোরে — ১৫০০টা পর্যন্ত মনে থাকে
            sd = state.setdefault("syn", {})
            sd.pop(info["key"], None)
            sd[info["key"]] = {"show": info.get("show", ""), "scope": info.get("syn_scope", "episode"),
                               "label": info["label"] if info.get("kind") == "episode" else "",
                               "syn": info["synopsis"]}
            while len(sd) > 1500:
                sd.pop(next(iter(sd)))
    mark_dirty()


def set_img_fid(key, fid):
    """নোটিফিকেশনের ছবির Telegram file_id মনে রাখে — 'Get Image' চাপলে সাথে সাথে (আপলোড ছাড়াই) যায়।"""
    if not fid:
        return
    with lock:
        info = state.get("imgs", {}).get(key)
        if info is not None:
            info["fid"] = fid
    mark_dirty()


def notif_markup(i):
    link = i["link"]
    if 0 < len(link) <= 256:
        copy_btn = {"text": "📋 Copy", "copy_text": {"text": link}, "style": "primary"}      # ক্লিক করলেই লিংক কপি
    else:
        copy_btn = {"text": "📋 Copy", "callback_data": f"cp:{i['key']}", "style": "primary"}
    rows = [
        [{"text": "🖼 Get Image", "callback_data": f"gi:{i['key']}", "style": "danger"},
         copy_btn,
         {"text": "📤 Share", "style": "success",
          "url": f"https://t.me/share/url?url={quote(link)}"}],      # শুধু লিংক শেয়ার, শিরোনাম নয়
    ]
    if i.get("kind", "episode") in ("episode", "spoiler") + CATALOG_KINDS:
        rows.append([{"text": "📖 Synopsis", "callback_data": f"sy:{i['key']}", "style": "primary"}])      # সারাংশ থাকলেই বাটন
    return {"inline_keyboard": rows}


def send_photo_any(chat_id, images, caption, markup=None):
    """ছবির লিংক -> নিজে ডাউনলোড করে আপলোড -> শেষে শুধু টেক্সট।"""
    for url in images:
        j = tg("sendPhoto", chat_id=chat_id, photo=url, caption=caption,
               parse_mode="HTML", reply_markup=markup)
        if j.get("ok"):
            return j
    for url in images:
        data = download_image(url)
        if data:
            j = tg_upload_photo(chat_id, data, caption, markup)
            if j.get("ok"):
                return j
    return send_text(chat_id, caption, markup)


def _img_ext(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "jpg"


def send_image_file(chat_id, key):
    """'Get Image' চাপলে: ছবি ডাউনলোড করে HD ফাইল হিসেবে বটে পাঠায়, নিচে নোটিফিকেশনের টাইটেল।"""
    info = state.get("imgs", {}).get(key)
    if not info or not info.get("images"):
        send_text(chat_id, "⚠️ এই নোটিফিকেশনের ছবি পাওয়া যায়নি (খুব পুরনো হলে মুছে যায়)।")
        return
    if info.get("fid"):                                                   # ⚡ সবচেয়ে ফাস্ট: আগের আপলোড করা ছবি
        j = tg("sendPhoto", chat_id=chat_id, photo=info["fid"], caption=info.get("cap", ""), parse_mode="HTML")
        if j.get("ok"):
            return
    for url in info["images"]:
        j = tg("sendPhoto", chat_id=chat_id, photo=url, caption=info.get("cap", ""), parse_mode="HTML")
        if j.get("ok"):                                                   # লিংক থেকে সরাসরি (ডাউনলোড ছাড়া)
            set_img_fid(key, photo_file_id(j))
            return
        data = download_image(url)
        if not data:
            continue
        fname = f"{(slugify(info.get('title') or '') or 'image')[:60]}.{_img_ext(data)}"
        j = tg_upload_photo(chat_id, data, info.get("cap", ""), None)      # বড় ছবি হিসেবে (নোটিফিকেশনের মতো)
        if j.get("ok"):
            set_img_fid(key, photo_file_id(j))
            return
        try:                                                              # ছবি না গেলে ফাইল হিসেবে (HD)
            r = tg_http.post(f"{BASE}/sendDocument",
                             data={"chat_id": chat_id, "caption": info.get("cap", ""), "parse_mode": "HTML"},
                             files={"document": (fname, data)}, timeout=60)
            if r.json().get("ok"):
                return
        except Exception as e:
            print("[ইমেজ ফাইল ত্রুটি]", e)
    send_text(chat_id, "⚠️ ছবি ডাউনলোড করা যায়নি, একটু পরে আবার চেষ্টা করুন।")


# ---------------------------------------------------------------- সেটিংস (প্রোমো / স্পয়লার আলাদা)
def _onoff(v):
    return "চালু ✅" if v else "বন্ধ ❌"


def toggle_setting(chat_id, which):
    s = ensure_sub(chat_id)
    with lock:
        s[which] = not s.get(which, True)
    mark_dirty()
    return s[which]



# ---------------------------------------------------------------- অ্যাডমিন সেটিংস প্যানেল
def cfg_get(key, default=None):
    with lock:
        v = (state.get("cfg") or {}).get(key)
    return default if v is None else v


def cfg_set(key, value):
    with lock:
        state.setdefault("cfg", {})[key] = value
    mark_dirty()


def cfg_toggle_in(key, item):
    """তালিকায় item থাকলে সরায়, না থাকলে যোগ করে। রিটার্ন: এখন তালিকায় আছে কিনা।"""
    with lock:
        lst = list(state.setdefault("cfg", {}).get(key) or [])
        if item in lst:
            lst.remove(item)
            now = False
        else:
            lst.append(item)
            now = True
        state["cfg"][key] = lst
    mark_dirty()
    return now


def ott_disabled(p):
    return p in cfg_get("ott_off", [])


def show_disabled(sid):
    return sid in cfg_get("show_off", [])


def zee_on_air():
    v = cfg_get("zee_on_air")
    return ZEE5_ON_AIR if v is None else bool(v)


def _unblock(p, b):
    """ব্লক কেটে গেলে অ্যাডমিনকে জানায় (আগে ব্লকের মেসেজ গিয়ে থাকলে)।"""
    if b["alerted"]:
        send_text(OWNER_ID, f"✅ {PNAME[p]} আবার চালু হয়েছে।")
    b["wait"], b["alerted"] = 20, False


def _release_ts(ep):
    """রিলিজের তারিখে সময় ও টাইমজোন থাকলেই টাইমস্ট্যাম্প দেয়; নইলে None।"""
    r = release_date(ep)
    if len(r) <= 10:
        return None
    try:
        d = datetime.fromisoformat(r.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.timestamp() if d.tzinfo else None


def log_detection(sid, eps):
    """নতুন এপিসোড ধরা পড়ার সময় জমা রাখে (শেষ ১০টা)।"""
    now = time.time()
    rows = []
    for e in eps:
        rel = _release_ts(e)
        rows.append({"n": state["names"].get(sid) or sid, "t": now,
                     "e": to_int(e.get("episode_number") or e.get("orderid")),
                     "d": (now - rel) if rel else None})
    with lock:
        cur = list(state.setdefault("cfg", {}).get("detect") or [])
        state["cfg"]["detect"] = (rows + cur)[:10]
    mark_dirty()


def _fmt_delay(d):
    if d < 0:
        return "০s"
    if d < 120:
        return f"{int(d)}s"
    if d < 7200:
        return f"{int(d // 60)} মিনিট"
    return f"{d / 3600:.1f} ঘণ্টা"


def ott_state_line(p):
    b, now = blocks[p], time.time()
    if ott_disabled(p):
        st = "⏸ বন্ধ"
    elif b["until"] > now:
        st = f"🟠 ব্লক ({int(b['until'] - now)}s)"
    else:
        st = "🟢 চালু"
    n = sum(1 for x in SHOW_SLUGS if provider(x) == p)
    return f"{OTT_ICON[p]} {PNAME[p]} ({n}টি): {st} • প্রতি {FAST_IV.get(p, CHECK_INTERVAL):g}s"


# ---------------------------------------------------------------- ⚙️ সেটিংস (বিভাগ অনুযায়ী আলাদা পেজ)
# মূল সেটিংস = শুধু বিভাগের তালিকা। প্রতিটা বিভাগে ঢুকলে সেই কাজের অপশনগুলোই আলাদা করে দেখায়।
SET_KINDS = [                       # (কোড, সাবস্ক্রিপশন কী, আইকন, নাম)
    ("ep", "on", "🔔", "নতুন এপিসোড"),
    ("promo", "promo", "🎬", "প্রোমো"),
    ("spoiler", "spoiler", "👀", "এপিসোড স্পয়লার"),
    ("movie", "movie", "🎥", "নতুন মুভি"),
    ("webseries", "webseries", "🕸", "নতুন ওয়েব সিরিজ"),
    ("cartoon", "cartoon", "🧸", "নতুন কার্টুন"),
    ("trailer", "trailer", "🎞", "ট্রেলার / টিজার"),
]
ADMIN_PAGES = ("ott", "cat", "lang", "sys", "det")


def _pbtn(text, cb, style=None):
    b = {"text": text, "callback_data": cb}
    if style:
        b["style"] = style
    return b


def settings_page(chat_id, page="hub"):
    """রিটার্ন: (টেক্সট, মার্কআপ)। অ্যাডমিন-পেজ সাধারণ ইউজারকে দেখায় না।"""
    admin = is_admin(chat_id)
    if page in ADMIN_PAGES and not admin:
        page = "hub"
    s = ensure_sub(chat_id)
    nav = [_pbtn("⬅️ সেটিংস", "sp:hub"), _pbtn("🏠 মূল মেনু", "home")]

    if page == "k":
        txt = ("🔔 <b>নোটিফিকেশনের ধরন</b>\n" + LINE + "\n"
               "কোন কোন ধরনের নোটিফিকেশন পেতে চান — প্রতিটা আলাদা করে চালু/বন্ধ করা যায়।\n\n"
               + "\n".join(f"{ic} {nm}: <b>{_onoff(s.get(key, True))}</b>" for _c, key, ic, nm in SET_KINDS)
               + "\n\n<i>👇 বাটনে ট্যাপ করলেই বদলে যাবে</i>")
        rows = [[_pbtn(f"{ic} {nm}: {_onoff(s.get(key, True))}", f"st:{code}:k")] for code, key, ic, nm in SET_KINDS]
        return txt, {"inline_keyboard": rows + [nav]}

    if page == "ott":
        lc = runtime["last_check"]
        txt = ("📡 <b>OTT চালু/বন্ধ ও এখনই চেক</b>\n" + LINE + "\n"
               + "\n".join(ott_state_line(p) for p in OTT_ORDER)
               + f"\n\n🕒 শেষ চেক: {fmt_dt(lc) if lc else 'এখনো হয়নি'}\n"
               "<i>⏸ করলে ওই OTT-র কোনো চেক বা নোটিফিকেশন হবে না।</i>")
        rows = [[_pbtn("🔄 এখনই চেক (সব OTT)", "ad:now:a")],
                [_pbtn(f"{OTT_ICON[p]} চেক", f"ad:now:{OTT_CODE[p]}") for p in OTT_ORDER]]
        for i in range(0, len(OTT_ORDER), 2):
            rows.append([_pbtn(f"{OTT_ICON[p]} {PNAME[p]}: {'⏸ বন্ধ' if ott_disabled(p) else '✅ চালু'}", f"ad:ott:{p}")
                         for p in OTT_ORDER[i:i + 2]])
        rows.append([_pbtn("📋 সিরিয়াল সুইচ (একটা একটা করে)", "ad:sh:0")])
        return txt, {"inline_keyboard": rows + [nav]}

    if page == "cat":
        off = cfg_get("cat_off", [])
        txt = ("🆕 <b>নতুন মুভি / ওয়েব সিরিজ / কার্টুন ওয়াচার</b>\n" + LINE + "\n"
               f"প্রতি ~{CATALOG_INTERVAL:g} সেকেন্ডে ZEE5, SonyLIV ও SunNXT-এর নতুন তালিকা দেখে; ট্রেলার/প্রোমোও ধরে।\n\n"
               + "\n".join(f"{OTT_ICON[p]} {PNAME[p]}: <b>{'⏸ বন্ধ' if p in off else '✅ চালু'}</b>" for p in ("zee5", "sony", "sunnxt"))
               + "\n\n🌐 ভাষা: " + ", ".join(l for n, l, _a, _b in CAT_LANG_OPTIONS if n in cat_langs())
               + ("" if CATALOG_ON else "\n\n🔴 ENV-এ CATALOG_ON=false আছে — ওয়াচার বন্ধ।"))
        rows = [[_pbtn(f"{OTT_ICON[p]} {PNAME[p]}: {'⏸ বন্ধ' if p in off else '✅ চালু'}", f"ad:ct:{p}") for p in ("zee5", "sony", "sunnxt")],
                [_pbtn("🧾 কাজ করছে কিনা (রিপোর্ট)", "ad:cr"), _pbtn("🔄 এখনই চেক", "ad:cn")],
                [_pbtn("🌐 ভাষা ফিল্টার", "sp:lang")]]
        return txt, {"inline_keyboard": rows + [nav]}

    if page == "lang":
        on = set(cat_langs())
        txt = ("🌐 <b>ভাষা ফিল্টার</b>\n" + LINE + "\n"
               "নতুন মুভি / ওয়েব সিরিজ / কার্টুন / ট্রেলার শুধু এই ভাষাগুলোরই আসবে। চাইলে আরও ভাষা চালু করুন, বা যেটা লাগবে না বন্ধ করুন।\n\n"
               "✅ চালু   ⬜ বন্ধ\n<i>(ডিফল্ট: বাংলা, হিন্দি, ইংলিশ)</i>")
        rows, row = [], []
        for name, label, _a, _b in CAT_LANG_OPTIONS:
            row.append(_pbtn(f"{'✅' if name in on else '⬜'} {label}", f"ad:lg:{name}"))
            if len(row) == 2:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        rows.append([_pbtn("↩️ ডিফল্টে ফেরান", "ad:lg:_reset")])
        return txt, {"inline_keyboard": rows + [[_pbtn("⬅️ ওয়াচার", "sp:cat"), _pbtn("🏠 মূল মেনু", "home")]]}

    if page == "sys":
        txt = ("🛠 <b>সিস্টেম</b>\n" + LINE + "\n"
               f"🟣 ZEE5 on_air ফিল্টার: <b>{_onoff(zee_on_air())}</b>\n\n"
               "স্ট্যাটাস দেখা, রিস্টার্ট ও ব্যাকআপ এখানে।")
        rows = [[_pbtn(f"🟣 ZEE5 on_air: {_onoff(zee_on_air())}", "ad:onair")],
                [_pbtn("📊 স্ট্যাটাস", "status"), _pbtn("💾 ব্যাকআপ", "bk")],
                [_pbtn("♻️ রিস্টার্ট", "rs")]]
        return txt, {"inline_keyboard": rows + [nav]}

    if page == "det":
        det = cfg_get("detect", [])[:8]
        txt = "📈 <b>সর্বশেষ ধরা এপিসোড</b>\n" + LINE + "\n"
        if det:
            for r in det:
                ep = f" E{r['e']}" if r.get("e") else ""
                dl = f" • রিলিজের {_fmt_delay(r['d'])} পরে" if r.get("d") is not None else ""
                txt += f"• {escape(str(r['n']))}{ep} — {fmt_dt(r['t'])}{dl}\n"
            txt += "<i>(রিলিজের সময় পাওয়া গেলেই দেরি দেখায়)</i>"
        else:
            txt += "এখনো কিছু ধরা পড়েনি।"
        return txt, {"inline_keyboard": [[_pbtn("🔃 রিফ্রেশ", "sp:det")], nav]}

    # --- মূল সেটিংস: বিভাগের তালিকা
    txt = ("⚙️ <b>সেটিংস</b>\n" + LINE + "\nযে বিষয়ে বদলাতে চান সেই বিভাগে ঢুকুন 👇\n\n"
           f"🔔 <b>নোটিফিকেশনের ধরন</b> — এপিসোড, প্রোমো, স্পয়লার, মুভি, ওয়েব সিরিজ, কার্টুন, ট্রেলার\n")
    rows = [[_pbtn("🔔 নোটিফিকেশনের ধরন", "sp:k")]]
    if admin:
        txt += ("📡 <b>OTT চালু/বন্ধ</b> — ZEE5/SonyLIV/… আলাদা করে, এখনই চেক, সিরিয়াল সুইচ\n"
                "🆕 <b>নতুন কনটেন্ট ওয়াচার</b> — মুভি/ওয়েব সিরিজ/কার্টুনের নজরদারি\n"
                "🌐 <b>ভাষা ফিল্টার</b> — কোন কোন ভাষার নতুন কনটেন্ট আসবে\n"
                "🛠 <b>সিস্টেম</b> — স্ট্যাটাস, রিস্টার্ট, ব্যাকআপ\n"
                "📈 <b>সর্বশেষ ধরা এপিসোড</b>\n")
        rows += [[_pbtn("📡 OTT চালু/বন্ধ", "sp:ott"), _pbtn("🆕 নতুন কনটেন্ট ওয়াচার", "sp:cat")],
                 [_pbtn("🌐 ভাষা ফিল্টার", "sp:lang"), _pbtn("🛠 সিস্টেম", "sp:sys")],
                 [_pbtn("📈 সর্বশেষ ধরা এপিসোড", "sp:det")]]
    rows.append([_pbtn("🏠 মূল মেনু", "home")])
    return txt, {"inline_keyboard": rows}


def admin_shows_view(page):
    ids = grouped_ids()
    pages = max(1, (len(ids) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = ids[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    off = cfg_get("show_off", [])
    rows = [[{"text": f"{'⏸' if sid in off else '✅'} {OTT_ICON[provider(sid)]} {show_name(sid)[:30]}",
              "callback_data": f"ad:ts:{sid}:{page}"}] for sid in chunk]
    nav = []
    if page > 0:
        nav.append({"text": "◀️", "callback_data": f"ad:sh:{page - 1}"})
    nav.append({"text": f"{page + 1}/{pages}", "callback_data": "noop"})
    if page < pages - 1:
        nav.append({"text": "▶️", "callback_data": f"ad:sh:{page + 1}"})
    rows.append(nav)
    rows.append([{"text": "⚙️ সেটিংস", "callback_data": "ad:home"}])
    txt = (f"📋 <b>সিরিয়াল সুইচ</b>\n{LINE}\n✅ চেক চলছে   ⏸ সাময়িক বন্ধ\n"
           f"<i>ট্যাপ করলে চালু/বন্ধ হবে — সিরিয়াল মুছে যাবে না।</i>")
    return txt, {"inline_keyboard": rows}


def admin_action(chat_id, msg_id, parts):
    """রিটার্ন: (টোস্ট লেখা, পরে চালানোর ফাংশন)"""
    sub = parts[1] if len(parts) > 1 else "home"

    def page(name):
        def f():
            t, m = settings_page(chat_id, name)
            edit_text(chat_id, msg_id, t, m)
        return f

    def shows(pg):
        def f():
            t, m = admin_shows_view(pg)
            edit_text(chat_id, msg_id, t, m)
        return f

    if sub == "ott" and len(parts) > 2 and parts[2] in OTT_ORDER:
        off = cfg_toggle_in("ott_off", parts[2])
        return (f"⏸ {PNAME[parts[2]]} বন্ধ" if off else f"✅ {PNAME[parts[2]]} চালু"), page("ott")
    if sub == "now":
        code = parts[2] if len(parts) > 2 else "a"
        prov = None if code == "a" else OTT_SHORT.get(code)
        ids = [x for x in grouped_ids() if (prov is None or provider(x) == prov)
               and not ott_disabled(provider(x)) and not show_disabled(x)]
        for sid in ids:
            check_pool.submit(check_show, sid)
        return f"🔄 {len(ids)}টি সিরিয়াল চেক হচ্ছে", page("ott")
    if sub == "onair":
        cfg_set("zee_on_air", not zee_on_air())
        return ("ZEE5 on_air: চালু" if zee_on_air() else "ZEE5 on_air: বন্ধ"), page("sys")
    if sub == "ct" and len(parts) > 2 and parts[2] in ("zee5", "sony", "sunnxt"):
        off = cfg_toggle_in("cat_off", parts[2])
        return (f"⏸ {PNAME[parts[2]]} ওয়াচার বন্ধ" if off else f"✅ {PNAME[parts[2]]} ওয়াচার চালু"), page("cat")
    if sub == "lg" and len(parts) > 2:
        if parts[2] == "_reset":
            cfg_set("cat_langs", list(CAT_LANG_DEFAULT))
            return "↩️ বাংলা, হিন্দি, ইংলিশ", page("lang")
        if parts[2] in [n for n, _l, _a, _b in CAT_LANG_OPTIONS]:
            cur = list(cat_langs())
            if parts[2] in cur and len(cur) == 1:
                return "⚠️ অন্তত একটা ভাষা চালু থাকতে হবে", page("lang")
            now = cfg_toggle_in("cat_langs", parts[2]) if cfg_get("cat_langs") is not None else None
            if now is None:                                    # প্রথমবার: ডিফল্ট তালিকা থেকে শুরু
                cur = list(CAT_LANG_DEFAULT)
                cur.remove(parts[2]) if parts[2] in cur else cur.append(parts[2])
                cfg_set("cat_langs", cur)
                now = parts[2] in cur
            return ("✅ চালু" if now else "⬜ বন্ধ"), page("lang")
    if sub == "cr":
        return "🧾", lambda: send_text(chat_id, catalog_report(), CLOSE_MARKUP)
    if sub == "cn":
        def run():
            catalog_cycle(force=True)
            page("cat")()
        return "🔄 ওয়াচার চেক হচ্ছে", run
    if sub == "sh":
        return None, shows(to_int(parts[2]) if len(parts) > 2 else 0)
    if sub == "ts" and len(parts) > 2 and parts[2] in SHOW_SLUGS:
        off = cfg_toggle_in("show_off", parts[2])
        return ("⏸ বন্ধ" if off else "✅ চালু"), shows(to_int(parts[3]) if len(parts) > 3 else 0)
    return None, page("hub")


def settings_text(chat_id):
    return settings_page(chat_id, "hub")[0]


def settings_markup(chat_id):
    return settings_page(chat_id, "hub")[1]


# ---------------------------------------------------------------- সর্বশেষ এপিসোড (OTT ধরে + থাম্বনেইল)
# ---------------------------------------------------------------- সর্বশেষ (OTT ধরে + ধরন ধরে) — ট্যাপ করলে নোটিফিকেশনের একই ডিজাইন
LATEST_KINDS = [("promo", "🎬", "প্রোমো"), ("spoiler", "👀", "এপিসোড স্পয়লার"), ("movie", "🎥", "নতুন মুভি"),
                ("webseries", "🕸", "নতুন ওয়েব সিরিজ"), ("cartoon", "🧸", "নতুন কার্টুন"), ("trailer", "🎞", "ট্রেলার / টিজার")]


def _entry_from_info(info):
    return {"show": info.get("show") or info.get("title") or "", "label": info.get("label", ""), "link": info.get("link", ""),
            "date": info.get("date_raw", ""), "date_s": info.get("short_date", ""), "platform": info.get("platform", ""),
            "images": info.get("images") or [], "ep_title": info.get("title", ""), "synopsis": info.get("synopsis", ""),
            "syn_scope": info.get("syn_scope", "episode"), "info": info, "kind": info.get("kind", "episode")}


def latest_entry(sid):
    """সিরিয়ালের সর্বশেষ এপিসোড; এপিসোড না থাকলে যা-ই এসেছে (প্রোমো/স্পয়লার/ট্রেলার...) সেটা।"""
    v = state["latest"].get(sid)
    if v and v.get("link"):
        return v
    with lock:
        recs = [r for r in (state.get("recent") or {}).values() if r.get("sid") == sid]
    if recs:
        return _entry_from_info(max(recs, key=lambda r: r.get("ts", 0))["info"])
    return v


def latest_items(prov):
    with lock:
        sids = [k for k in SHOW_SLUGS if provider(k) == prov]
    items = []
    for k in sids:
        e = latest_entry(k)
        if e and e.get("link"):
            items.append((k, e))
    return sorted(items, key=lambda kv: kv[1].get("date", ""), reverse=True)


def recent_by_kind(kind, n=15):
    with lock:
        recs = [r for r in (state.get("recent") or {}).values() if (r.get("info") or {}).get("kind") == kind]
    return sorted(recs, key=lambda r: r.get("ts", 0), reverse=True)[:n]


def latest_menu_text():
    return (f"📺 <b>সর্বশেষ</b>\n{LINE}\n\n"
            "OTT বেছে নিন — সিরিয়ালের সর্বশেষ এপিসোড (এপিসোড না থাকলে প্রোমো/স্পয়লার যা এসেছে)।\n"
            "নিচে প্রোমো, স্পয়লার, মুভি, ওয়েব সিরিজ, কার্টুন ও ট্রেলারের আলাদা তালিকাও আছে।\n"
            "<i>নামের বাটনে ট্যাপ করলে নতুন নোটিফিকেশনের মতোই ছবিসহ আসবে।</i>")


def latest_menu_markup():
    rows = []
    for p, n in count_by_ott().items():
        if n:
            rows.append([{"text": f"{OTT_ICON[p]} {PNAME[p]} ({n})", "callback_data": f"lt:{OTT_CODE[p]}"}])
    rows.append([{"text": "📚 সব OTT একসাথে", "callback_data": "lt:a"}])
    kr = []
    for kind, ic, nm in LATEST_KINDS:
        kr.append({"text": f"{ic} {nm} ({len(recent_by_kind(kind, 99))})", "callback_data": f"lk:{kind}"})
        if len(kr) == 2:
            rows.append(kr)
            kr = []
    if kr:
        rows.append(kr)
    rows.append([{"text": "🏠 মূল মেনু", "callback_data": "home"}])
    return {"inline_keyboard": rows}


def latest_kind_text(kind):
    ic, nm = next((i, n) for k, i, n in LATEST_KINDS if k == kind)
    recs = recent_by_kind(kind)
    head = f"{ic} <b>{nm}</b> — এ পর্যন্ত যা এসেছে\n{LINE}"
    if not recs:
        return head + "\n\n⏳ এখনো কিছু আসেনি। নতুন কিছু এলেই এখানে জমা হবে।"
    out, size = [head], len(head)
    for i, r in enumerate(recs, 1):
        inf = r["info"]
        blk = (f"\n\n<b>{i}. {escape(inf.get('show') or inf.get('title') or '')}</b>"
               + (f"\n    📝 {escape(inf['title'])}" if inf.get("show") and inf.get("title") and inf["title"] != inf["show"] else "")
               + f"\n    📡 {escape(inf.get('platform', ''))}   📅 {escape(inf.get('short_date', ''))}"
               + (f"\n    ▶️ <a href=\"{escape(inf['link'], quote=True)}\">এখনই দেখুন</a>" if inf.get("link") else ""))
        if size + len(blk) > 3800:
            break
        out.append(blk)
        size += len(blk)
    return "".join(out)


def latest_kind_markup(kind):
    rows = []
    for i, r in enumerate(recent_by_kind(kind), 1):
        inf = r["info"]
        key = inf["key"]
        row = [{"text": f"🖼 {i}. {inf.get('show') or inf.get('title') or ''} • {inf.get('short_date', '')}"[:48],
                "callback_data": f"lr:{key}"}]
        row.append({"text": "📖", "callback_data": f"sy:{key}"})
        rows.append(row)
    rows.append([{"text": "🔙 সর্বশেষ মেনু", "callback_data": "latest"}, {"text": "🏠 মূল মেনু", "callback_data": "home"}])
    return {"inline_keyboard": rows}


def send_info_card(chat_id, info):
    """নতুন নোটিফিকেশনের হুবহু একই ডিজাইনে (ছবি + ক্যাপশন + বাটন) পাঠায়।"""
    store_img(info)
    cap, markup = build_caption(info)
    fid = (state.get("imgs", {}).get(info["key"]) or {}).get("fid")
    if fid:
        j = tg("sendPhoto", chat_id=chat_id, photo=fid, caption=cap, parse_mode="HTML", reply_markup=markup)
        if j.get("ok"):
            return
    j = send_photo_any(chat_id, info.get("images") or [], cap, markup)
    if isinstance(j, dict) and j.get("ok"):
        set_img_fid(info["key"], photo_file_id(j))


def send_recent_one(chat_id, key):
    rec = (state.get("recent") or {}).get(key)
    if not rec:
        send_text(chat_id, "⚠️ এটা আর মনে নেই (খুব পুরনো হলে মুছে যায়)।")
        return
    send_info_card(chat_id, rec["info"])


def latest_shown(prov=None, page=1):
    """তালিকায় যেগুলো দেখানো হবে (টেক্সট ও বাটন দুটোই একই ক্রমে)।"""
    out = []
    for p in ([prov] if prov else list(OTT_ORDER)):
        out += latest_items(p)[(page - 1) * 15:page * 15] if prov else latest_items(p)[:6]
    return out


def latest_back_markup(prov=None, page=1):
    rows = []
    for i, (sid, it) in enumerate(latest_shown(prov, page), (page - 1) * 15 + 1):
        row = [{"text": f"🖼 {i}. {it['show']} • {it['date_s']}"[:48], "callback_data": f"li:{sid}"},
               {"text": "📖", "callback_data": f"ls:{sid}"}]
        rows.append(row)
    if prov:
        short = next(k for k, v in OTT_SHORT.items() if v == prov)
        nav = []
        if page > 1:
            nav.append({"text": "⬅️ আগের পাতা", "callback_data": f"lt:{short}:{page - 1}"})
        if page * 15 < len(latest_items(prov)):
            nav.append({"text": "পরের পাতা ➡️", "callback_data": f"lt:{short}:{page + 1}"})
        if nav:
            rows.append(nav)
    rows.append([{"text": "🔙 OTT বাছাই", "callback_data": "latest"},
                 {"text": "🏠 মূল মেনু", "callback_data": "home"}])
    return {"inline_keyboard": rows}


def latest_text(prov=None, page=1):
    provs = [prov] if prov else list(OTT_ORDER)
    head = f"📺 <b>সর্বশেষ এপিসোড</b>{(' — ' + PNAME[prov]) if prov else ''}\n{LINE}"
    out, size, found = [head], len(head), False
    for p in provs:
        items = latest_items(p)[(page - 1) * 15:page * 15] if prov else latest_items(p)[:6]
        if not items:
            continue
        found = True
        sec = f"\n\n{OTT_ICON[p]} <b>{PNAME[p]}</b>"
        if size + len(sec) > 3800:
            break
        out.append(sec)
        size += len(sec)
        for i, (_, it) in enumerate(items, (page - 1) * 15 + 1):
            blk = (
                f"\n<b>{i}. {escape(it['show'])}</b>\n"
                f"    🎞 <code>{escape(it['label'])}</code>   📅 {escape(it['date_s'])}\n"
                f"    ▶️ <a href=\"{escape(it['link'], quote=True)}\">এখনই দেখুন</a>"
            )
            if size + len(blk) > 3800:
                break
            out.append(blk)
            size += len(blk)
    if not found:
        return head + "\n\n⏳ এখনো তথ্য আসেনি, একটু পরে আবার চেষ্টা করুন।"
    return "".join(out)


def send_latest_one(chat_id, sid):
    """/latest-এ সিরিয়ালের বাটনে ট্যাপ করলে: নতুন নোটিফিকেশনের মতোই একই ডিজাইনে (ছবি + বিবরণ + বাটন)।"""
    v = latest_entry(sid)
    if not v:
        send_text(chat_id, "⚠️ এই সিরিয়ালের তথ্য এখনো আসেনি, একটু পরে আবার চেষ্টা করুন।")
        return
    if v.get("info"):
        send_info_card(chat_id, v["info"])
        return
    cap = (f"📺 <b>Serial Name:</b> {escape(v['show'])}\n"          # পুরনো সেভ করা ডেটা (info নেই) — সরল কার্ড
           f"📡 <b>Platform:</b> {escape(v['platform'])}\n"
           f"🎞 <b>Season • Episode:</b> <code>{escape(v['label'])}</code>\n"
           f"📝 <b>Episode Name:</b> {escape(v.get('ep_title') or '')}\n"
           f"📅 <b>Release Date:</b> {escape(v['date_s'])}\n\n"
           f"<b>Thanks For Using AS Notifier Bot 💜</b>")
    link = v["link"]
    row = [{"text": "▶️ এখনই দেখুন", "url": link}]
    if 0 < len(link) <= 256:
        row.append({"text": "📋 Copy", "copy_text": {"text": link}})
    send_photo_any(chat_id, v.get("images") or [], cap, {"inline_keyboard": [row]})


def send_latest_albums(chat_id, prov=None):
    """প্রতিটা OTT-র সর্বশেষ এপিসোডের থাম্বনেইল (অ্যালবাম) — প্রতিটার ক্যাপশনে লিংক থাকে।"""
    for p in ([prov] if prov else list(OTT_ORDER)):
        entries = []
        for _, v in latest_items(p)[:10]:
            imgs = v.get("images") or []
            if not imgs:
                continue
            cap = (f"<b>{escape(v['show'])}</b> <i>[{escape(v['platform'])}]</i>\n"
                   f"🎞 <code>{escape(v['label'])}</code>   📅 {escape(v['date_s'])}\n"
                   f"▶️ <a href=\"{escape(v['link'], quote=True)}\">এখনই দেখুন</a>")
            entries.append((imgs, cap))
        if not entries:
            continue
        if len(entries) == 1:
            send_photo_any(chat_id, *entries[0])
            continue
        media = [{"type": "photo", "media": imgs[0], "caption": cap, "parse_mode": "HTML"}
                 for imgs, cap in entries]
        j = tg("sendMediaGroup", _t=60, chat_id=chat_id, media=media)
        if not j.get("ok"):                              # অ্যালবাম না গেলে একটা একটা করে
            for imgs, cap in entries:
                send_photo_any(chat_id, imgs, cap)


# ---------------------------------------------------------------- বট স্ট্যাটাস • রিস্টার্ট (শুধু অ্যাডমিন)
def status_markup(chat_id):
    rows = [[{"text": "🔄 রিফ্রেশ", "callback_data": "status"},
             {"text": "🏠 মূল মেনু", "callback_data": "home"}]]
    if is_admin(chat_id):
        rows.insert(0, [{"text": "♻️ বট রিস্টার্ট", "callback_data": "rs"}])
    return {"inline_keyboard": rows}


def restart_confirm_markup():
    return {"inline_keyboard": [[
        {"text": "✅ হ্যাঁ, রিস্টার্ট করুন", "callback_data": "rsy"},
        {"text": "↩️ না", "callback_data": "status"},
    ]]}


def do_restart(chat_id, msg_id):
    with lock:
        state["restart_notice"] = {"chat_id": chat_id, "msg_id": msg_id, "t": time.time()}
    try:
        save_state()
    except Exception as e:
        print("[রিস্টার্ট-সেভ ত্রুটি]", e)
    if poll_state["offset"] is not None:           # এই বাটনের আপডেটটা কনফার্ম করি, নইলে নতুন প্রসেসে আবার আসত
        tg("getUpdates", _t=10, offset=poll_state["offset"], timeout=0, limit=1)
    print("♻️ বট রিস্টার্ট হচ্ছে...")
    try:
        os.execv(sys.executable, [sys.executable] + sys.argv)
    except Exception as e:
        print("[রিস্টার্ট ব্যর্থ]", e)
        send_text(chat_id, f"❌ রিস্টার্ট করা যায়নি: <code>{escape(str(e)[:80])}</code>")


# ---------------------------------------------------------------- মেনু ডিজাইন
def main_menu(chat_id):
    on = is_on(chat_id)
    rows = [
        [{"text": "📺 সর্বশেষ এপিসোড", "callback_data": "latest"},
         {"text": "🎯 সিরিয়াল বাছাই", "callback_data": "shows"}],
        [{"text": "🔔 নোটিফিকেশন: চালু ✅" if on else "🔕 নোটিফিকেশন: বন্ধ ❌",
          "callback_data": "toggle"}],
        [{"text": "⚙️ সেটিংস", "callback_data": "settings"}],
        [{"text": "📊 বট স্ট্যাটাস", "callback_data": "status"},
         {"text": "ℹ️ সাহায্য", "callback_data": "help"}],
    ]
    if is_admin(chat_id):
        rows.append([{"text": "➕ সিরিয়াল যোগ", "callback_data": "add_help"},
                     {"text": "🗑 সিরিয়াল সরান", "callback_data": "rm_menu"}])
        rows.append([{"text": "💾 ব্যাকআপ প্যানেল", "callback_data": "bk"}])
    return {"inline_keyboard": rows}


def back_menu(refresh=None):
    row = []
    if refresh:
        row.append({"text": "🔄 রিফ্রেশ", "callback_data": refresh})
    row.append({"text": "🏠 মূল মেনু", "callback_data": "home"})
    return {"inline_keyboard": [row]}


def welcome_text(name, chat_id):
    total = len(SHOW_SLUGS)
    return (
        f"🎬 <b>AS Notifier Bot</b>\n"
        f"{LINE}\n\n"
        f"👋 স্বাগতম, <b>{escape(name)}</b>!\n\n"
        f"ZEE5, SonyLIV ও SunNXT-এর <b>নতুন এপিসোড</b>, <b>প্রোমো</b> আর "
        f"<b>এপিসোড স্পয়লার</b> আসার সাথে সাথেই পেয়ে যান — "
        f"HD ছবি, তারিখ ও ওয়াচ লিংকসহ।\n\n"
        f"<blockquote>⚡ প্রতি {CHECK_INTERVAL} সেকেন্ডে অটো চেক\n"
        f"🎯 পছন্দের সিরিয়াল বেছে নেওয়া যায়\n"
        f"🎬 প্রোমো ও 👀 স্পয়লার আলাদাভাবে চালু/বন্ধ\n"
        f"🔔 যখন খুশি নোটিফিকেশন চালু/বন্ধ</blockquote>\n\n"
        f"📡 ট্র্যাক হচ্ছে: <b>{total}</b>টি সিরিয়াল  •  "
        f"🔔 আপনার: <b>{selected_count(chat_id)}</b>টি\n"
        f"{LINE}\n"
        f"<i>Powered by {escape(BRAND)}</i>"
    )


def help_text(is_owner=False):
    t = (
        "ℹ️ <b>সাহায্য</b>\n" + LINE + "\n"
        "/start — 🏠 মূল মেনু\n"
        "/latest — 📺 সর্বশেষ এপিসোড (OTT ধরে)\n"
        "/shows — 🎯 সিরিয়াল বেছে নিন\n"
        "/settings — ⚙️ সেটিংস (বিভাগ অনুযায়ী)\n"
        "/notify — 🔔 সব নোটিফিকেশন চালু/বন্ধ\n"
        "/status — 📊 বটের অবস্থা\n"
        "/help — ℹ️ এই সাহায্য"
    )
    if is_owner:
        t += (
            "\n\n👑 <b>অ্যাডমিনের কমান্ড</b>\n"
            "/add <code>লিংক</code> — সিরিয়াল যোগ (একসাথে অনেক লিংকও চলবে)\n"
            "/remove — সিরিয়াল সরান\n"
            "/test — নমুনা নোটিফিকেশন (<code>/test promo</code>, <code>spoiler</code>, <code>movie</code>, <code>webseries</code>, <code>cartoon</code>ও চলবে)\n"
            "/extras — প্রোমো/স্পয়লার চেকের রিপোর্ট\n"
            "/autoserial on|off — 📺 নতুন সিরিয়াল নিজে খুঁজে যোগ\n"
            "/catalog — 🆕 নতুন মুভি/ওয়েব সিরিজ/কার্টুন ওয়াচারের রিপোর্ট (<code>/catalog now</code> = এখনই চেক)\n"
            "/restart — ♻️ বট রিস্টার্ট\n"
            "/backupmenu — 💾 ব্যাকআপ প্যানেল (এডিট/রিস্টোর)\n"
            "/backup — 💾 এখনই ব্যাকআপ (ফাইল বটেই আসবে)\n"
            "/restore — ♻️ ব্যাকআপ থেকে রিস্টোর\n"
            "💡 শুধু ZEE5/SonyLIV/SunNXT লিংক পাঠালেই সিরিয়াল যোগ হয়ে যাবে।"
        )
    return t


def add_help_text():
    return (
        "➕ <b>নতুন সিরিয়াল যোগ</b>\n" + LINE + "\n"
        "ZEE5, SonyLIV বা SunNXT সিরিয়ালের লিংক এখানে পাঠান — একসাথে অনেকগুলো পাঠালেও হবে।\n\n"
        "<blockquote>উদাহরণ:\n"
        "https://www.zee5.com/tv-shows/details/kamala-nibas/0-6-4z5906917\n"
        "https://www.sonyliv.com/shows/kailasher-mahagatha-1790007852\n"
        ""
        "https://www.sunnxt.com/suntv-bengali-serial-chhanagiri-episodeno94-Nov10-2026/detail/269634/282860</blockquote>\n\n"
        "যোগ হলে বট পুরনো এপিসোড, প্রোমো ও স্পয়লার চুপচাপ রেকর্ড করে রাখবে, "
        "শুধু <b>নতুন</b>গুলোতেই নোটিফিকেশন যাবে।"
    )


def shows_text(chat_id, page=0):
    total = len(SHOW_SLUGS)
    pages = max(1, -(-total // PAGE_SIZE))
    return (
        f"🎯 <b>সিরিয়াল বাছাই</b>  <i>(পেজ {min(page, pages - 1) + 1}/{pages})</i>\n{LINE}\n"
        f"🔔 = নোটিফিকেশন আসবে\n🔕 = আসবে না\n\n"
        f"👇 নামে ট্যাপ করে চালু/বন্ধ করুন (OTT ধরে সাজানো)\n"
        f"✅ নির্বাচিত: <b>{selected_count(chat_id)}/{total}</b>"
    )


def shows_markup(chat_id, page=0):
    muted = set(ensure_sub(chat_id)["muted"])
    ids = grouped_ids()
    cnt = count_by_ott()
    pages = max(1, -(-len(ids) // PAGE_SIZE))
    page = max(0, min(page, pages - 1))
    rows, last = [], None
    for sid in ids[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]:
        p = provider(sid)
        if p != last:
            rows.append(ott_header_row(p, cnt[p]))
            last = p
        icon = "🔕" if sid in muted else "🔔"
        rows.append([{"text": f"{icon} {show_name(sid)}"[:60], "callback_data": f"t:{sid}:{page}"}])
    if pages > 1:
        rows.append([
            {"text": "◀️", "callback_data": f"p:{(page - 1) % pages}"},
            {"text": f"{page + 1}/{pages}", "callback_data": "noop"},
            {"text": "▶️", "callback_data": f"p:{(page + 1) % pages}"},
        ])
    rows.append([{"text": "✅ সব চালু", "callback_data": f"all_on:{page}"},
                 {"text": "🚫 সব বন্ধ", "callback_data": f"all_off:{page}"}])
    rows.append([{"text": "🏠 মূল মেনু", "callback_data": "home"}])
    return {"inline_keyboard": rows}


def remove_markup():
    cnt = count_by_ott()
    rows, last = [], None
    for sid in grouped_ids():
        p = provider(sid)
        if p != last:
            rows.append(ott_header_row(p, cnt[p]))
            last = p
        rows.append([{"text": f"🗑 {show_name(sid)}"[:60], "callback_data": f"rm:{sid}"}])
    rows.append([{"text": "🏠 মূল মেনু", "callback_data": "home"}])
    return {"inline_keyboard": rows}


def status_text(chat_id):
    lc = runtime["last_check"]
    now = time.time()
    paused = [PNAME[p] for p, b in blocks.items() if b["until"] > now]
    state_line = ("🟠 ব্লক — বিরতিতে: " + ", ".join(paused)) if paused else "🟢 চালু আছে"
    cnt = count_by_ott()
    s = ensure_sub(chat_id)
    txt = (
        "📊 <b>বট স্ট্যাটাস</b>\n" + LINE + "\n"
        f"{state_line}\n"
        f"⏳ আপটাইম: {fmt_uptime(time.time() - runtime['started'])}\n"
        f"🎬 ট্র্যাক: <b>{len(SHOW_SLUGS)}</b>টি সিরিয়াল\n"
        f"    " + "  •  ".join(f"{OTT_ICON[p]} {PNAME[p]} {cnt[p]}" for p in OTT_ORDER) + "\n"
        f"⏱ চেক: প্রতি {CHECK_INTERVAL} সেকেন্ডে (একটা রাউন্ড ~{runtime['cycle']:.1f}s)\n"
        f"🕒 শেষ চেক: {fmt_dt(lc) if lc else 'এখনো হয়নি'}\n"
        f"🔔 আপনার নোটিফিকেশন: {'চালু ✅' if is_on(chat_id) else 'বন্ধ ❌'}\n"
        f"🎬 প্রোমো: {_onoff(s.get('promo', True))}   👀 স্পয়লার: {_onoff(s.get('spoiler', True))}"
    )
    if is_admin(chat_id):
        subs = sum(1 for x in state["subs"].values() if x.get("on"))
        txt += f"\n👥 সাবস্ক্রাইবার: {subs}\n📨 পাঠানো নোটিফিকেশন: {runtime['sent']}"
    return txt


# ---------------------------------------------------------------- সিরিয়াল যোগ/সরানো
def register_link(link):
    sid = show_id_from(link)
    if sid and sid not in SHOW_SLUGS:
        SHOW_SLUGS[sid] = slug_from(link)
    return sid


def add_shows(text):
    """মেসেজ থেকে ZEE5 লিংক বের করে সিরিয়াল যোগ করে। রিটার্ন: উত্তরের লাইনগুলো।"""
    links = list(dict.fromkeys(l.rstrip(".,)") for l in ANY_LINK_RE.findall(text)))
    if not links:
        return ["❌ কোনো ZEE5/SonyLIV/SunNXT সিরিয়ালের লিংক পাওয়া যায়নি।"]
    out, added = [], []
    for link in links:
        sid = show_id_from(link)
        if not sid:
            out.append(f"❌ আইডি পাওয়া যায়নি:\n<code>{escape(link)}</code>")
            continue
        if sid in SHOW_SLUGS:
            out.append(f"ℹ️ আগে থেকেই আছে: <b>{escape(show_name(sid))}</b>")
            continue
        try:
            show = fetch_show(sid)
        except AccessDenied:
            out.append("⚠️ ওই প্ল্যাটফর্ম এখন অ্যাক্সেস ব্লক করেছে (SonyLIV হলে ইন্ডিয়ান প্রক্সি লাগবে), একটু পরে আবার চেষ্টা করুন।")
            continue
        except Exception as e:
            out.append(f"⚠️ যাচাই করা যায়নি ({escape(str(e)[:60])})")
            continue
        if not show:
            out.append(f"❌ লিংকটা ঠিক মনে হচ্ছে না:\n<code>{escape(link)}</code>")
            continue
        title = show.get("title") or show.get("original_title") or sid
        with lock:
            SHOW_SLUGS[sid] = slug_from(link)
            state["names"][sid] = title
            if link not in state["links"]:
                state["links"].append(link)
            if sid in state["removed"]:
                state["removed"].remove(sid)
        added.append(sid)
        out.append(f"✅ যোগ হয়েছে: <b>{escape(title)}</b>")
    if added:
        mark_dirty()
        for sid in added:                       # সাথে সাথেই পুরনো এপিসোড রেকর্ড (নোটিফিকেশন ছাড়া)
            check_pool.submit(check_show, sid)
        out.append(f"\n📡 মোট ট্র্যাক হচ্ছে: <b>{len(SHOW_SLUGS)}</b>টি সিরিয়াল")
    return out


def remove_show(sid):
    with lock:
        if sid not in SHOW_SLUGS:
            return None
        name = show_name(sid)
        SHOW_SLUGS.pop(sid, None)
        state["links"] = [l for l in state["links"] if show_id_from(l) != sid]
        if sid not in state["removed"]:
            state["removed"].append(sid)
        state["seen"].pop(sid, None)
        state["seen_x"].pop(sid, None)
        state["latest"].pop(sid, None)
        season_cache.pop(sid, None)
    mark_dirty()
    return name


# ---------------------------------------------------------------- কমান্ড হ্যান্ডলার
def toggle(chat_id, name=""):
    s = ensure_sub(chat_id, name)
    with lock:
        s["on"] = not s.get("on", True)
    mark_dirty()
    return s["on"]


def toggle_show(chat_id, sid):
    s = ensure_sub(chat_id)
    with lock:
        m = set(s["muted"])
        m.symmetric_difference_update({sid})
        s["muted"] = sorted(m)
    mark_dirty()


def set_all(chat_id, on):
    s = ensure_sub(chat_id)
    with lock:
        s["muted"] = [] if on else list(SHOW_SLUGS)
    mark_dirty()


def handle_message(m):
    chat_id = m["chat"]["id"]
    uid = m.get("from", {}).get("id", chat_id)
    name = m.get("from", {}).get("first_name", "বন্ধু")
    text = (m.get("text") or "").strip()
    owner = is_admin(uid)

    if owner and m.get("document"):                    # ব্যাকআপ ফাইল পাঠালে রিস্টোরের অপশন
        bk_handle_document(chat_id, m["document"])
        return
    if text.startswith("/"):
        bk_wait.pop(chat_id, None)
    elif owner and chat_id in bk_wait and text:        # টাইটেল লেখার অপেক্ষায়
        bk_handle_input(chat_id, text)
        return

    if not text.startswith("/"):
        if owner and ANY_LINK_RE.search(text):          # অ্যাডমিন শুধু লিংক পাঠালেই যোগ হবে
            send_text(chat_id, "⏳ লিংক যাচাই করছি...")
            send_text(chat_id, "\n".join(add_shows(text)), main_menu(chat_id))
        return

    cmd = text.split()[0].lower().split("@")[0]
    if cmd in ("/start", "/star"):
        ensure_sub(chat_id, name)
        mark_dirty()
        send_text(chat_id, welcome_text(name, chat_id), main_menu(chat_id))
    elif cmd == "/latest":
        send_text(chat_id, latest_menu_text(), latest_menu_markup())
    elif cmd == "/shows":
        ensure_sub(chat_id, name)
        send_text(chat_id, shows_text(chat_id), shows_markup(chat_id))
    elif cmd == "/settings":
        ensure_sub(chat_id, name)
        send_text(chat_id, settings_text(chat_id), settings_markup(chat_id))
    elif cmd == "/notify":
        on = toggle(chat_id, name)
        send_text(chat_id, "🔔 নোটিফিকেশন <b>চালু</b> হয়েছে ✅" if on
                  else "🔕 নোটিফিকেশন <b>বন্ধ</b> হয়েছে ❌", main_menu(chat_id))
    elif cmd == "/status":
        send_text(chat_id, status_text(chat_id), status_markup(chat_id))
    elif cmd == "/help":
        send_text(chat_id, help_text(owner), back_menu())
    elif cmd == "/add" and owner:
        if ANY_LINK_RE.search(text):
            send_text(chat_id, "\n".join(add_shows(text)), main_menu(chat_id))
        else:
            send_text(chat_id, add_help_text(), back_menu())
    elif cmd == "/remove" and owner:
        send_text(chat_id, "🗑 <b>কোন সিরিয়াল সরাবেন?</b>\n" + LINE, remove_markup())
    elif cmd == "/restart":
        if owner:
            send_text(chat_id, "♻️ <b>বট রিস্টার্ট করবেন?</b>\n" + LINE + "\nপ্রসেস নতুন করে চালু হবে, তথ্য সেভ থাকবে।",
                      restart_confirm_markup())
        else:
            send_text(chat_id, "⛔ শুধু অ্যাডমিন বট রিস্টার্ট করতে পারেন।")
    elif cmd == "/autoserial" and owner:
        arg = (text.split() + [""])[1].lower()
        if arg in ("on", "off"):
            cfg_set("auto_serial", arg == "on")
            if arg == "on":
                handler_pool.submit(_safe, lambda _x: serial_discover(), None)
        send_text(chat_id, f"📺 নতুন সিরিয়াল অটো যোগ: <b>{'চালু ✅' if serial_allowed() else 'বন্ধ 🔴'}</b>\n"
                           "চালু: <code>/autoserial on</code>\nবন্ধ: <code>/autoserial off</code>", back_menu())
    elif cmd == "/apitest" and owner:
        send_text(chat_id, f"<code>{escape(api_test())}</code>", back_menu())
    elif cmd == "/catalog" and owner:
        arg = text.split()[1].lower() if len(text.split()) > 1 else ""
        if arg == "now":
            send_text(chat_id, "⏳ ক্যাটালগ চেক চালাচ্ছি...")
            catalog_cycle(force=True)
        send_text(chat_id, catalog_report(), back_menu())
    elif cmd == "/extras" and owner:
        send_text(chat_id, extras_report(), back_menu())
    elif cmd == "/backupmenu" and owner:
        send_text(chat_id, bk_menu_text(), bk_menu_markup())
    elif cmd == "/backup" and owner:
        send_text(chat_id, "⏳ ব্যাকআপ নিচ্ছি...")
        ok, info = do_backup()
        send_text(chat_id, bk_result_line(ok, info) + "\n\n" + bk_menu_text(), bk_menu_markup())
    elif cmd == "/restore" and owner:
        send_text(chat_id, bk_list_text(), bk_list_markup())
    elif cmd == "/test" and owner:
        parts = text.split()
        kind = parts[1].lower() if len(parts) > 1 and parts[1].lower() in ("promo", "spoiler") + CATALOG_KINDS else "episode"
        sample = {
            "id": f"test-{int(time.time())}", "title": f"Sample {KIND_META[kind]['word']}", "episode_number": 38,
            "release_date": datetime.now(LOCAL_TZ).strftime("%Y-%m-%d"),
            "audio_languages": ["bn"], "web_url": "https://www.zee5.com/",
            "description": "A dispute over kitchen expenses breaks out in the family. In the end, the daughter-in-law stands firm on her decision in front of everyone.",
        }
        info = ep_info({"title": "Sample Serial"}, 1, sample, "sample", "", kind)
        store_img(info)
        cap, markup = build_caption(info)
        send_text(chat_id, cap, markup)


def handle_callback(cb):
    msg = cb.get("message")
    if not msg:
        tg("answerCallbackQuery", callback_query_id=cb["id"])
        return
    chat_id = msg["chat"]["id"]
    msg_id = msg["message_id"]
    uid = cb.get("from", {}).get("id", chat_id)
    name = cb.get("from", {}).get("first_name", "বন্ধু")
    owner = is_admin(uid)
    parts = (cb.get("data") or "").split(":")
    cmd = parts[0]
    ensure_sub(chat_id, name)

    answer, after, alert = None, None, None

    if cmd == "toggle":
        on = toggle(chat_id, name)
        answer = "🔔 চালু হয়েছে" if on else "🔕 বন্ধ হয়েছে"
        after = lambda: edit_text(chat_id, msg_id, welcome_text(name, chat_id), main_menu(chat_id))
    elif cmd == "t" and len(parts) >= 2 and parts[1] in SHOW_SLUGS:
        sid = parts[1]
        page = to_int(parts[2]) if len(parts) > 2 else 0
        toggle_show(chat_id, sid)
        answer = "🔕 বন্ধ করা হলো" if sid in ensure_sub(chat_id)["muted"] else "🔔 চালু করা হলো"
        after = lambda: edit_text(chat_id, msg_id, shows_text(chat_id, page), shows_markup(chat_id, page))
    elif cmd in ("all_on", "all_off"):
        page = to_int(parts[1]) if len(parts) > 1 else 0
        set_all(chat_id, cmd == "all_on")
        answer = "✅ সব চালু" if cmd == "all_on" else "🚫 সব বন্ধ"
        after = lambda: edit_text(chat_id, msg_id, shows_text(chat_id, page), shows_markup(chat_id, page))
    elif cmd == "p":
        page = to_int(parts[1]) if len(parts) > 1 else 0
        after = lambda: edit_text(chat_id, msg_id, shows_text(chat_id, page), shows_markup(chat_id, page))
    elif cmd == "home":
        after = lambda: edit_text(chat_id, msg_id, welcome_text(name, chat_id), main_menu(chat_id))
    elif cmd == "shows":
        after = lambda: edit_text(chat_id, msg_id, shows_text(chat_id), shows_markup(chat_id))
    elif cmd == "settings":
        after = lambda: edit_text(chat_id, msg_id, settings_text(chat_id), settings_markup(chat_id))
    elif cmd == "st" and len(parts) > 1 and parts[1] in [c for c, *_ in SET_KINDS]:
        which = next(k for c, k, *_ in SET_KINDS if c == parts[1])
        now_on = toggle_setting(chat_id, which)
        answer = "✅ চালু হয়েছে" if now_on else "🚫 বন্ধ হয়েছে"
        pg = parts[2] if len(parts) > 2 else "k"
        after = lambda: edit_text(chat_id, msg_id, *settings_page(chat_id, pg))
    elif cmd == "sp":
        pg = parts[1] if len(parts) > 1 else "hub"
        if pg in ADMIN_PAGES and not owner:
            answer, alert = "⛔ শুধু অ্যাডমিন", True
        else:
            after = lambda: edit_text(chat_id, msg_id, *settings_page(chat_id, pg))
    elif cmd == "nav":
        st = _nav.get((chat_id, msg_id))
        if st and st["stack"]:
            p_text, p_markup = st["stack"].pop()
            after = lambda: edit_text(chat_id, msg_id, p_text, p_markup, _push=False)
        else:
            after = lambda: edit_text(chat_id, msg_id, welcome_text(name, chat_id), main_menu(chat_id), _push=False)
    elif cmd == "ad":
        if not owner:
            answer, alert = "⛔ শুধু অ্যাডমিন", True
        else:
            answer, after = admin_action(chat_id, msg_id, parts)
    elif cmd == "latest":
        after = lambda: edit_text(chat_id, msg_id, latest_menu_text(), latest_menu_markup())
    elif cmd == "lt" and len(parts) > 1:
        prov = None if parts[1] == "a" else OTT_SHORT.get(parts[1])
        answer = "📺 তালিকা আনছি..."
        page = to_int(parts[2], 1) if len(parts) > 2 else 1
        after = lambda: edit_text(chat_id, msg_id, latest_text(prov, page), latest_back_markup(prov, page))
    elif cmd == "lk" and len(parts) > 1 and parts[1] in [k for k, *_ in LATEST_KINDS]:
        kd = parts[1]
        answer = "📋 তালিকা আনছি..."
        after = lambda: edit_text(chat_id, msg_id, latest_kind_text(kd), latest_kind_markup(kd))
    elif cmd == "lr" and len(parts) > 1:
        answer = "⏳ ছবি আনছি..."
        after = lambda: send_recent_one(chat_id, parts[1])
    elif cmd == "li" and len(parts) > 1:
        answer = "⏳ ছবি আনছি..."
        after = lambda: send_latest_one(chat_id, parts[1])
    elif cmd == "sy" and len(parts) > 1:
        answer = "📖"
        after = lambda: send_synopsis(chat_id, parts[1])
    elif cmd == "ls" and len(parts) > 1:
        answer = "📖"
        after = lambda: send_synopsis_latest(chat_id, parts[1])
    elif cmd == "cl":
        after = lambda: tg("deleteMessage", chat_id=chat_id, message_id=msg_id)
    elif cmd == "gi" and len(parts) > 1:
        answer = "⏳ ছবি আনছি..."
        after = lambda: send_image_file(chat_id, parts[1])
    elif cmd == "cp" and len(parts) > 1:
        info = state.get("imgs", {}).get(parts[1])
        answer = "📋 লিংক নিচে পাঠালাম"
        after = lambda: send_text(chat_id, f"<code>{escape(info['link'])}</code>") if info else None
    elif cmd == "status":
        after = lambda: edit_text(chat_id, msg_id, status_text(chat_id), status_markup(chat_id))
    elif cmd in ("rs", "rsy"):
        if not owner:                                    # শুধু অ্যাডমিন
            answer, alert = "⛔ শুধু অ্যাডমিন বট রিস্টার্ট করতে পারেন", True
        elif cmd == "rs":
            after = lambda: edit_text(
                chat_id, msg_id,
                "♻️ <b>বট রিস্টার্ট করবেন?</b>\n" + LINE + "\nপ্রসেস নতুন করে চালু হবে, তথ্য সেভ থাকবে।",
                restart_confirm_markup())
        else:
            answer = "♻️ রিস্টার্ট হচ্ছে..."

            def after():
                edit_text(chat_id, msg_id, "♻️ <b>বট রিস্টার্ট হচ্ছে...</b>\nকয়েক সেকেন্ড অপেক্ষা করুন।")
                do_restart(chat_id, msg_id)
    elif cmd == "help":
        after = lambda: edit_text(chat_id, msg_id, help_text(owner), back_menu())
    elif cmd.startswith("bk"):
        if owner:
            answer, after = bk_callback(cmd, parts, chat_id, msg_id)
        else:
            answer, alert = "⛔ শুধু অ্যাডমিন", True
    elif cmd == "add_help" and owner:
        after = lambda: edit_text(chat_id, msg_id, add_help_text(), back_menu())
    elif cmd == "rm_menu" and owner:
        after = lambda: edit_text(chat_id, msg_id, "🗑 <b>কোন সিরিয়াল সরাবেন?</b>\n" + LINE, remove_markup())
    elif cmd == "rm" and owner and len(parts) > 1 and parts[1] in SHOW_SLUGS:
        sid = parts[1]
        kb = {"inline_keyboard": [[
            {"text": "✅ হ্যাঁ, সরান", "callback_data": f"rmy:{sid}"},
            {"text": "↩️ না", "callback_data": "rm_menu"},
        ]]}
        after = lambda: edit_text(
            chat_id, msg_id, f"⚠️ <b>{escape(show_name(sid))}</b> সরিয়ে দেবেন?", kb)
    elif cmd == "rmy" and owner and len(parts) > 1:
        removed = remove_show(parts[1])
        answer = "🗑 সরানো হলো" if removed else None
        after = lambda: edit_text(
            chat_id, msg_id,
            (f"🗑 <b>{escape(removed)}</b> সরানো হয়েছে।\n" if removed else "") +
            "🗑 <b>আর কোনটা সরাবেন?</b>\n" + LINE, remove_markup())

    tg("answerCallbackQuery", callback_query_id=cb["id"], text=answer, show_alert=alert)   # আগে স্পিনার বন্ধ (দ্রুত)
    if after:
        after()


def _safe(fn, arg):
    try:
        fn(arg)
    except Exception as e:
        print("[হ্যান্ডলার ত্রুটি]", e)


def poller():
    offset = None
    while True:
        j = tg("getUpdates", _t=70, timeout=50, offset=offset,
               allowed_updates=["message", "callback_query"])
        for u in j.get("result", []):
            offset = u["update_id"] + 1
            poll_state["offset"] = offset
            if "message" in u:
                handler_pool.submit(_safe, handle_message, u["message"])
            elif "callback_query" in u:
                handler_pool.submit(_safe, handle_callback, u["callback_query"])
        if not j.get("ok"):
            time.sleep(3)


# ---------------------------------------------------------------- Zee5 ডাটা
_tok = {"v": None, "exp": 0.0}
_tok_lock = threading.Lock()
_local = threading.local()


def zsession():
    s = getattr(_local, "s", None)
    if s is None:
        s = _local.s = make_session(Z_HEADERS, proxy=True)
    return s


def platform_token(force=False):
    with _tok_lock:
        if not force and _tok["v"] and time.time() < _tok["exp"]:
            return _tok["v"]
        r = launch_http.get(
            LAUNCH_URL,
            params={"ccode": "IN", "lang": "en", "version": "4", "country": "IN",
                    "state": "WB", "translation": "en", "platform_name": "androidtv_app"},
            headers={"User-Agent": "okhttp/4.9.3"}, timeout=(5, 15),
        )
        if r.status_code == 403:
            raise AccessDenied("ZEE5 launch API: HTTP 403")
        r.raise_for_status()
        token = (r.json().get("platform_token") or {}).get("token")
        if not token:
            raise RuntimeError("platform token পাওয়া যায়নি")
        _tok["v"], _tok["exp"] = token, time.time() + 300
        return token


def zget(url, params=None):
    """টোকেনসহ GET। ৪০০ হলে None। ৪০১/৪০৩ হলে টোকেন বদলে একবার আবার চেষ্টা।"""
    for attempt in (0, 1):
        r = zsession().get(url, params=params, timeout=(4, 8),
                           headers={"X-Access-Token": platform_token(force=attempt == 1)})
        if r.status_code == 400:
            return None
        if r.status_code in (401, 403):
            if attempt == 0:
                continue
            if r.status_code == 403:
                raise AccessDenied(f"ZEE5 HTTP 403 ({url[:60]})")
        r.raise_for_status()
        return r.json()
    return None


def show_id_from(link):
    if "sunnxt.com" in link:
        m = SUN_ID_RE.search(link)
        return f"sn-{m.group(1)}" if m else None
    if "sonyliv.com" in link:
        m = SONY_ID_RE.search(link)
        return f"sl-{m.group(1)}" if m else None
    m = re.search(r"0-6-[0-9a-zA-Z_-]+", link)
    return m.group(0) if m else None


def slug_from(link):
    if "sunnxt.com" in link:
        return ""
    if "sonyliv.com" in link:
        parts = [p for p in urlparse(link).path.split("/") if p]
        return parts[1] if len(parts) > 1 and parts[0] == "shows" else ""
    parts = [p for p in urlparse(link).path.split("/") if p]
    for i, p in enumerate(parts):
        if p == "details" and i + 1 < len(parts) and not parts[i + 1].startswith("0-"):
            return parts[i + 1]
    return ""


def to_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def first_nonempty(d, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None


def release_date(ep):
    keys = ("release_date", "releaseDate", "air_date", "airDate", "published_date",
            "publish_date", "on_air_date", "onair_date", "date")
    v = first_nonempty(ep, *keys)
    if v is not None:
        return str(v)
    for p in ("episode_details", "metadata", "details"):
        parent = ep.get(p)
        if isinstance(parent, dict):
            v = first_nonempty(parent, *keys)
            if v is not None:
                return str(v)
    return ""


def extract_languages(data):
    for key in ("audio_languages", "languages", "language"):
        values = data.get(key)
        if not isinstance(values, list):
            values = [values]
        labels = []
        for v in values:
            if isinstance(v, dict):
                v = first_nonempty(v, "name", "language", "code", "id")
            if isinstance(v, str) and v.strip():
                for n in re.split(r"[,/|;]+", v):             # "BEN,HIN" এর মতো একসাথে থাকলেও আলাদা করে
                    n = n.strip()
                    if n:
                        labels.append(LANGUAGE_NAMES.get(n.lower(), n))
        if labels:
            return ", ".join(dict.fromkeys(labels))
    return None


def hd_image_url(u):
    """ZEE5 এর ছোট লিস্ট-থাম্বনেইলকে অরিজিনাল (ফুল সাইজ) ছবির লিংকে বদলায়।"""
    p = urlparse(u)
    parts = p.path.split("/")
    if (p.scheme in ("http", "https") and p.hostname == "akamaividz.zee5.com"
            and len(parts) == 6 and parts[1] == "resources" and parts[2]
            and re.fullmatch(r"\d+x\d+", parts[4]) and parts[5]):
        path = f"/image/upload/resources/{parts[2]}/{parts[3]}/{parts[5]}"
        return urlunparse(("https", "akamaividz2.zee5.com", path, "", p.query, ""))
    return u


def find_image(obj):
    if isinstance(obj, dict):
        for key in ("image_url", "image", "list_image_url", "imageUrl", "thumbnail", "cover_image"):
            v = obj.get(key)
            if isinstance(v, str) and v.startswith("http"):
                return v
        for v in obj.values():
            r = find_image(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_image(v)
            if r:
                return r
    return None


def find_url(obj):
    keys = ("web_url", "weburl", "url", "web_link", "deeplink", "deep_link", "permalink", "share_url")
    if isinstance(obj, dict):
        for k in keys:
            v = obj.get(k)
            if isinstance(v, str) and "zee5.com" in v:
                return v
        for v in obj.values():
            r = find_url(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_url(v)
            if r:
                return r
    return None


def slugify(text):
    t = (text or "").strip().lower().replace("'", "")
    t = re.sub(r"[^a-z0-9]+", "-", t)
    return re.sub(r"-+", "-", t).strip("-")


def episode_link(ep, sid, show_name_, slug):
    if ep.get("link"):
        return ep["link"]
    if is_sun(sid):
        return SUNNXT_WEB + "/"
    if is_sony(sid):
        return sony_episode_link(ep, slug)
    u = find_url(ep)
    if u:
        return u
    path = first_nonempty(ep, "web_url", "weburl", "slug")
    if isinstance(path, str) and path.lstrip("/").startswith("tv-shows/details/"):
        return urljoin("https://www.zee5.com/", path.lstrip("/"))
    eid = ep.get("id")
    es = slugify(first_nonempty(ep, "title", "original_title") or "")
    if eid and es:
        return f"https://www.zee5.com/tv-shows/details/{slug or slugify(show_name_)}/{sid}/{es}/{eid}"
    return "https://www.zee5.com/"


HTAG_PLATFORM = {"ZEE5": "Zee5", "SonyLIV": "SonyLIV", "SunNXT": "SunNXT"}
IMG_HEAD = {"episode": "🆕 New Episode Released!", "promo": "🎬 New Promo Released!",
            "spoiler": "👀 Episode Spoiler Released!", "movie": "🎬 New Movie Released!",
            "webseries": "🕸 New Web Series Released!", "cartoon": "🧸 New Cartoon Released!",
            "trailer": "🎞 New Trailer Released!"}


def img_caption(kind, name, title, season_no, ep_no, lang, platform, date_raw, short_date):
    """'Get Image' চাপলে ছবির নিচে যে ডিজাইনের ক্যাপশন আসে।"""
    try:
        sn = int(season_no)
    except (TypeError, ValueError):
        sn = 0
    try:
        day = datetime.strptime(date_raw, "%Y-%m-%d").strftime("%A")
    except ValueError:
        day = "N/A"
    bar = "━" * 19
    return (f"{IMG_HEAD.get(kind, IMG_HEAD['episode'])}\n{bar}\n"
            + (f"{KIND_META[kind]['icon']} {KIND_META[kind]['noun']} Name: {escape(title or name or 'N/A')}\n"
               if kind in CATALOG_KINDS else
               f"📺 Serial Name: {escape(name or 'N/A')}\n"
               f"📝 Episode Name: {escape(title)}\n"
               f"🎞 Season Number: {sn if sn > 0 else 'N/A'}\n"
               f"🎬 Episode Number: {ep_no if ep_no > 0 else 'N/A'}\n") +
            f"🌐 Language: {escape(lang)}\n"
            f"📡 Platform: {escape(platform)}\n"
            f"🔊 Release Day: {day}\n"
            f"📅 Release Date: {escape(short_date)}\n"
            f"{bar}\n"
            f"{KIND_META[kind]['tag']} #{HTAG_PLATFORM.get(platform, platform)} #ASNotifierBot\n\n"
            f"<b>Thanks For Using AS Notifier Bot 💜</b>")


def _weekday(date_raw):
    try:
        return datetime.strptime(date_raw, "%Y-%m-%d").strftime("%A")
    except (TypeError, ValueError):
        return ""


def fmt_duration(ep, kind="episode"):
    """সময়কাল '00h 53m 00s' আকারে; না পেলে খালি (তখন লাইনটা বাদ যায়)।"""
    for src in (ep, ep.get("metadata") if isinstance(ep.get("metadata"), dict) else {},
                ep.get("episode_details") if isinstance(ep.get("episode_details"), dict) else {}):
        for k in ("duration", "duration_seconds", "runtime", "length", "durationInSeconds"):
            v = src.get(k) if isinstance(src, dict) else None
            try:
                n = float(v)
            except (TypeError, ValueError):
                continue
            if n > 0:
                secs = int(round(n)) if (n >= 100 or kind == "trailer") else int(round(n * 60))
                h, rem = divmod(secs, 3600)
                m, sec = divmod(rem, 60)
                return f"{h:02d}h {m:02d}m {sec:02d}s"
    return ""


def ep_info(show, season_no, ep, sid, slug, kind="episode", fallback_today=False):
    default_title = {"episode": "New Episode", "promo": "New Promo", "spoiler": "Episode Spoiler"}.get(kind) or ("New " + KIND_META[kind]["word"])
    title = ep.get("title") or ep.get("original_title") or default_title
    name = show.get("title") or show.get("original_title") or ""
    ep_no = to_int(ep.get("episode_number") or ep.get("orderid"), 0)
    date_raw = release_date(ep)[:10]
    if not date_raw and fallback_today:            # প্ল্যাটফর্ম তারিখ না দিলে (যেমন SonyLIV) আজকের তারিখ/বার
        date_raw = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
    try:
        d = datetime.strptime(date_raw, "%Y-%m-%d")
        long_date, short_date = d.strftime("%B %d, %Y"), d.strftime("%d-%B-%Y")
    except ValueError:
        long_date = short_date = date_raw or "N/A"
    lang = extract_languages(ep) or extract_languages(show) or "Bengali (বাংলা)"
    raw = find_image(ep) or ""
    images = []
    if raw:
        for u in (hd_image_url(raw), raw):
            if u not in images:
                images.append(u)
    for u in list(ep.get("image_alts") or []) + [show.get("image_url") or ""]:
        if u and u.startswith("http") and u not in images:
            images.append(u)
    eid = str(ep.get("id") or "")
    synopsis = ep.get("synopsis") or find_synopsis(ep, title)
    label = f"S{int(season_no):02d}·E{ep_no:02d}" if kind == "episode" else KIND_META[kind]["word"].upper()
    return {
        "title": title, "show": name, "label": label,
        "long_date": long_date, "short_date": short_date, "lang": lang,
        "link": episode_link(ep, sid, name, slug), "date_raw": date_raw,
        "images": images,
        "platform": PNAME[provider(sid)],
        "kind": kind, "eid": eid, "key": make_key(sid, kind, eid or title),
        "synopsis": synopsis, "syn_scope": ep.get("syn_scope") or "episode",
        "season_no": to_int(season_no, 0), "ep_no": ep_no, "duration": fmt_duration(ep, kind),
        "day": _weekday(date_raw),
        "img_cap": img_caption(kind, name, title, season_no, ep_no, lang, PNAME[provider(sid)], date_raw, short_date),
    }


def build_caption(i):
    kind = i.get("kind", "episode")
    meta = KIND_META[kind]

    def make(with_link):
        name = i["title"] if kind != "episode" else f"{i['title']} - {i['long_date']}"
        tags = HASHTAGS.format(platform=i["platform"]).replace("#NewEpisode", meta["tag"])
        t = (f"{escape(tags)}\n"
             f"<blockquote><b>{escape(meta['title'])}</b></blockquote>\n")
        if kind in CATALOG_KINDS:
            t += (f"<blockquote>{meta['icon']} <b>{meta['noun']} Name:</b> "
                  f"<code>{escape(i['show'] or i['title'])}</code></blockquote>\n")
        else:
            t += (f"<blockquote>📺 <b>Serial Name:</b> <code>{escape(i['show'])}</code></blockquote>\n"
                  f"📝 <b>{meta['word']} Name:</b> <code>{escape(name)}</code>\n")
        if i.get("season_no", 0) > 0:
            t += f"🎞 <b>Season Number:</b> <code>{i['season_no']}</code>\n"
        if i.get("ep_no", 0) > 0:
            t += f"🎬 <b>Episode Number:</b> <code>{i['ep_no']}</code>\n"
        t += (f"🌐 <b>Language:</b> <code>{escape(i['lang'])}</code>\n"
              f"📡 <b>Platform:</b> <code>{escape(i['platform'])}</code>\n")
        if i.get("duration"):
            t += f"🎯 <b>Duration:</b> <code>{escape(i['duration'])}</code>\n"
        if i.get("day"):
            t += f"🔊 <b>Release Day:</b> <code>{escape(i['day'])}</code>\n"
        t += f"📅 <b>Release Date:</b> <code>{escape(i['short_date'])}</code>\n"
        if with_link:
            t += f"\n🔗 <b><i>Link:</i></b> <code>{escape(i['link'])}</code>\n"
        return t + f"\n<b>Thanks For Using AS Notifier Bot 💜</b>"

    cap = make(True)
    if len(cap) > 1000:                       # ছবির ক্যাপশনের সীমা ১০২৪ — লিংক বাটনে আছেই
        cap = make(False)
    return cap, notif_markup(i)


# ---------------------------------------------------------------- এপিসোড আনা
def newest_first(items):
    if len(items) < 2:
        return False
    a = to_int(items[0].get("episode_number") or items[0].get("orderid"))
    b = to_int(items[-1].get("episode_number") or items[-1].get("orderid"))
    return a > b > 0


def season_episodes(season_id):
    page = zget(API + "/", {
        "season_id": season_id, "translation": "en", "country": "IN",
        "type": "episode", "asset_subtype": "tvshow",
        "page": 1, "limit": 100,
        **({"on_air": "true"} if zee_on_air() else {}),
    })
    if not page:
        return []
    items = list(page.get("episode") or [])
    if newest_first(items):                 # নতুন-থেকে-পুরনো হলে ১ রিকোয়েস্টই যথেষ্ট
        return items
    seen_urls = set()
    while page.get("next_episode_api") and len(seen_urls) < MAX_PAGES:
        u = page["next_episode_api"]
        if u in seen_urls:
            break
        seen_urls.add(u)
        page = zget(u)
        if not page:
            break
        more = list(page.get("episode") or [])
        if not more:
            break
        items.extend(more)
    return items


def latest_episodes(sid):
    if is_sun(sid):
        return sn_latest_episodes(sid)
    if is_sony(sid):
        return sony_latest_episodes(sid)
    c = season_cache.get(sid)
    if not c or time.time() - c["ts"] > 90:        # সিজন তথ্য ১.৫ মিনিট ক্যাশ (নতুন সিজন দ্রুত ধরতে)
        show = zget(f"{API}/{sid}", {"translation": "en", "country": "IN"})
        if not show:
            raise RuntimeError("শো ডিটেইলস পাওয়া যায়নি")
        seasons = sorted(show.get("seasons") or [],
                         key=lambda s: to_int(s.get("orderid") or s.get("index")))
        seasons = [s for s in seasons if s.get("id")]
        if not seasons:
            raise RuntimeError("কোনো সিজন পাওয়া যায়নি")
        c = {"show": show, "seasons": seasons, "use": len(seasons) - 1, "ts": time.time()}
        season_cache[sid] = c

    seasons = c["seasons"]
    order = [c["use"]] + [i for i in range(len(seasons) - 1, -1, -1) if i != c["use"]]
    for idx in order:
        eps = season_episodes(seasons[idx]["id"])
        if eps:
            c["use"] = idx
            s = seasons[idx]
            season_no = to_int(s.get("orderid") or s.get("index"), idx + 1)
            return c["show"], season_no, eps
    return c["show"], 1, []


# ---------------------------------------------------------------- SonyLIV ডাটা
_stok = {"v": None, "exp": 0.0}
_stok_lock = threading.Lock()
_slocal = threading.local()
sony_tok_http = make_session(SONY_HEADERS)
if SONY_PROXIES:
    sony_tok_http.proxies = SONY_PROXIES


def ssession():
    s = getattr(_slocal, "s", None)
    if s is None:
        s = _slocal.s = make_session(SONY_HEADERS)
        if SONY_PROXIES:
            s.proxies = SONY_PROXIES
    return s


def sony_token(force=False):
    with _stok_lock:
        if not force and _stok["v"] and time.time() < _stok["exp"]:
            return _stok["v"]
        r = sony_tok_http.get(f"{SONY_API}/1.4/A/ENG/WEB/ALL/GETTOKEN", timeout=(5, 15))
        if r.status_code in (401, 403):
            raise AccessDenied(f"SonyLIV token API: HTTP {r.status_code}")
        r.raise_for_status()
        token = r.json().get("resultObj")
        if not isinstance(token, str) or not token:
            raise RuntimeError("SonyLIV security token পাওয়া যায়নি")
        _stok["v"], _stok["exp"] = token, time.time() + 600
        return token


def sget(path, params=None):
    """SonyLIV API GET। ৪০০/৪০৪ হলে None। ৪০১/৪০৩ হলে টোকেন বদলে একবার আবার চেষ্টা।"""
    for attempt in (0, 1):
        r = ssession().get(f"{SONY_API}/{path}", params=params, timeout=(4, 8),
                           headers={"security_token": sony_token(force=attempt == 1)})
        if r.status_code in (400, 404):
            return None
        if r.status_code in (401, 403):
            if attempt == 0:
                continue
            raise AccessDenied(f"SonyLIV HTTP {r.status_code} ({path[:50]})")
        r.raise_for_status()
        j = r.json()
        if j.get("resultCode") == "KO":
            raise RuntimeError(str(j.get("message") or "SonyLIV error")[:80])
        return j.get("resultObj")
    return None


_IMG_EXT = re.compile(r"\.(?:jpe?g|png|webp)(?:\?|$)", re.I)
_IMG_KEYS = ("thumbnail", "thumb", "landscapethumb", "portraitthumb", "imageurl", "image",
             "poster", "landscape", "episodeimg", "episodethumbnail")


def _sony_images(obj, out, key=""):
    """out: [(ফিল্ডের নাম, লিংক)] — নাম দেখেই পরে বাছাই হয় (এপিসোডের ল্যান্ডস্কেপ থাম্বনেইল বনাম পোস্টার)।"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            _sony_images(v, out, str(k).lower())
    elif isinstance(obj, list):
        for v in obj:
            _sony_images(v, out, key)
    elif isinstance(obj, str) and obj.startswith("http"):
        host_ok = "slivcdn.com" in obj or "sonyliv.com" in obj
        if host_ok and (_IMG_EXT.search(obj) or key in _IMG_KEYS):
            if all(obj != u for _, u in out):
                out.append((key, obj))


_SN_BAD = ("portrait", "poster", "vertical", "9x16", "2x3", "3x4")
_SN_WORST = ("logo", "icon", "square")
_SN_GOOD = ("landscape", "16x9", "horizontal", "episode", "widescreen")


def _sony_score(key, url):
    t = f"{key} {url}".lower()
    sc = 0
    if any(w in t for w in _SN_BAD):
        sc -= 10                                  # সিরিয়ালের পোস্টার/পোর্ট্রেট ছবি সবার শেষে
    if any(w in t for w in _SN_WORST):
        sc -= 20
    if any(w in t for w in _SN_GOOD):
        sc += 6                                   # এপিসোডের আসল ল্যান্ডস্কেপ থাম্বনেইল সবার আগে
    if "thumb" in t:
        sc += 2
    return sc


def sony_images(obj):
    """সম্ভাব্য সব ছবির লিংক — এপিসোডের আসল থাম্বনেইল আগে, পোস্টার শেষে।"""
    found = []
    _sony_images(obj, found)
    ranked = sorted(found, key=lambda kv: -_sony_score(*kv))     # স্টেবল: সমান হলে আগের ক্রমই
    return [u for _, u in ranked]


def sony_image(obj):
    imgs = sony_images(obj)
    if not imgs:
        return ""
    return re.sub(r"([?&]w=)\d+", r"\g<1>1280", imgs[0])


_SONY_DATE_KEYS = ("broadcastDate", "telecastDate", "airDate", "episodeAirDate", "releaseDate", "startDate",
                   "contentDate", "publishedDate", "creationDate")
_SONY_SKIP = ("end", "expir", "valid", "licen", "modif", "updat", "last", "birth")


def _sony_parse_date(v):
    if v in (None, ""):
        return ""
    n = to_int(v, 0)
    if n > 10 ** 11:                               # মিলিসেকেন্ড
        n //= 1000
    if n > 10 ** 8:
        return datetime.fromtimestamp(n, LOCAL_TZ).strftime("%Y-%m-%d")
    if isinstance(v, str):
        t = v.strip()
        if re.match(r"\d{4}-\d{2}-\d{2}", t):
            return t[:10]
        for f in ("%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(t[:len(datetime.now().strftime(f)) + 2].strip(), f).strftime("%Y-%m-%d")
            except ValueError:
                continue
    return ""


def sony_date(m):
    srcs = [m, m.get("emfAttributes") if isinstance(m.get("emfAttributes"), dict) else {}]
    for src in srcs:                               # আগে পরিচিত নামগুলো
        for k in _SONY_DATE_KEYS:
            d = _sony_parse_date(src.get(k))
            if d:
                return d
    for src in srcs:                               # না পেলে নামে "date" আছে এমন যেকোনো ফিল্ড
        for k, v in src.items():
            kl = str(k).lower()
            if "date" in kl and not any(x in kl for x in _SONY_SKIP):
                d = _sony_parse_date(v)
                if d:
                    return d
    return ""


def sony_episode_link(ep, slug):
    eid = ep.get("id")
    if not slug or not eid:
        return "https://www.sonyliv.com/"
    es = slugify(ep.get("title") or "") or f"episode-{to_int(ep.get('episode_number'))}"
    return f"https://www.sonyliv.com/shows/{slug}/{es}-{eid}"


_DATE_LIKE = re.compile(
    r"^\W*(?:\d{1,2}[\s\-/.]+[A-Za-z]{3,9}[\s\-/.,]+\d{2,4}|[A-Za-z]{3,9}[\s\-/.]+\d{1,2}(?:st|nd|rd|th)?[\s\-/.,]+\d{2,4}"
    r"|\d{4}[\-/.]\d{1,2}[\-/.]\d{1,2}|\d{1,2}[\-/.]\d{1,2}[\-/.]\d{2,4})\W*$")


def sony_title(m, show_title="", ep_no=0):
    """SonyLIV-এর আসল এপিসোড শিরোনাম — শুধু তারিখ বা সিরিয়ালের নাম হলে বাদ দিয়ে অন্য ফিল্ড দেখে।"""
    st = (show_title or "").strip().lower()
    for k in ("episodeTitle", "title", "originalTitle", "contentTitle", "displayTitle", "shortTitle", "name"):
        v = m.get(k)
        if isinstance(v, str):
            t = " ".join(v.split())
            if t and not _DATE_LIKE.match(t) and t.lower() != st:
                return t
    return f"Episode {ep_no}" if ep_no else ""


def sony_norm(c, show):
    """SonyLIV এর এপিসোড কন্টেইনারকে ZEE5-র মতো সহজ ডিক্টে বদলায়, যাতে বাকি কোড একই থাকে।"""
    m = c.get("metadata") or {}
    lang = m.get("language") or m.get("audioLanguage")
    return {
        "id": str(c.get("id")),
        "title": sony_title(m, show.get("title"), to_int(m.get("episodeNumber"))),
        "episode_number": to_int(m.get("episodeNumber")),
        "release_date": sony_date(m),
        "duration": m.get("duration"),
        "audio_languages": lang if isinstance(lang, list) else ([lang] if lang else []),
        "image_url": sony_image(c) or show.get("image_url") or "",
        "image_alts": sony_images(c)[:4],
        "synopsis": find_synopsis(c, m.get("episodeTitle") or m.get("title") or ""),
    }


def sony_details(real_id):
    """রিটার্ন: (শো ডিক্ট বা None, সিজন লিস্ট — পুরনো -> নতুন)"""
    res = sget(f"1.9/R/ENG/WEB/IN/DL/DETAIL/{real_id}",
               {"kids_safe": "false", "from": 0, "to": 49})
    conts = (res or {}).get("containers") or []
    if not conts or not isinstance(conts[0], dict):
        return None, []
    cont = conts[0]
    meta = cont.get("metadata") or {}
    seasons = [c for c in (cont.get("containers") or [])
               if isinstance(c, dict) and to_int(c.get("id"))]
    seasons.sort(key=lambda c: to_int((c.get("metadata") or {}).get("season")))
    show = {"title": meta.get("title") or meta.get("originalTitle") or "",
            "language": meta.get("language"), "image_url": sony_image(cont)}
    return show, seasons


def sony_season_episodes(season_id):
    path = f"1.4/R/ENG/WEB/IN/CONTENT/DETAIL/BUNDLE/{season_id}"

    def page(cursor, order):
        res = sget(path, {"from": cursor, "to": cursor + 99,
                          "orderBy": "episodeNumber", "sortOrder": order})
        conts = (res or {}).get("containers") or []
        inner = (conts[0] or {}).get("containers") if conts and isinstance(conts[0], dict) else []
        return [c for c in (inner or []) if isinstance(c, dict) and to_int(c.get("id"))]

    items = page(0, "desc")                      # সবচেয়ে নতুন ১০০টা — ১ রিকোয়েস্টই যথেষ্ট
    if not items:
        return []
    a = to_int((items[0].get("metadata") or {}).get("episodeNumber"))
    b = to_int((items[-1].get("metadata") or {}).get("episodeNumber"))
    if len(items) < 2 or a > b > 0:
        return items
    items = []                                   # ক্রম অন্যরকম হলে পুরোটা পেজ করে আনি
    for n in range(MAX_PAGES):
        batch = page(n * 100, "asc")
        items.extend(batch)
        if len(batch) < 100:
            break
    return items


def sony_latest_episodes(sid):
    real = sid[3:]
    c = season_cache.get(sid)
    if not c or time.time() - c["ts"] > 90:
        show, seasons = sony_details(real)
        if not show:
            raise RuntimeError("SonyLIV শো ডিটেইলস পাওয়া যায়নি")
        if not seasons:
            raise RuntimeError("SonyLIV: কোনো সিজন পাওয়া যায়নি")
        c = {"show": show, "seasons": seasons, "use": len(seasons) - 1, "ts": time.time()}
        season_cache[sid] = c
    seasons = c["seasons"]
    order = [c["use"]] + [i for i in range(len(seasons) - 1, -1, -1) if i != c["use"]]
    for idx in order:
        raw = sony_season_episodes(seasons[idx]["id"])
        if raw:
            c["use"] = idx
            sm = seasons[idx].get("metadata") or {}
            season_no = to_int(sm.get("season") or sm.get("seasonNumber"), idx + 1)
            return c["show"], season_no, [sony_norm(x, c["show"]) for x in raw]
    return c["show"], 1, []


# ---------------------------------------------------------------- SunNXT ডাটা
# লগইন লাগে না। এক কলে শো-র সর্বশেষ এপিসোডের তালিকা আসে (নতুন -> পুরনো)।
# প্রতি ৫ সেকেন্ডের চেকে হালকা কল (শুধু আইডি/টাইটেল/তারিখ); নতুন এপিসোড দেখা গেলেই
# ছবি/ভাষা/নম্বরসহ পুরো তথ্য একবার আনা হয় — তাই ডাটা কম খরচ হয়।
SN_COUNT = 8
SN_FIELDS = "contents,generalInfo,images,globalServiceName,globalServiceId"
sn_cache = {}                      # sid -> {"detail": {এপিসোড আইডি: এপিসোড}}
_snlocal = threading.local()


def snsession():
    s = getattr(_snlocal, "s", None)
    if s is None:
        s = _snlocal.s = make_session(SUNNXT_HEADERS)
        if SUNNXT_PROXIES:
            s.proxies = SUNNXT_PROXIES
    return s


def sn_get(real_id, extra=None, count=SN_COUNT):
    """রিটার্ন: results লিস্ট; শো না পেলে None। ব্লক হলে AccessDenied।"""
    params = {"orderBy": "releaseDate", "orderMode": "-1", "startIndex": 1, "count": count}
    if extra:
        params.update(extra)
    r = None
    for bust in (True, False):                       # আগে ক্যাশ-বাস্টার সহ; সমস্যা হলে ছাড়া
        q = dict(params)
        if bust:
            q["_"] = int(time.time() * 1000)         # প্রতিবার আলাদা URL — CDN ক্যাশ এড়ায়
        try:
            r = snsession().get(f"{SUNNXT_API}/GID_{real_id}/", params=q, timeout=(4, 8))
        except requests.RequestException:
            if not bust:
                raise
            continue
        if r.status_code == 200 or not bust:
            break
    if r.status_code in (401, 403, 429):
        raise AccessDenied(f"SunNXT HTTP {r.status_code}")
    try:
        j = r.json()
    except ValueError:
        r.raise_for_status()
        raise RuntimeError("SunNXT রেসপন্স বোঝা যায়নি")
    code = j.get("code")
    if code in (401, 403):
        raise AccessDenied(f"SunNXT code {code}")
    if code == 200:
        return j.get("results") or []
    if code in (400, 404):
        return None
    raise RuntimeError(f"SunNXT: {str(j.get('message') or code)[:70]}")


def sn_date(it):
    for v in (it.get("startDate"), it.get("releaseDate")):
        if isinstance(v, str) and re.match(r"\d{4}-\d{2}-\d{2}", v):
            return v[:10]
    m = re.search(r"([A-Za-z]{3})\w* (\d{1,2}), (\d{4})", it.get("title") or "")
    if m:
        try:
            return datetime.strptime(" ".join(m.groups()), "%b %d %Y").strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


_sn_base_cache = {}


def sn_show_base(real_id, name):
    """লিংকের নামের অংশ, যেমন 'suntv-bengali-serial-chhanagiri' — আপনার দেওয়া সিরিয়াল-লিংক থেকেই নেয়।"""
    if real_id in _sn_base_cache:
        return _sn_base_cache[real_id]
    base = ""
    for link in list(SHOW_LINKS) + list(state.get("links", [])):
        if f"sunnxt.com/" in link and f"/detail/{real_id}" in link:
            m = re.search(r"sunnxt\.com/(.+?)-episodeno\d+", link)
            if m:
                base = m.group(1)
                break
    if not base:
        base = "suntv-bengali-serial-" + (slugify(name) or "show")
    if name:
        _sn_base_cache[real_id] = base
    return base


def sn_ep_link(it, real_id, eid, ep_no, date_s):
    """সান এনএক্সটির নিজস্ব ফরম্যাটের লিংক: .../suntv-bengali-serial-NAME-episodenoN-Nov25-2026/detail/শো/এপিসোড"""
    def find(o, d=0):                              # API নিজেই পুরো লিংক দিলে সেটাই নিই
        if d > 6:
            return ""
        if isinstance(o, str):
            return o if ("/detail/" in o and "sunnxt.com" in o and o.startswith("http")) else ""
        if isinstance(o, dict):
            for v in o.values():
                r = find(v, d + 1)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = find(v, d + 1)
                if r:
                    return r
        return ""
    got = find(it)
    if got and f"/detail/{real_id}/{eid}" in got:
        return got.split("?")[0]
    name = it.get("globalServiceName") or ""
    parts = [sn_show_base(real_id, name)]
    if ep_no:
        parts.append(f"episodeno{ep_no}")
    try:
        d = datetime.strptime(date_s, "%Y-%m-%d")
        parts.append(f"{d.strftime('%b%d')}-{d.year}")        # যেমন Sep01-2026 (দিন দুই অঙ্কে)
    except ValueError:
        pass
    return f"{SUNNXT_WEB}/{'-'.join(parts)}/detail/{real_id}/{eid}"


def sn_norm(it, real_id):
    """SunNXT এপিসোডকে ZEE5-র মতো সহজ ডিক্টে বদলায়, যাতে বাকি কোড একই থাকে।"""
    gi = it.get("generalInfo") or {}
    c = it.get("content") or {}
    eid = str(it.get("_id") or gi.get("_id") or "")
    m = re.match(r"\s*E(?:P)?\s*(\d+)", gi.get("displayTitle") or "", re.I)
    ep_no = int(m.group(1)) if m else to_int(c.get("serialNo"), 0)
    langs = c.get("language") or []
    values = (it.get("images") or {}).get("values") or []
    posters = {x.get("resolution"): x.get("link") for x in values
               if isinstance(x, dict) and x.get("type") == "coverposter" and x.get("link")}
    urls = [posters[r] for r in ("1920x1080", "1280x720", "960x540", "640x360") if r in posters]
    urls += [x["link"] for x in values
             if isinstance(x, dict) and x.get("type") == "thumbnail" and x.get("link")][:1]
    return {
        "id": eid,
        "title": it.get("title") or gi.get("title") or "",
        "episode_number": ep_no,
        "release_date": sn_date(it),
        "duration": c.get("duration") or gi.get("duration"),
        "audio_languages": langs if isinstance(langs, list) else [langs],
        "image_url": urls[0] if urls else "",
        "image_alts": urls[1:],
        "link": sn_ep_link(it, real_id, eid, ep_no, sn_date(it)),
        "synopsis": find_synopsis(it, it.get("title") or gi.get("title") or ""),
    }


def sn_show(real_id):
    """সিরিয়াল যোগের সময় লিংক ঠিক কি না যাচাই করতে।"""
    res = sn_get(real_id, count=1)
    name = (res[0].get("globalServiceName") if res else "") or ""
    return {"title": name, "image_url": ""} if name else None


def sn_latest_episodes(sid):
    real = sid[3:]
    light = sn_get(real)
    if not light:
        raise RuntimeError("SunNXT: শো/এপিসোড পাওয়া যায়নি")
    det = sn_cache.setdefault(sid, {"detail": {}})["detail"]
    ids = [str(x.get("_id")) for x in light if x.get("_id")]
    if any(i not in det for i in ids):             # নতুন এপিসোড — এবার ছবিসহ পুরো তথ্য আনি
        try:
            for x in sn_get(real, {"fields": SN_FIELDS}) or []:
                if x.get("_id"):
                    det[str(x["_id"])] = sn_norm(x, real)
            while len(det) > 60:
                det.pop(next(iter(det)))
        except AccessDenied:
            raise
        except Exception as e:                     # বিস্তারিত না এলেও নোটিফিকেশন আটকাবে না (ছবি ছাড়া যাবে)
            print(f"[SunNXT বিস্তারিত ত্রুটি] {sid}: {e}")
    eps = []
    for x in light:
        eid = str(x.get("_id") or "")
        if eid:
            eps.append(det.get(eid) or sn_norm(x, real))
    name = next((x.get("globalServiceName") for x in light if x.get("globalServiceName")), "")
    img = next((e["image_url"] for e in eps if e.get("image_url")), "")
    return {"title": name, "image_url": img}, 1, eps


def fetch_show(sid):
    """সিরিয়াল যোগের সময় লিংক ঠিক কি না যাচাই করতে।"""
    if is_sun(sid):
        return sn_show(sid[3:])
    if is_sony(sid):
        show, _ = sony_details(sid[3:])
        return show
    return zget(f"{API}/{sid}", {"translation": "en", "country": "IN"})


def sort_key(ep):
    return (release_date(ep), to_int(ep.get("episode_number") or ep.get("orderid")))


# ---------------------------------------------------------------- নোটিফিকেশন (ফাস্ট)
def wants(s, sid, kind):
    """এই সাবস্ক্রাইবার কি এই সিরিয়ালের এই ধরনের নোটিফিকেশন চায়?"""
    if not s.get("on", True) or sid in s.get("muted", []):
        return False
    if kind in CATALOG_KINDS:
        return s.get(kind, True)
    if kind == "promo":
        return s.get("promo", True)
    if kind == "spoiler":
        return s.get("spoiler", True)
    return True


def _date_ts(date_s):
    """রিলিজ তারিখ -> টাইমস্ট্যাম্প (সাজানোর জন্য); তারিখ না থাকলে ৩০ দিন আগের ধরে নেয়।"""
    try:
        return datetime.strptime((date_s or "")[:10], "%Y-%m-%d").replace(tzinfo=LOCAL_TZ).timestamp()
    except ValueError:
        return time.time() - 30 * 86400


def record_recent(sid, info, ts=None, overwrite=True):
    """প্রতিটা নোটিফিকেশন (এপিসোড/প্রোমো/স্পয়লার/মুভি/ওয়েব সিরিজ/কার্টুন/ট্রেলার) /latest-এর জন্য মনে রাখে — সর্বশেষ ১২০০টা।
    ts দিলে (আগে থেকে থাকা কনটেন্টের ব্যাকফিল) সেই সময় ধরে সাজানো হয়; নোটিফিকেশন যায় না।"""
    with lock:
        r = state.setdefault("recent", {})
        if not overwrite and info["key"] in r:
            return
        r.pop(info["key"], None)
        r[info["key"]] = {"sid": sid, "ts": ts or time.time(), "info": info}
        while len(r) > 1200:
            r.pop(next(iter(r)))
    mark_dirty()


def backfill_recent(sid, show, season_no, ep, kind):
    """আগে থেকেই OTT-তে থাকা কনটেন্ট চুপচাপ /latest-এ তোলে (কোনো নোটিফিকেশন পাঠায় না)।"""
    info = ep_info(show, season_no, ep, sid, SHOW_SLUGS.get(sid, ""), kind, fallback_today=False)
    store_img(info)
    record_recent(sid, info, ts=_date_ts(info.get("date_raw")), overwrite=False)


def notify_all(sid, show, season_no, ep, kind="episode"):
    info = ep_info(show, season_no, ep, sid, SHOW_SLUGS.get(sid, ""), kind, fallback_today=True)
    store_img(info)
    record_recent(sid, info)
    cap, markup = build_caption(info)
    with lock:
        targets = [int(c) for c, s in state["subs"].items() if wants(s, sid, kind)]
    if not targets:
        return

    # প্রথম জনকে পাঠিয়ে Telegram এর file_id নেওয়া হয়, বাকিদের সেটা দিয়ে একসাথে (প্যারালাল) পাঠানো হয়
    first, rest = targets[0], targets[1:]
    fid, sent = None, False
    for url in info["images"]:                       # ১) ছবির লিংক সরাসরি
        j = tg("sendPhoto", chat_id=first, photo=url, caption=cap,
               parse_mode="HTML", reply_markup=markup)
        if j.get("ok"):
            fid, sent = photo_file_id(j), True
            break
    if not sent:
        for url in info["images"]:                   # ২) নিজে ডাউনলোড করে আপলোড
            data = download_image(url)
            if data:
                j = tg_upload_photo(first, data, cap, markup)
                if j.get("ok"):
                    fid, sent = photo_file_id(j), True
                    break
    if not sent:                                     # ৩) শেষে শুধু টেক্সট
        send_text(first, cap, markup)
    set_img_fid(info["key"], fid)
    runtime["sent"] += 1

    def send_one(chat_id):
        j = {}
        if fid:
            j = tg("sendPhoto", chat_id=chat_id, photo=fid, caption=cap,
                   parse_mode="HTML", reply_markup=markup)
        if not j.get("ok"):
            j = send_text(chat_id, cap, markup)
        if j.get("ok"):
            runtime["sent"] += 1
        elif j.get("error_code") == 403 and chat_id != OWNER_ID:   # বট ব্লক করেছে — বন্ধ করে দিই
            with lock:
                state["subs"].get(str(chat_id), {})["on"] = False
            mark_dirty()

    if rest:
        list(fan_pool.map(send_one, rest))


def dispatch(sid, show, season_no, new_eps, kind="episode"):
    """নতুন এপিসোডগুলো পুরনো -> নতুন ক্রমে পাঠায় (ব্যাকগ্রাউন্ডে)।"""
    for ep in new_eps:
        try:
            notify_all(sid, show, season_no, ep, kind)
            print(f"[নোটিফাই:{kind}] {show.get('title')} - {ep.get('title')}")
        except Exception as e:
            print("[নোটিফাই ত্রুটি]", e)


# ---------------------------------------------------------------- প্রোমো ও এপিসোড স্পয়লার
extras_pool = ThreadPoolExecutor(16, thread_name_prefix="extras")      # আগে ৩টা ছিল — শো বেশি হলে লাইন ধরত
zx_pool = ThreadPoolExecutor(12, thread_name_prefix="zx")               # ZEE5-র ৪ ধরনের কল একসাথে চালাতে
_extras_last = {}
_extras_busy = set()
extras_stats = {}                      # sid -> {"ts", "promo", "spoiler", "err", "sample"}
ZEE_EXTRA_TYPES = ("promo", "clip", "spoiler", "preview")      # ZEE5 API-র সম্ভাব্য টাইপ (যেটা পায় সেটাই কাজ করে)
_WATCH_RE_T = r"/shows/[^/]+/%s/([^/]+)/(\d{6,})/watch[^\s\"]*"


def classify_extra(*parts):
    t = " ".join(str(p) for p in parts if p).lower()
    if any(w in t for w in SPOILER_WORDS):
        return "spoiler"
    if any(w in t for w in PROMO_WORDS):
        return "promo"
    return None


def _titled_dicts(obj, out, depth=0):
    if depth > 30:
        return
    if isinstance(obj, dict):
        if obj.get("id") and isinstance(obj.get("title") or obj.get("original_title"), str):
            out.append(obj)
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _titled_dicts(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _titled_dicts(v, out, depth + 1)


def _zee_type_page(season_id, t):
    try:
        return zget(API + "/", {"season_id": season_id, "translation": "en", "country": "IN",
                                "type": t, "page": 1, "limit": 50})
    except AccessDenied:
        raise
    except Exception:
        return None


def zee_extras(sid):
    c = season_cache.get(sid)
    if not c:
        return []
    cand = []
    _titled_dicts(c["show"], cand)
    try:
        season_id = c["seasons"][c["use"]]["id"]
    except Exception:
        season_id = None
    if season_id:
        futs = [zx_pool.submit(_zee_type_page, season_id, t) for t in ZEE_EXTRA_TYPES]   # সবগুলো একসাথে
        for f in futs:
            page = f.result()                        # ব্লক হলে AccessDenied এখানেই উঠবে
            if page:
                _titled_dicts(page, cand)
    out = []
    for it in cand:
        sub = " ".join(str(it.get(k) or "") for k in ("asset_subtype", "asset_type", "sub_type", "type"))
        kind = classify_extra(it.get("title"), it.get("original_title"), sub)
        if kind:
            d = dict(it)
            d["kind"] = kind
            out.append(d)
    return out


def sony_extras(sid):
    res = sget(f"1.9/R/ENG/WEB/IN/DL/DETAIL/{sid[3:]}", {"kids_safe": "false", "from": 0, "to": 49})
    out, slug = [], SHOW_SLUGS.get(sid, "")
    real = sid[3:]
    sc = season_cache.get(sid) or {}
    own_ids = {real} | {str(x.get("id")) for x in (sc.get("seasons") or []) if isinstance(x, dict)}
    nm = state["names"].get(sid) or (sc.get("show") or {}).get("title") or ""
    name_n = " ".join(re.sub(r"\(.*?\)", " ", nm).lower().replace("-", " ").split())
    name_n = " ".join(re.findall(r"\w+", name_n))

    def is_ours(o, m):
        """শুধু এই সিরিয়ালেরই প্রোমো/স্পয়লার — SonyLIV-এর হোমপেজ/সাজেশন র‍্যাইলের (খেলা, অন্য শো) নয়।"""
        oid = str(o.get("id"))
        for src in (m, m.get("emfAttributes") if isinstance(m.get("emfAttributes"), dict) else {}):
            for k, v in src.items():
                if isinstance(v, (str, int)) and str(v) in own_ids and str(v) != oid:
                    return True                              # শো/সিজনের আইডি উল্লেখ আছে
        if name_n:
            t = " ".join(re.findall(r"\w+", " ".join(str(m.get(k) or "") for k in ("title", "episodeTitle")).lower()))
            if name_n in t:
                return True                                  # টাইটেলে সিরিয়ালের নাম আছে
        return False

    def walk(o, depth=0):
        if depth > 30:
            return
        if isinstance(o, dict):
            m = o.get("metadata")
            if isinstance(m, dict) and o.get("id"):
                sub = str(m.get("contentSubtype") or m.get("objectSubtype") or "")
                if sub.upper() not in ("EPISODE", "SEASON", "SHOW"):
                    kind = classify_extra(m.get("title"), m.get("episodeTitle"), sub)
                    if kind and is_ours(o, m):
                        d = sony_norm(o, {})
                        d["kind"] = kind
                        d["link"] = sony_episode_link(d, slug)
                        out.append(d)
            for v in o.values():
                if isinstance(v, (dict, list)):
                    walk(v, depth + 1)
        elif isinstance(o, list):
            for v in o:
                walk(v, depth + 1)

    walk(res)
    return out




SN_EXTRA_COUNT = 30
sn_x_det = {}                          # প্রোমো/স্পয়লারের ছবিসহ তথ্য (একবারই আনা হয়)


def sn_extras(sid):
    """SunNXT-র শো-তালিকা থেকে টাইটেলে promo/spoiler/teaser/sneak peek থাকা আইটেম ধরে।"""
    real = sid[3:]
    light = sn_get(real, count=SN_EXTRA_COUNT) or []
    hits = []
    for x in light:
        eid = str(x.get("_id") or "")
        gi = x.get("generalInfo") or {}
        kind = classify_extra(x.get("title"), gi.get("title"), gi.get("displayTitle"))
        if eid and kind:
            hits.append((x, eid, kind))
    if not hits:
        return []
    if any(e not in sn_x_det for _, e, _ in hits):
        try:
            for x in sn_get(real, {"fields": SN_FIELDS}, count=SN_EXTRA_COUNT) or []:
                if x.get("_id"):
                    sn_x_det[str(x["_id"])] = sn_norm(x, real)
            while len(sn_x_det) > 200:
                sn_x_det.pop(next(iter(sn_x_det)))
        except AccessDenied:
            raise
        except Exception as e:
            print(f"[SunNXT এক্সট্রা বিস্তারিত ত্রুটি] {sid}: {e}")
    out = []
    for x, eid, kind in hits:
        d = dict(sn_x_det.get(eid) or sn_norm(x, real))
        d["kind"] = kind
        out.append(d)
    return out


def fetch_extras(sid):
    if is_sun(sid):
        return sn_extras(sid)
    if is_sony(sid):
        return sony_extras(sid)
    return zee_extras(sid)


def check_extras(sid, show):
    items = fetch_extras(sid)
    today = datetime.now(LOCAL_TZ)
    uniq = {}
    for it in items:
        if it.get("id"):
            uniq.setdefault(f"{it['kind']}:{it['id']}", it)
    extras_stats[sid] = {
        "ts": time.time(), "err": "",
        "promo": sum(1 for it in uniq.values() if it["kind"] == "promo"),
        "spoiler": sum(1 for it in uniq.values() if it["kind"] == "spoiler"),
        "sample": [str(it.get("title"))[:40] for it in list(uniq.values())[:2]],
    }
    if not uniq:
        return                                       # কিছু পাওয়া না গেলে বেসলাইন বসাই না (ভুয়া "নতুন" এড়াতে)
    keys = list(uniq)
    with lock:
        first_bf = f"x:{sid}" not in state["backfilled"]
        state["backfilled"][f"x:{sid}"] = 1
    if first_bf:                                     # আগে থেকে থাকা সর্বশেষ প্রোমো/স্পয়লার (প্রতি ধরনে ৩টা) — /latest-এর জন্য, নোটিফিকেশন ছাড়া
        lt0 = state["latest"].get(sid) or {}
        for kd in ("promo", "spoiler"):
            its = sorted((it for it in uniq.values() if it["kind"] == kd), key=lambda it: release_date(it), reverse=True)[:3]
            for it in reversed(its):
                try:
                    if not to_int(it.get("episode_number") or it.get("orderid")) and lt0.get("ep_no"):
                        it = dict(it, episode_number=lt0["ep_no"])
                    backfill_recent(sid, show, lt0.get("season_no") or 1, it, kd)
                except Exception as e:
                    print("[ব্যাকফিল ত্রুটি]", e)
    with lock:
        seen = state["seen_x"].get(sid)
        if seen is None:                             # প্রথমবার: সব রেকর্ড, নোটিফিকেশন নয়
            state["seen_x"][sid] = keys[:3000]
            new = []
        else:
            ss = set(seen)
            fresh = [k for k in keys if k not in ss]
            new = [uniq[k] for k in fresh]
            if fresh:
                state["seen_x"][sid] = (fresh + seen)[:3000]
    mark_dirty()
    sent = 0
    for it in reversed(new):                         # পুরনো -> নতুন
        rd = release_date(it)[:10]
        try:
            if rd and datetime.strptime(rd, "%Y-%m-%d").replace(tzinfo=LOCAL_TZ) < today - timedelta(days=3):
                continue                             # অনেক পুরনো আইটেম হঠাৎ দেখা গেলে নোটিফিকেশন নয়
        except ValueError:
            pass
        if sent >= 6:
            break
        if not rd:
            it = dict(it, release_date=today.strftime("%Y-%m-%d"))
        lt = state["latest"].get(sid) or {}
        if not to_int(it.get("episode_number") or it.get("orderid")) and lt.get("ep_no"):
            it = dict(it, episode_number=lt["ep_no"])        # প্রোমো/স্পয়লারে নম্বর না থাকলে সিরিয়ালের সর্বশেষ এপিসোড নম্বর
        notify_pool.submit(dispatch, sid, show, lt.get("season_no") or 1, [it], it["kind"])
        sent += 1


def _run_extras(sid, show):
    try:
        check_extras(sid, show)
    except AccessDenied:
        pass
    except Exception as e:
        print(f"[এক্সট্রা ত্রুটি] {sid}: {e}")
        extras_stats[sid] = {"ts": time.time(), "err": str(e)[:80], "promo": 0, "spoiler": 0, "sample": []}
    finally:
        with lock:
            _extras_busy.discard(sid)


def maybe_extras(sid, show):
    """প্রোমো/স্পয়লার আলাদা থ্রেডে, EXTRAS_INTERVAL সেকেন্ড পরপর — এপিসোড চেক ধীর হয় না।"""
    now = time.time()
    with lock:
        if sid in _extras_busy or now - _extras_last.get(sid, 0) < EXTRAS_INTERVAL:
            return
        _extras_busy.add(sid)
        _extras_last[sid] = now
    extras_pool.submit(_run_extras, sid, show)


def extras_report():
    lines = ["🧪 <b>প্রোমো / স্পয়লার রিপোর্ট</b>", LINE]
    for p in OTT_ORDER:
        ids = [s for s in grouped_ids() if provider(s) == p]
        if not ids:
            continue
        lines.append(f"\n{OTT_ICON[p]} <b>{PNAME[p]}</b>")
        for sid in ids:
            st = extras_stats.get(sid)
            if not st:
                row = "⏳ এখনো চেক হয়নি"
            elif st.get("err"):
                row = f"⚠️ {escape(st['err'])}"
            else:
                row = f"🎬 {st['promo']}  👀 {st['spoiler']}"
                if st.get("sample"):
                    row += f"  <i>({escape('; '.join(st['sample']))})</i>"
            lines.append(f"• {escape(show_name(sid))}: {row}")
    lines.append("\n💡 সবখানে 🎬 0 👀 0 এলে ওই OTT-র পেজে প্রোমো/স্পয়লার আলাদা API থেকে আসে — আমাকে জানান।")
    return "\n".join(lines)[:4000]


def check_show(sid):
    """রিটার্ন: ok / denied / error"""
    try:
        show, season_no, eps = latest_episodes(sid)
    except AccessDenied as e:
        print(f"[ব্লক] {sid}: {e}")
        return "denied"
    except Exception as e:
        print(f"[ত্রুটি] {sid}: {e}")
        return "error"
    if sid in SHOW_SLUGS:
        maybe_extras(sid, show)
    if not eps or sid not in SHOW_SLUGS:
        return "ok"

    slug = SHOW_SLUGS.get(sid, "")
    eps = sorted(eps, key=sort_key, reverse=True)    # নতুন আগে
    newest = ep_info(show, season_no, eps[0], sid, slug)
    ids = [e["id"] for e in eps if e.get("id")]
    with lock:
        state["names"][sid] = show.get("title") or show.get("original_title") or sid
        state["latest"][sid] = {
            "show": newest["show"], "label": newest["label"], "link": newest["link"],
            "date": newest["date_raw"], "date_s": newest["short_date"],
            "platform": newest["platform"], "images": newest["images"], "ep_title": newest["title"],
            "synopsis": newest.get("synopsis", ""), "syn_scope": newest.get("syn_scope", "episode"),
            "season_no": newest.get("season_no", 0), "ep_no": newest.get("ep_no", 0),
            "info": newest,
        }
        seen = state["seen"].get(sid)
        if seen is None:                              # প্রথমবার: সব আইডি রেকর্ড, নোটিফিকেশন নয়
            state["seen"][sid] = ids[:3000]
            new_eps = []
        else:
            seen_set = set(seen)
            new_eps = [e for e in eps if e.get("id") and e["id"] not in seen_set]
            if new_eps:                               # আগে "দেখা" মার্ক, তারপর পাঠানো — ডুপ্লিকেট হবে না
                new_ids = [e["id"] for e in new_eps]
                state["seen"][sid] = (new_ids + seen)[:3000]
    mark_dirty()

    if new_eps:
        # নিরাপত্তা: হঠাৎ অনেক "নতুন" দেখা গেলে শুধু সবচেয়ে নতুন ৩টার নোটিফিকেশন যাবে
        batch = list(reversed(new_eps[:3]))           # পুরনো -> নতুন
        log_detection(sid, batch)
        notify_pool.submit(dispatch, sid, show, season_no, batch)
    return "ok"


_first = {"res": {}, "lock": threading.Lock()}
_sn_busy = set()
FAST_IV = {"sunnxt": SUNNXT_INTERVAL, "zee5": ZEE5_INTERVAL, "sony": SONY_INTERVAL}   # এই OTT-গুলো শো-ভিত্তিক ফাস্ট লুপে চলে
_PROXY_ENV = {"sony": "SONY_PROXY_URL", "sunnxt": "SUNNXT_PROXY_URL", "zee5": "PROXY_URL"}


def _sn_check(sid):
    """এক শো-র চেক (আলাদা থ্রেডে) — একটা ধীর হলেও বাকিগুলো থামে না। ব্লক হলে ওই OTT-র বিরতি চালু হয়।"""
    p = provider(sid)
    b = blocks[p]
    try:
        r = check_show(sid)
        if r == "denied":
            if time.time() >= b["until"]:
                b["until"] = time.time() + b["wait"]
                if not b["alerted"]:
                    b["alerted"] = True
                    send_text(OWNER_ID, f"⚠️ {PNAME[p]} অ্যাক্সেস ব্লক।\n{b['wait']} সেকেন্ড বিরতি দিয়ে আবার চেষ্টা হবে।\n"
                                        f"💡 ইন্ডিয়ান IP/প্রক্সি ({_PROXY_ENV[p]}) থেকে চালালে ভালো হয়।")
                b["wait"] = min(int(b["wait"] * 1.5) + 5, 120)
        elif r == "ok":
            _unblock(p, b)
    except Exception as e:
        print(f"[{PNAME[p]} চেক ত্রুটি] {sid}: {e}")
    finally:
        with lock:
            _sn_busy.discard(sid)


def provider_checker(p, n_providers):
    """প্রতিটা OTT-র নিজস্ব লুপ — একটা ধীর বা ব্লক হলেও বাকিগুলো থামে না, তাই নতুন এপিসোড সাথে সাথে ধরা পড়ে।"""
    first_cycle = True
    while True:
        t0 = time.time()
        b = blocks[p]
        ids = [] if ott_disabled(p) else [x for x in list(SHOW_SLUGS) if provider(x) == p and not show_disabled(x)]
        if t0 < b["until"]:                            # ব্লকের বিরতি চলছে
            time.sleep(min(30, max(2, b["until"] - t0)))
            continue
        if not ids:
            if first_cycle:
                first_cycle = False
                with _first["lock"]:
                    _first["res"][p] = []
            time.sleep(2)
            continue

        if p in FAST_IV and not first_cycle:
            for sid in ids:                            # অপেক্ষা না করে সব শো একসাথে ছেড়ে দিই
                with lock:
                    if sid in _sn_busy:
                        continue                       # আগের চেক এখনো চলছে — জমা করি না
                    _sn_busy.add(sid)
                check_pool.submit(_sn_check, sid)
            time.sleep(max(0.3, FAST_IV[p] - (time.time() - t0)) + random.uniform(0, 0.15))
            continue

        rs = list(check_pool.map(check_show, ids))
        if "denied" in rs:
            b["until"] = time.time() + b["wait"]
            if not b["alerted"]:
                b["alerted"] = True
                env = {"sony": "SONY_PROXY_URL", "sunnxt": "SUNNXT_PROXY_URL"}.get(p, "PROXY_URL")
                send_text(OWNER_ID, f"⚠️ {PNAME[p]} অ্যাক্সেস ব্লক (HTTP 403)।\n"
                                    f"{b['wait']} সেকেন্ড বিরতি দিয়ে আবার চেষ্টা হবে।\n"
                                    f"💡 ইন্ডিয়ান IP/প্রক্সি ({env}) থেকে চালালে ভালো হয়।")
            b["wait"] = min(int(b["wait"] * 1.5) + 5, 120)
            print(f"[ব্লক] {PNAME[p]}: {int(b['until'] - time.time())} সেকেন্ড বিরতি")
        elif "ok" in rs:
            _unblock(p, b)

        runtime["last_check"] = time.time()
        runtime["cycle"] = max(runtime["cycle"] * 0.7, time.time() - t0) if not first_cycle else time.time() - t0

        if first_cycle:
            first_cycle = False
            with _first["lock"]:
                _first["res"][p] = rs
                done = len(_first["res"]) >= n_providers
                snap = dict(_first["res"]) if done else None
            if done:
                lines = []
                for pp in OTT_ORDER:
                    r = snap.get(pp) or []
                    ok = sum(1 for x in r if x == "ok")
                    if r:
                        lines.append(f"• {PNAME[pp]}: {ok}/{len(r)} চেক হয়েছে" + ("" if ok == len(r) else " ⚠️"))
                send_text(OWNER_ID,
                          f"✅ <b>বট চালু হয়েছে!</b>\n{LINE}\n"
                          f"🎬 মোট {len(SHOW_SLUGS)}টি সিরিয়াল\n" + "\n".join(lines) + "\n"
                          f"⏱ প্রতি {CHECK_INTERVAL} সেকেন্ডে চেক হবে (প্রতিটা OTT আলাদা লুপে)",
                          main_menu(OWNER_ID))
        iv = FAST_IV.get(p, CHECK_INTERVAL)
        time.sleep(max(0.5, iv - (time.time() - t0)) + random.uniform(0, 0.3))


def checker():
    for p in OTT_ORDER:
        threading.Thread(target=provider_checker, args=(p, len(OTT_ORDER)), daemon=True,
                         name=f"chk-{p}").start()
    while True:                                       # মূল থ্রেড চালু রাখে (Ctrl+C এখানেই ধরা পড়ে)
        time.sleep(1)



# ---------------------------------------------------------------- 🆕 নতুন মুভি / ওয়েব সিরিজ / কার্টুন (ক্যাটালগ ওয়াচার)
# প্রতিটা OTT-র "নতুন যোগ হওয়া" তালিকা নিয়মিত দেখে। প্রথম রাউন্ডে শুধু রেকর্ড (নোটিফিকেশন নয়), এরপর নতুন কিছু এলেই নোটিফিকেশন।
# ⚠️ এন্ডপয়েন্টগুলো OTT-র অফিসিয়াল নয় — বদলে গেলে /catalog রিপোর্টে দেখা যাবে, ENV দিয়ে ঠিক করা যাবে।
def _env_on(name, default="true"):
    return os.getenv(name, default).strip().lower() not in ("false", "0", "no", "off", "")


CATALOG_ON = _env_on("CATALOG_ON")
CATALOG_INTERVAL = float(os.getenv("CATALOG_INTERVAL", "2"))       # সেকেন্ড — প্রতিটা OTT আলাদা লুপে
CATALOG_MAX_AGE_DAYS = int(os.getenv("CATALOG_MAX_AGE_DAYS", "45"))     # এর চেয়ে পুরনো রিলিজ ডেট হলে নোটিফিকেশন নয়
CATALOG_MAX_NOTIFY = 4                                                    # এক রাউন্ডে একটা সোর্স থেকে সর্বোচ্চ
# (নাম, বাটনের লেখা, ২-অক্ষর কোড, ৩-অক্ষর কোড) — সেটিংসের "ভাষা ফিল্টার" পেজ থেকে চালু/বন্ধ
CAT_LANG_OPTIONS = [
    ("bengali", "Bengali (বাংলা)", "bn", "ben"), ("hindi", "Hindi (हिन्दी)", "hi", "hin"), ("english", "English", "en", "eng"),
    ("tamil", "Tamil (தமிழ்)", "ta", "tam"), ("telugu", "Telugu (తెలుగు)", "te", "tel"),
    ("malayalam", "Malayalam (മലയാളം)", "ml", "mal"), ("kannada", "Kannada (ಕನ್ನಡ)", "kn", "kan"),
    ("marathi", "Marathi (मराठी)", "mr", "mar"), ("gujarati", "Gujarati (ગુજરાતી)", "gu", "guj"),
    ("punjabi", "Punjabi (ਪੰਜਾਬੀ)", "pa", "pun"), ("odia", "Odia (ଓଡ଼ିଆ)", "or", "ori"), ("urdu", "Urdu (اردو)", "ur", "urd"),
]
CAT_LANG_DEFAULT = ["bengali", "hindi", "english"]


def cat_langs():
    return cfg_get("cat_langs", CAT_LANG_DEFAULT)


cat_stats = {}                                   # "zee5:movie" -> {ts, count, new, err, ep, sample}
cat_pool = ThreadPoolExecutor(6, thread_name_prefix="cat")
_ZID_RE = re.compile(r"^0-\d+-[0-9a-zA-Z_-]+$")


def _walk_dicts(o, out, depth=0):
    if depth > 14:
        return
    if isinstance(o, dict):
        out.append(o)
        for v in o.values():
            if isinstance(v, (dict, list)):
                _walk_dicts(v, out, depth + 1)
    elif isinstance(o, list):
        for v in o:
            _walk_dicts(v, out, depth + 1)


def _lang_list(v):
    if v is None:
        return []
    if not isinstance(v, list):
        v = [v]
    out = []
    for x in v:
        if isinstance(x, dict):
            x = first_nonempty(x, "name", "language", "code", "id")
        if isinstance(x, str) and x.strip():
            out.append(x.strip())
    return out


def _cat_lang_ok(kind, langs):
    on = set(cat_langs())
    allowed = set()
    for name, _label, c2, c3 in CAT_LANG_OPTIONS:
        if name in on:
            allowed |= {name, c2, c3}
    if not langs:
        return True                               # ভাষা না জানা থাকলে বাদ দিই না (রিকোয়েস্টেই ভাষা ফিল্টার করা থাকে)
    for l in langs:
        if any(t in allowed for t in re.split(r"[^a-z]+", l.lower()) if t):
            return True
    return False


def _cat_too_old(date_s):
    d = (date_s or "")[:10]
    try:
        dt = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=LOCAL_TZ)
    except ValueError:
        return False
    return (datetime.now(LOCAL_TZ) - dt).days > CATALOG_MAX_AGE_DAYS


# ---- ZEE5
def _zee_cat_candidates(kind):
    codes = ",".join(c2 for n, _l, c2, _c3 in CAT_LANG_OPTIONS if n in cat_langs()) or "bn"
    p = {"page": 1, "limit": 25, "languages": codes, "sort_by_field": "release_date",
         "sort_order": "DESC", "country": "IN", "translation": "en"}
    base = "https://catalogapi.zee5.com/v1"
    c = []
    env = os.getenv(f"ZEE5_CATALOG_URL_{kind.upper()}", "").strip()
    if env:
        c.append((env, None))
    if kind == "movie":
        c.append((f"{base}/movie", {**p, "asset_subtype": "movie"}))
    elif kind == "webseries":
        c += [(f"{base}/original", p), (f"{base}/tvshow", {**p, "asset_subtype": "original"})]
    else:
        q = {**p, "genres": "Kids"}
        c += [(f"{base}/tvshow", q), (f"{base}/movie", {**q, "asset_subtype": "movie"})]
    return c


def _zee_cat_link(d, zid, title, kind):
    u = find_url(d)
    if u:
        return u
    path = first_nonempty(d, "web_url", "weburl", "slug")
    if isinstance(path, str) and "/details/" in path:
        return urljoin("https://www.zee5.com/", path.lstrip("/"))
    sec = ("videos" if _is_trailer(title) else
           "movies" if zid.startswith("0-0-") else
           "web-series" if kind == "webseries" else
           "kids/kids-shows" if kind == "cartoon" else "tv-shows")
    return f"https://www.zee5.com/{sec}/details/{slugify(title) or 'watch'}/{zid}"


def zee_cat_items(kind):
    items, used, errs = [], [], []
    for url, params in _zee_cat_candidates(kind):
        try:
            j = zget(url, params)
        except AccessDenied:
            raise
        except Exception as e:
            errs.append(f"{url.rsplit('/', 1)[-1][:20]}: {str(e)[:50]}")
            continue
        if not j:
            errs.append(f"{url.rsplit('/', 1)[-1][:20]}: খালি")
            continue
        ds = []
        _walk_dicts(j, ds)
        got = 0
        for d in ds:
            zid = str(d.get("id") or "")
            title = d.get("title") or d.get("original_title") or ""
            if not title or not _ZID_RE.match(zid):
                continue
            trailer = _is_trailer(title, d.get("asset_subtype") or d.get("asset_type") or "")
            if not trailer:
                if kind == "movie" and not zid.startswith("0-0-"):
                    continue
                if kind == "webseries" and not zid.startswith("0-6-"):
                    continue
                if zid.startswith(("0-1-", "0-2-")):
                    continue                              # এপিসোড/সিজন নয়
            img = find_image(d) or ""
            items.append({"id": zid, "title": title, "release_date": release_date(d), "image_url": img,
                          "kind": "trailer" if trailer else kind,
                          "audio_languages": _lang_list(d.get("audio_languages") or d.get("languages") or d.get("language")),
                          "link": _zee_cat_link(d, zid, title, kind),
                          "synopsis": find_synopsis(d, title), "duration": d.get("duration")})
            got += 1
        if got:
            used.append(url.rsplit("/", 1)[-1])
            if kind != "cartoon":
                break
    if not items and errs:
        raise RuntimeError("; ".join(errs)[:160])
    return items, ",".join(used)


# ---- SonyLIV (এন্ডপয়েন্ট অনুমানভিত্তিক — ENV দিয়ে বদলানো যায়: SONY_CATALOG_PATH_MOVIE ইত্যাদি, যেমন "1.9/R/ENG/WEB/IN/DL/DETAIL/XXXX?from=0&to=49")
_SONY_SUBTYPES = {"movie": {"MOVIE", "MOVIES", "FILM"},
                  "webseries": {"SHOW", "SHOWS", "SERIES", "TVSHOW", "ORIGINAL", "WEB_SERIES"},
                  "cartoon": {"SHOW", "SHOWS", "SERIES", "MOVIE", "MOVIES", "KIDS"}}


def _sony_cat_candidates(kind):
    c = []
    env = os.getenv(f"SONY_CATALOG_PATH_{kind.upper()}", "").strip()
    if env:
        u = urlparse("x://h/" + env.lstrip("/"))
        c.append((u.path.lstrip("/"), dict(parse_qsl(u.query)) or {"from": 0, "to": 49}))
    for pid in {"movie": ("MOVIES",), "webseries": ("ORIGINALS", "SHOWS"), "cartoon": ("KIDS",)}[kind]:
        c.append((f"1.9/R/ENG/WEB/IN/DL/DETAIL/{pid}", {"kids_safe": "false", "from": 0, "to": 49}))
    return c


def sony_cat_items(kind):
    items, used, errs = [], [], []
    for path, params in _sony_cat_candidates(kind):
        try:
            res = sget(path, params)
        except AccessDenied:
            raise
        except Exception as e:
            errs.append(f"{path.rsplit('/', 1)[-1][:18]}: {str(e)[:50]}")
            continue
        if not res:
            errs.append(f"{path.rsplit('/', 1)[-1][:18]}: খালি")
            continue
        ds = []
        _walk_dicts(res, ds)
        got = 0
        for d in ds:
            m = d.get("metadata")
            if not isinstance(m, dict) or not to_int(d.get("id")):
                continue
            sub = str(m.get("contentSubtype") or m.get("objectSubtype") or "").upper()
            title = m.get("title") or m.get("originalTitle") or ""
            trailer = _is_trailer(title, sub)
            if not title or not (trailer or sub in _SONY_SUBTYPES[kind]):
                continue
            slug = slugify(title)
            lang = m.get("language") or m.get("audioLanguage")
            link = (f"https://www.sonyliv.com/videos/{slug}-{d['id']}" if trailer else
                    f"https://www.sonyliv.com/movies/{slug}-{d['id']}" if sub in ("MOVIE", "MOVIES", "FILM")
                    else f"https://www.sonyliv.com/shows/{slug}-{d['id']}")
            items.append({"id": str(d["id"]), "title": title, "release_date": sony_date(m),
                          "kind": "trailer" if trailer else kind,
                          "image_url": sony_image(d) or "", "image_alts": sony_images(d)[:4],
                          "audio_languages": _lang_list(lang), "link": link,
                          "synopsis": find_synopsis(d, title), "duration": m.get("duration")})
            got += 1
        if got:
            used.append(path.rsplit("/", 1)[-1])
            if kind != "cartoon":
                break
    if not items and errs:
        raise RuntimeError("; ".join(errs)[:160])
    return items, ",".join(used)


# ---- SunNXT (এন্ডপয়েন্ট অনুমানভিত্তিক — ENV: SUNNXT_CATALOG_PARAMS_MOVIE="type=movie&language=bengali" ইত্যাদি)
def _sun_cat_candidates(kind):
    base = {"orderBy": "releaseDate", "orderMode": "-1", "startIndex": 1, "count": 30, "language": "bengali"}
    env = os.getenv(f"SUNNXT_CATALOG_PARAMS_{kind.upper()}", "").strip()
    if env:
        return [{**base, **dict(parse_qsl(env))}]
    if kind == "movie":
        return [{**base, "type": "movie"}]
    if kind == "webseries":
        return [{**base, "type": "tvseries", "genre": "webseries"}, {**base, "type": "tvseries", "contentType": "webseries"}]
    return [{**base, "type": "tvseries", "genre": "kids"}, {**base, "type": "movie", "genre": "kids"}]


def sun_cat_items(kind):
    items, errs = [], []
    wanted = [n for n, _l, _a, _b in CAT_LANG_OPTIONS if n in cat_langs()] or ["bengali"]
    for params in [{**q, "language": n} for q in _sun_cat_candidates(kind) for n in wanted]:
        try:
            r = snsession().get(f"{SUNNXT_API}/", params=params, timeout=(4, 8))
            if r.status_code in (401, 403, 429):
                raise AccessDenied(f"SunNXT HTTP {r.status_code}")
            j = r.json()
        except AccessDenied:
            raise
        except Exception as e:
            errs.append(str(e)[:60])
            continue
        res = j.get("results") if isinstance(j, dict) and j.get("code") == 200 else None
        if not res:
            errs.append(f"code={j.get('code') if isinstance(j, dict) else '?'} খালি")
            continue
        for it in res:
            if not isinstance(it, dict):
                continue
            gi = it.get("generalInfo") or {}
            c = it.get("content") or {}
            eid = str(it.get("_id") or gi.get("_id") or "")
            title = it.get("title") or gi.get("title") or gi.get("displayTitle") or ""
            if not eid or not title:
                continue
            d = sn_norm(it, eid)
            items.append({"id": eid, "title": title, "release_date": sn_date(it),
                          "kind": "trailer" if _is_trailer(title, c.get("contentType") or "") else kind,
                          "image_url": d.get("image_url") or "", "image_alts": d.get("image_alts") or [],
                          "audio_languages": _lang_list(c.get("language")),
                          "link": f"{SUNNXT_WEB}/{slugify(title) or 'watch'}/detail/{eid}/0",
                          "synopsis": d.get("synopsis") or "", "duration": c.get("duration") or gi.get("duration")})
    if items:
        return items, "vods"
    if errs:
        raise RuntimeError("; ".join(errs)[:160])
    return items, ""


CAT_SOURCES = [(p, k) for p in ("zee5", "sony", "sunnxt") for k in CATALOG_CONTENT]
_CAT_FETCH = {"zee5": zee_cat_items, "sony": sony_cat_items, "sunnxt": sun_cat_items}


def _cat_sid(p, iid):
    return {"zee5": iid, "sony": f"sl-{iid}", "sunnxt": f"sn-{iid}"}[p]


def _enrich(p, it):
    """তালিকায় থাম্বনেইল/সময়কাল না থাকলে আলাদা করে আনার চেষ্টা (ব্যর্থ হলে আগের মতোই যাবে)।"""
    if p == "zee5" and not (it.get("image_url") and it.get("duration")):
        try:
            d = zget(f"https://gwapi.zee5.com/content/details/{it['id']}", {"translation": "en", "country": "IN"}) or {}
            it["duration"] = it.get("duration") or d.get("duration")
            it["image_url"] = it.get("image_url") or find_image(d) or ""
        except Exception as e:
            print("[বিস্তারিত আনা ত্রুটি]", e)
    if not it.get("image_url") and it.get("link"):
        try:
            r = requests.get(it["link"], headers={"User-Agent": "Mozilla/5.0"}, timeout=(4, 8),
                             proxies=PROXIES)
            m = re.search(r'property="og:image"\s+content="(https?://[^"]+)"', r.text)
            if m:
                it["image_url"] = m.group(1)
        except Exception as e:
            print("[থাম্বনেইল আনা ত্রুটি]", e)


def catalog_notify(p, kind, it):
    _enrich(p, it)
    sid = _cat_sid(p, it["id"])
    show = {"title": it["title"], "image_url": it.get("image_url", "")}
    ep = {k: it[k] for k in ("id", "title", "release_date", "image_url", "image_alts", "audio_languages",
                             "link", "synopsis", "duration") if it.get(k)}
    ep["episode_number"] = 0
    notify_all(sid, show, 0, ep, kind)
    print(f"[ক্যাটালগ:{kind}] {PNAME[p]} - {it['title']}")


CATALOG_BACKFILL = 8                                       # প্রতি সোর্সে আগে থেকে থাকা সর্বশেষ কতটা /latest-এ তুলবে


def catalog_backfill(p, kind, it):
    sid = _cat_sid(p, it["id"])
    show = {"title": it["title"], "image_url": it.get("image_url", "")}
    ep = {k: it[k] for k in ("id", "title", "release_date", "image_url", "image_alts", "audio_languages",
                             "link", "synopsis", "duration") if it.get(k)}
    ep["episode_number"] = 0
    backfill_recent(sid, show, 0, ep, kind)


def catalog_poll(p, kind, force=False):
    key = f"{p}:{kind}"
    st = cat_stats.setdefault(key, {})
    if ott_disabled(p) or p in cfg_get("cat_off", []):
        st.update(ts=time.time(), err="বন্ধ (সেটিংস)")
        return
    if not force and time.time() < st.get("until", 0):
        return                                             # ব্লকের বিরতি চলছে
    try:
        items, ep_used = _CAT_FETCH[p](kind)
    except AccessDenied as e:
        st.update(ts=time.time(), err=f"ব্লক: {e}"[:90], until=time.time() + 60)
        return
    except Exception as e:
        st.update(ts=time.time(), err=str(e)[:110])
        return
    seen_d = {}
    uniq = []
    for it in items:
        if it["id"] not in seen_d:
            seen_d[it["id"]] = 1
            uniq.append(it)
    uniq = [it for it in uniq if _cat_lang_ok(kind, it.get("audio_languages") or [])]
    ids = [it["id"] for it in uniq]
    with lock:
        first_bf = bool(uniq) and f"c:{key}" not in state["backfilled"]
        if first_bf:
            state["backfilled"][f"c:{key}"] = 1
    if first_bf:                                           # আগে থেকে থাকা সর্বশেষগুলো /latest-এর জন্য (নোটিফিকেশন নয়)
        top = sorted(uniq, key=lambda it: it.get("release_date") or "", reverse=True)[:CATALOG_BACKFILL]
        for it in reversed(top):
            try:
                catalog_backfill(p, it.get("kind") or kind, it)
            except Exception as e:
                print("[ক্যাটালগ ব্যাকফিল ত্রুটি]", e)
    with lock:
        seen = state["seen_cat"].get(key)
        if seen is None:                                   # প্রথমবার: শুধু রেকর্ড
            state["seen_cat"][key] = ids[:600]
            new = []
        else:
            sset = set(seen)
            new = [it for it in uniq if it["id"] not in sset]
            if new:
                state["seen_cat"][key] = ([it["id"] for it in new] + seen)[:600]
    st.update(ts=time.time(), count=len(uniq), new=len(new), err="", ep=ep_used,
              sample=[it["title"] for it in uniq[:3]], baseline=seen is None)
    if not new:
        return
    mark_dirty()
    fresh = [it for it in new if not _cat_too_old(it.get("release_date"))]
    for it in reversed(fresh[:CATALOG_MAX_NOTIFY]):         # পুরনো -> নতুন
        try:
            catalog_notify(p, it.get("kind") or kind, it)
        except Exception as e:
            print("[ক্যাটালগ নোটিফাই ত্রুটি]", e)


_cat_last = {"t": 0.0}


def catalog_cycle(force=False):
    if not force and time.time() - _cat_last["t"] < 1:
        return
    _cat_last["t"] = time.time()
    list(cat_pool.map(lambda pk: catalog_poll(pk[0], pk[1], force), CAT_SOURCES))


def catalog_loop(p):
    """প্রতিটা OTT-র নিজস্ব লুপ — একটা ধীর বা ব্লক হলেও বাকিগুলো থামে না, তাই নতুন কিছু এলেই ধরা পড়ে।"""
    time.sleep(10)
    while True:
        t0 = time.time()
        try:
            list(cat_pool.map(lambda k: catalog_poll(p, k), CATALOG_CONTENT))
        except Exception as e:
            print(f"[ক্যাটালগ লুপ ত্রুটি:{p}]", e)
        time.sleep(max(0.5, CATALOG_INTERVAL - (time.time() - t0)) + random.uniform(0, 0.3))


# ---------------------------------------------------------------- 📺 নতুন সিরিয়াল নিজে খুঁজে ট্র্যাকিংয়ে যোগ
AUTO_SERIAL = _env_on("AUTO_SERIAL")
AUTO_SERIAL_INTERVAL = float(os.getenv("AUTO_SERIAL_INTERVAL", "60"))   # সেকেন্ড
AUTO_SERIAL_MAX = int(os.getenv("AUTO_SERIAL_MAX", "200"))               # মোট সর্বোচ্চ কয়টা সিরিয়াল ট্র্যাক হবে
AUTO_SERIAL_PER_ROUND = 10
AUTO_SERIAL_PAGES = int(os.getenv("AUTO_SERIAL_PAGES", "5"))           # প্রতি ভাষায় সর্বোচ্চ কয় পাতা
serial_failed = {}                        # যোগ না হওয়া লিংক -> কখন চেষ্টা হয়েছিল (১ ঘণ্টা পরে আবার)


def _serial_page(p, n, c2, page):
    """এক OTT + এক ভাষার একটা পাতার সিরিয়াল: [লিংক, ...]"""
    out = []
    if p == "zee5":
        if True:
            j = zget("https://catalogapi.zee5.com/v1/tvshow",
                     {"page": page, "limit": 50, "languages": c2, "asset_subtype": "tvshow", "country": "IN",
                      "sort_by_field": "release_date", "sort_order": "DESC", "translation": "en"})
            ds = []
            _walk_dicts(j or {}, ds)
            for d in ds:
                zid = str(d.get("id") or "")
                title = d.get("title") or d.get("original_title") or ""
                got = _lang_list(d.get("audio_languages") or d.get("languages"))
                if title and zid.startswith("0-6-") and _cat_lang_ok("serial", got):
                    out.append(_zee_cat_link(d, zid, title, "serial"))
    elif p == "sony":
        res = sget("1.9/R/ENG/WEB/IN/DL/DETAIL/SHOWS", {"kids_safe": "false", "from": (page - 1) * 50, "to": page * 50 - 1})
        ds = []
        _walk_dicts(res or {}, ds)
        for d in ds:
            m = d.get("metadata")
            if not isinstance(m, dict) or not to_int(d.get("id")):
                continue
            title = m.get("title") or ""
            sub = str(m.get("contentSubtype") or m.get("objectSubtype") or "").upper()
            got = _lang_list(m.get("language") or m.get("audioLanguage"))
            if title and sub in _SONY_SUBTYPES["webseries"] and _cat_lang_ok("serial", got):
                out.append(f"https://www.sonyliv.com/shows/{slugify(title)}-{d['id']}")
    else:
        if True:
            r = snsession().get(f"{SUNNXT_API}/", timeout=(4, 8), params={
                "type": "tvseries", "language": n, "orderBy": "releaseDate", "orderMode": "-1",
                "startIndex": page, "count": 30})
            j = r.json()
            for it in (j.get("results") or []) if isinstance(j, dict) else []:
                gi = it.get("generalInfo") or {}
                eid = str(it.get("_id") or gi.get("_id") or "")
                title = it.get("title") or gi.get("title") or ""
                if eid and title:
                    out.append(f"{SUNNXT_WEB}/{slugify(title) or 'watch'}/detail/{eid}/0")
    return list(dict.fromkeys(out))


def _serial_links(p):
    """ভাষা ফিল্টার অনুযায়ী কয়েক পাতার তালিকা। নতুন কিছু না এলে পরের পাতায় যায় না।"""
    langs = [(n, c2) for n, _l, c2, _c3 in CAT_LANG_OPTIONS if n in cat_langs()]
    if p == "sony":
        langs = langs[:1]                      # SonyLIV-এর তালিকা সব ভাষার একসাথে
    out = {}
    for n, c2 in langs:
        for page in range(1, AUTO_SERIAL_PAGES + 1):
            try:
                got = _serial_page(p, n, c2, page)
            except Exception as e:
                print(f"[সিরিয়াল খোঁজা:{p}:{n}:পাতা {page}]", e)
                break
            new = [x for x in got if x not in out]
            if not new:
                break
            out.update(dict.fromkeys(new))
    return list(out)


def api_test():
    """SonyLIV ও SunNXT তালিকার আসল উত্তর (HTTP কোড + শুরুর অংশ)।"""
    out = []

    def show(name, fn):
        try:
            r = fn()
            out.append(f"{name}: HTTP {r.status_code} | {r.headers.get('content-type', '')[:30]} | {r.text[:250]}")
        except Exception as e:
            out.append(f"{name}: ত্রুটি {str(e)[:150]}")

    for pid in ("SHOWS", "MOVIES"):
        show(f"Sony {pid}", lambda: ssession().get(
            f"{SONY_API}/1.9/R/ENG/WEB/IN/DL/DETAIL/{pid}", params={"from": 0, "to": 9},
            headers={"security_token": sony_token()}, timeout=(4, 10)))
    show("SunNXT list", lambda: snsession().get(
        f"{SUNNXT_API}/", params={"type": "tvseries", "language": "bengali", "startIndex": 1, "count": 3},
        timeout=(4, 10)))
    return "\n\n".join(out)[:3500]


def serial_allowed():
    return bool(cfg_get("auto_serial", False))        # অ্যাডমিন অনুমতি না দিলে বন্ধ


def serial_discover():
    if not serial_allowed():
        return
    for p in ("zee5", "sony", "sunnxt"):
        if ott_disabled(p) or p in cfg_get("cat_off", []):
            continue
        try:
            links = _serial_links(p)
        except Exception as e:
            print(f"[সিরিয়াল খোঁজা:{p}]", e)
            continue
        print(f"[সিরিয়াল খোঁজা:{p}] তালিকায় {len(links)}টি")
        room = min(AUTO_SERIAL_PER_ROUND, AUTO_SERIAL_MAX - len(SHOW_SLUGS))
        with lock:
            removed = set(state["removed"])
        fresh = []
        for link in links:
            sid = show_id_from(link)
            if (sid and sid not in SHOW_SLUGS and sid not in removed
                    and time.time() - serial_failed.get(link, 0) > 3600):
                fresh.append(link)
        if room <= 0 or not fresh:
            continue
        added = []
        for link in fresh[:room]:
            add_shows(link)
            sid = show_id_from(link)
            if sid in SHOW_SLUGS:
                added.append(show_name(sid))
            else:
                serial_failed[link] = time.time()
        if added:
            msg = (f"{OTT_ICON[p]} <b>{PNAME[p]} — নতুন সিরিয়াল যোগ হলো</b>\n"
                   + "\n".join(f"✅ {escape(n)}" for n in added)
                   + f"\n\n📡 মোট ট্র্যাক হচ্ছে: <b>{len(SHOW_SLUGS)}</b>টি")
            for uid in ADMIN_IDS:
                send_text(uid, msg)


def serial_loop():
    time.sleep(30)
    while True:
        try:
            serial_discover()
        except Exception as e:
            print("[সিরিয়াল লুপ ত্রুটি]", e)
        time.sleep(AUTO_SERIAL_INTERVAL)


def catalog_report():
    names = {"movie": "🎬 মুভি", "webseries": "🕸 ওয়েব সিরিজ", "cartoon": "🧸 কার্টুন"}
    lines = ["🆕 <b>নতুন কনটেন্ট ওয়াচার</b>", LINE,
             "🌐 ভাষা: " + ", ".join(l for n, l, _a, _b in CAT_LANG_OPTIONS if n in cat_langs())]
    if not CATALOG_ON:
        return "\n".join(lines) + "\n🔴 বন্ধ আছে (ENV: CATALOG_ON=true করুন)"
    for p in ("zee5", "sony", "sunnxt"):
        lines.append(f"\n{OTT_ICON[p]} <b>{PNAME[p]}</b>")
        for k in CATALOG_CONTENT:
            st = cat_stats.get(f"{p}:{k}")
            if not st:
                row = "⏳ এখনো চেক হয়নি"
            elif st.get("err"):
                row = f"⚠️ {escape(st['err'])}"
            else:
                row = f"✅ {st.get('count', 0)}টি দেখা • নতুন {st.get('new', 0)}"
                if st.get("baseline"):
                    row += " (প্রথম রেকর্ড)"
                if st.get("sample"):
                    row += f"\n   <i>{escape('; '.join(st['sample'])[:90])}</i>"
            lines.append(f"• {names[k]}: {row}")
    lines.append("\n💡 ⚠️ এলে ওই OTT-র এন্ডপয়েন্ট কাজ করছে না — এই রিপোর্টটা আমাকে পাঠান, ঠিক করে দেব।")
    return "\n".join(lines)[:4000]


# ---------------------------------------------------------------- 💾 ব্যাকআপ (বটের ভেতরেই • টাইটেল অনুযায়ী • অ্যাডমিন প্যানেল থেকে এডিট)
BK_HOURS = (1, 3, 6, 12, 24)          # অটো ব্যাকআপ কত ঘণ্টা পরপর (বাটনে বাছা যায়)
BK_KEEPS = (5, 10, 20, 30, 50)        # কয়টা ব্যাকআপ রাখবে
bk_wait = {}                          # chat_id -> "def" (ডিফল্ট টাইটেল বদল) | "now" (নাম দিয়ে ব্যাকআপ)
bk_file_wait = {}                     # chat_id -> আপলোড করা ফাইল (রিস্টোরের অপেক্ষায়)
backup_lock = threading.Lock()


def bk_cfg():
    with lock:
        c = state.setdefault("backup", {})
        c.setdefault("on", True)
        c.setdefault("hours", 6)
        c.setdefault("keep", 20)
        c.setdefault("title", "OTT Backup")
        c.setdefault("last", 0)
        c.setdefault("hist", [])
        return c


def bk_dt(ts):
    return datetime.fromtimestamp(ts, LOCAL_TZ).strftime("%d %b, %I:%M %p")


def bk_caption(title, ts, n_shows, n_users, size, auto):
    return (f"💾 <b>{escape(title)}</b>\n{LINE}\n"
            f"🕒 {bk_dt(ts)}\n"
            f"🎬 {n_shows}টি সিরিয়াল • 👥 {n_users} জন • 📦 {max(1, size // 1024)} KB\n"
            f"{'🔁 অটো' if auto else '👤 ম্যানুয়াল'} ব্যাকআপ")


def tg_send_document(chat_id, data, filename, caption, markup=None):
    try:
        form = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
        if markup:
            form["reply_markup"] = json.dumps(markup)
        r = tg_http.post(f"{BASE}/sendDocument", data=form,
                         files={"document": (filename, data, "application/json")}, timeout=90)
        return r.json()
    except Exception as e:
        print("[ব্যাকআপ ফাইল পাঠানো ত্রুটি]", e)
        return {}


def download_tg_file(file_id):
    j = tg("getFile", file_id=file_id)
    path = (j.get("result") or {}).get("file_path")
    if not path:
        return None
    try:
        r = tg_http.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{path}", timeout=60)
        return r.content if r.ok else None
    except Exception as e:
        print("[ব্যাকআপ ডাউনলোড ত্রুটি]", e)
        return None


def parse_backup(raw):
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("seen"), dict) or not isinstance(data.get("subs"), dict):
        return None
    return data


def do_backup(title=None, auto=False):
    """state.json ফাইলটা অ্যাডমিনের চ্যাটে (বটেই) টাইটেলসহ পাঠায়, পিন করে, পুরনো বাড়তিগুলো মোছে।"""
    if not backup_lock.acquire(blocking=False):
        return False, "আরেকটা ব্যাকআপ চলছে, একটু পরে চেষ্টা করুন"
    try:
        c = bk_cfg()
        title = re.sub(r"\s+", " ", (title or c["title"])).strip()[:40] or "OTT Backup"
        with lock:
            data = json.dumps(state, ensure_ascii=False).encode("utf-8")
            n_shows, n_users = len(SHOW_SLUGS), len(state["subs"])
        now = time.time()
        stamp = datetime.fromtimestamp(now, LOCAL_TZ).strftime("%Y%m%d_%H%M")
        base = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")[:30] or "backup"
        with owner_send_lock:
            j = tg_send_document(OWNER_ID, data, f"{base}_{stamp}.json",
                                 bk_caption(title, now, n_shows, n_users, len(data), auto))
            if not j.get("ok"):
                return False, j.get("description") or "ফাইল পাঠানো যায়নি (অ্যাডমিন আগে বটে /start দিয়েছেন তো?)"
            res = j["result"]
            mid, fid = res["message_id"], res["document"]["file_id"]
            pin = tg("pinChatMessage", chat_id=OWNER_ID, message_id=mid, disable_notification=True)   # সর্বশেষটা পিন
            if pin.get("ok"):                       # "pinned a file" লেখাটা ঠিক ফাইলের পরের আইডি — মুছে দিই
                tg("deleteMessage", chat_id=OWNER_ID, message_id=mid + 1)
        with lock:
            c["hist"].insert(0, {"mid": mid, "fid": fid, "title": title, "t": now, "size": len(data),
                                 "shows": n_shows, "auto": auto})
            old = c["hist"][c["keep"]:]
            c["hist"] = c["hist"][:c["keep"]]
            c["last"] = now
        mark_dirty()
        for e in old:
            tg("deleteMessage", chat_id=OWNER_ID, message_id=e["mid"])
        return True, title
    except Exception as e:
        print("[ব্যাকআপ ত্রুটি]", e)
        return False, str(e)[:80]
    finally:
        backup_lock.release()


def backup_loop():
    time.sleep(45)
    while True:
        try:
            c = bk_cfg()
            if c["on"] and time.time() - (c.get("last") or 0) >= c["hours"] * 3600:
                do_backup(auto=True)
        except Exception as e:
            print("[অটো ব্যাকআপ ত্রুটি]", e)
        time.sleep(60)


def apply_restore(data):
    """ব্যাকআপের ডেটা চালু বটে বসায় (রিস্টার্ট ছাড়াই)। ব্যাকআপ সেটিংস/তালিকা বর্তমানটাই থাকে।"""
    keep_bk = bk_cfg()
    new = {"seen": {}, "subs": {}, "names": {}, "latest": {}, "links": [], "removed": [], "seen_x": {}, "imgs": {}}
    new.update(data)
    new.pop("restart_notice", None)
    new["backup"] = keep_bk
    new["subs"].setdefault(str(OWNER_ID), {"on": True, "name": "Owner", "muted": []})
    removed = set(new["removed"])
    fresh = {}
    for link in SHOW_LINKS + new["links"]:
        sid = show_id_from(link)
        if sid and sid not in removed and sid not in fresh:
            fresh[sid] = slug_from(link)
    with lock:
        for k in [k for k in state if k not in new]:
            del state[k]
        state.update(new)
        SHOW_SLUGS.clear()
        SHOW_SLUGS.update(fresh)
        season_cache.clear()
    mark_dirty()


def auto_restore_from_pin():
    """state.json নেই (Render ডেটা মুছেছে) -> অ্যাডমিনের চ্যাটে পিন করা সর্বশেষ ব্যাকআপ থেকে ফেরত আনে।"""
    if os.path.exists(STATE_FILE):
        return None
    try:
        j = tg("getChat", chat_id=OWNER_ID)
        pm = (j.get("result") or {}).get("pinned_message") or {}
        doc = pm.get("document")
        if not doc:
            return None
        raw = download_tg_file(doc["file_id"])
        data = parse_backup(raw) if raw else None
        if not data:
            return None
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        title = re.sub(r"^💾\s*", "", (pm.get("caption") or "").split("\n")[0]).strip() or "Backup"
        print(f"♻️ অটো-রিস্টোর: {title}")
        return {"mid": pm["message_id"], "fid": doc["file_id"], "title": title,
                "t": pm.get("date") or time.time(), "size": doc.get("file_size", 0),
                "shows": len(data.get("names", {})), "auto": True}
    except Exception as e:
        print("[অটো-রিস্টোর ত্রুটি]", e)
        return None


# ---- প্যানেল (টেক্সট ও বাটন)
def bk_result_line(ok, info):
    return f"✅ ব্যাকআপ হয়েছে: <b>{escape(info)}</b> (ফাইল উপরে/বটেই এসেছে 📌)" if ok else f"❌ ব্যাকআপ হয়নি: {escape(str(info))}"


def bk_menu_text():
    c = bk_cfg()
    last = c.get("last") or 0
    return (
        "💾 <b>ব্যাকআপ প্যানেল</b>\n" + LINE + "\n"
        f"🔁 অটো ব্যাকআপ: <b>{_onoff(c['on'])}</b> (প্রতি {c['hours']} ঘণ্টা)\n"
        f"🏷 ডিফল্ট টাইটেল: <b>{escape(c['title'])}</b>\n"
        f"📦 সংরক্ষিত: <b>{len(c['hist'])}/{c['keep']}</b>টি\n"
        f"🕒 শেষ ব্যাকআপ: {bk_dt(last) if last else 'এখনো হয়নি'}\n\n"
        "<i>ফাইল এই বটের চ্যাটেই টাইটেলসহ আসে, সবচেয়ে নতুনটা 📌 পিন থাকে। "
        "হোস্টিং ডেটা মুছে ফেললে বট পিন করা ফাইল থেকে নিজেই রিস্টোর করে নেয়। "
        "রিস্টোর করতে চাইলে .json ফাইলটা এখানে পাঠিয়ে দিন।</i>"
    )


def bk_menu_markup():
    c = bk_cfg()
    return {"inline_keyboard": [
        [{"text": "🆕 এখনই ব্যাকআপ", "callback_data": "bkn"},
         {"text": "🏷 নাম দিয়ে ব্যাকআপ", "callback_data": "bkt"}],
        [{"text": "📜 ব্যাকআপ তালিকা / রিস্টোর", "callback_data": "bkl"}],
        [{"text": f"🔁 অটো ব্যাকআপ: {_onoff(c['on'])}", "callback_data": "bka"}],
        [{"text": "⏱ কত ঘণ্টা পরপর:", "callback_data": "noop"}],
        [{"text": ("✅ " if h == c["hours"] else "") + f"{h}ঘ", "callback_data": f"bkh:{h}"} for h in BK_HOURS],
        [{"text": "🔢 কয়টা ব্যাকআপ রাখবে:", "callback_data": "noop"}],
        [{"text": ("✅ " if k == c["keep"] else "") + str(k), "callback_data": f"bkk:{k}"} for k in BK_KEEPS],
        [{"text": "✏️ ডিফল্ট টাইটেল বদলান", "callback_data": "bke"}],
        [{"text": "🏠 মূল মেনু", "callback_data": "home"}],
    ]}


def bk_back_markup(target="bk"):
    return {"inline_keyboard": [[{"text": "↩️ ফিরে যান", "callback_data": target}]]}


def bk_list_text():
    c = bk_cfg()
    if not c["hist"]:
        return "📜 <b>ব্যাকআপ তালিকা</b>\n" + LINE + "\nএখনো কোনো ব্যাকআপ নেই।"
    return ("📜 <b>ব্যাকআপ তালিকা</b>\n" + LINE + "\n"
            "টাইটেলে ট্যাপ করুন — ফাইল পাঠানো / রিস্টোর / মোছা যাবে।\n"
            "<i>(নতুন আগে, সর্বোচ্চ ১৫টি দেখানো হচ্ছে)</i>")


def bk_list_markup():
    c = bk_cfg()
    rows = [[{"text": f"{'📌' if i == 0 else '📄'} {e['title']} • {bk_dt(e['t'])}"[:60],
              "callback_data": f"bki:{e['mid']}"}] for i, e in enumerate(c["hist"][:15])]
    rows.append([{"text": "↩️ ব্যাকআপ প্যানেল", "callback_data": "bk"}])
    return {"inline_keyboard": rows}


def bk_find(mid):
    for e in bk_cfg()["hist"]:
        if e.get("mid") == mid:
            return e
    return None


def bk_item_text(e):
    return (f"📄 <b>{escape(e['title'])}</b>\n{LINE}\n"
            f"🕒 {bk_dt(e['t'])}\n"
            f"🎬 {e.get('shows', 0)}টি সিরিয়াল • 📦 {max(1, e.get('size', 0) // 1024)} KB\n"
            f"{'🔁 অটো' if e.get('auto') else '👤 ম্যানুয়াল'} ব্যাকআপ")


def bk_item_markup(mid):
    return {"inline_keyboard": [
        [{"text": "📥 ফাইল পাঠান", "callback_data": f"bkg:{mid}"},
         {"text": "♻️ রিস্টোর", "callback_data": f"bkr:{mid}"}],
        [{"text": "🗑 মুছুন", "callback_data": f"bkd:{mid}"}],
        [{"text": "↩️ তালিকা", "callback_data": "bkl"}],
    ]}


def bk_restore(chat_id, msg_id, raw, label):
    data = parse_backup(raw) if raw else None
    if not data:
        edit_text(chat_id, msg_id, "❌ ফাইলটা পড়া যায়নি বা এটা সঠিক ব্যাকআপ নয়।", bk_back_markup())
        return
    do_backup(title="Before Restore")                 # নিরাপত্তার জন্য আগে বর্তমান ডেটার ব্যাকআপ
    apply_restore(data)
    edit_text(chat_id, msg_id,
              f"✅ <b>রিস্টোর সম্পন্ন!</b>\n{LINE}\n📄 {escape(label)}\n"
              f"🎬 এখন {len(SHOW_SLUGS)}টি সিরিয়াল ট্র্যাক হচ্ছে।", bk_menu_markup())


def bk_handle_document(chat_id, doc):
    name = doc.get("file_name") or "backup.json"
    if not name.lower().endswith(".json"):
        send_text(chat_id, "⚠️ রিস্টোর করতে <b>.json</b> ব্যাকআপ ফাইল পাঠান।")
        return
    if doc.get("file_size", 0) > 19 * 1024 * 1024:
        send_text(chat_id, "⚠️ ফাইলটা অনেক বড় (টেলিগ্রামে বট ২০MB-র বেশি নামাতে পারে না)।")
        return
    bk_file_wait[chat_id] = {"fid": doc["file_id"], "name": name}
    send_text(chat_id,
              f"♻️ <b>এই ফাইল থেকে রিস্টোর করবেন?</b>\n{LINE}\n📄 <code>{escape(name)}</code>\n"
              "⚠️ বর্তমান ডেটা বদলে যাবে (তার আগে নিরাপত্তার জন্য একটা ব্যাকআপ নেওয়া হবে)।",
              {"inline_keyboard": [[{"text": "✅ হ্যাঁ, রিস্টোর", "callback_data": "bkfy"},
                                    {"text": "↩️ না", "callback_data": "bkfn"}]]})


def bk_handle_input(chat_id, text):
    kind = bk_wait.pop(chat_id, None)
    title = re.sub(r"\s+", " ", text).strip()[:40]
    if not title:
        send_text(chat_id, "⚠️ টাইটেল ফাঁকা হতে পারবে না।", bk_menu_markup())
    elif kind == "def":
        with lock:
            bk_cfg()["title"] = title
        mark_dirty()
        send_text(chat_id, f"✅ ডিফল্ট টাইটেল বদলেছে: <b>{escape(title)}</b>\n\n" + bk_menu_text(), bk_menu_markup())
    elif kind == "now":
        send_text(chat_id, "⏳ ব্যাকআপ নিচ্ছি...")
        ok, info = do_backup(title=title)
        send_text(chat_id, bk_result_line(ok, info) + "\n\n" + bk_menu_text(), bk_menu_markup())


def bk_callback(cmd, parts, chat_id, msg_id):
    """ব্যাকআপ প্যানেলের সব বাটন। রিটার্ন: (answer, after)"""
    c = bk_cfg()
    mid = to_int(parts[1]) if len(parts) > 1 else 0
    menu = lambda pre="": edit_text(chat_id, msg_id, pre + bk_menu_text(), bk_menu_markup())

    if cmd == "bk":
        bk_wait.pop(chat_id, None)
        return None, menu
    if cmd == "bkn":
        def after():
            edit_text(chat_id, msg_id, "⏳ ব্যাকআপ নিচ্ছি...")
            ok, info = do_backup()
            menu(bk_result_line(ok, info) + "\n\n")
        return "⏳ ব্যাকআপ নিচ্ছি...", after
    if cmd in ("bkt", "bke"):
        bk_wait[chat_id] = "now" if cmd == "bkt" else "def"
        msg = ("🏷 <b>ব্যাকআপের টাইটেল লিখে পাঠান</b>\nযেমন: <code>নতুন সিরিয়াল যোগের আগে</code>\n"
               "পাঠানোমাত্র এই নামে ব্যাকআপ হবে।" if cmd == "bkt" else
               f"✏️ <b>নতুন ডিফল্ট টাইটেল লিখে পাঠান</b>\nএখন: <b>{escape(c['title'])}</b>\n"
               "অটো ব্যাকআপগুলো এই নামেই আসবে।")
        return None, lambda: edit_text(chat_id, msg_id, msg, bk_back_markup())
    if cmd == "bka":
        with lock:
            c["on"] = not c["on"]
        mark_dirty()
        return ("✅ অটো ব্যাকআপ চালু" if c["on"] else "🚫 অটো ব্যাকআপ বন্ধ"), menu
    if cmd == "bkh" and mid in BK_HOURS:
        with lock:
            c["hours"] = mid
        mark_dirty()
        return f"⏱ প্রতি {mid} ঘণ্টা", menu
    if cmd == "bkk" and mid in BK_KEEPS:
        with lock:
            c["keep"] = mid
        mark_dirty()
        return f"🔢 {mid}টি রাখা হবে", menu
    if cmd == "bkl":
        return None, lambda: edit_text(chat_id, msg_id, bk_list_text(), bk_list_markup())
    if cmd in ("bki", "bkg", "bkr", "bkry", "bkd"):
        e = bk_find(mid)
        if not e:
            return "⚠️ এই ব্যাকআপটা আর তালিকায় নেই", lambda: edit_text(chat_id, msg_id, bk_list_text(), bk_list_markup())
        if cmd == "bki":
            return None, lambda: edit_text(chat_id, msg_id, bk_item_text(e), bk_item_markup(mid))
        if cmd == "bkg":
            return "📥 ফাইল পাঠাচ্ছি...", lambda: tg(
                "sendDocument", chat_id=chat_id, document=e["fid"], parse_mode="HTML",
                caption=bk_caption(e["title"], e["t"], e.get("shows", 0), len(state["subs"]),
                                   e.get("size", 0), e.get("auto")))
        if cmd == "bkr":
            kb = {"inline_keyboard": [[{"text": "✅ হ্যাঁ, রিস্টোর", "callback_data": f"bkry:{mid}"},
                                       {"text": "↩️ না", "callback_data": f"bki:{mid}"}]]}
            return None, lambda: edit_text(
                chat_id, msg_id,
                f"♻️ <b>{escape(e['title'])}</b> ({bk_dt(e['t'])}) থেকে রিস্টোর করবেন?\n{LINE}\n"
                "⚠️ বর্তমান ডেটা বদলে যাবে (তার আগে নিরাপত্তার জন্য একটা ব্যাকআপ নেওয়া হবে)।", kb)
        if cmd == "bkry":
            def after():
                edit_text(chat_id, msg_id, "⏳ রিস্টোর হচ্ছে...")
                bk_restore(chat_id, msg_id, download_tg_file(e["fid"]), e["title"])
            return "⏳ রিস্টোর হচ্ছে...", after
        if cmd == "bkd":
            with lock:
                c["hist"] = [x for x in c["hist"] if x.get("mid") != mid]
            mark_dirty()
            tg("deleteMessage", chat_id=OWNER_ID, message_id=mid)
            return "🗑 মুছে ফেলা হলো", lambda: edit_text(chat_id, msg_id, bk_list_text(), bk_list_markup())
    if cmd == "bkfn":
        bk_file_wait.pop(chat_id, None)
        return "↩️ বাতিল", lambda: edit_text(chat_id, msg_id, "↩️ রিস্টোর বাতিল করা হয়েছে।", bk_back_markup())
    if cmd == "bkfy":
        info = bk_file_wait.pop(chat_id, None)
        if not info:
            return "⚠️ ফাইলটা আবার পাঠান", None

        def after():
            edit_text(chat_id, msg_id, "⏳ রিস্টোর হচ্ছে...")
            bk_restore(chat_id, msg_id, download_tg_file(info["fid"]), info["name"])
        return "⏳ রিস্টোর হচ্ছে...", after
    return None, None


# ---------------------------------------------------------------- স্টার্টআপ
def setup_commands():
    base = [
        {"command": "start", "description": "🏠 মূল মেনু"},
        {"command": "latest", "description": "📺 সর্বশেষ এপিসোড"},
        {"command": "shows", "description": "🎯 সিরিয়াল বাছাই"},
        {"command": "settings", "description": "⚙️ সেটিংস"},
        {"command": "notify", "description": "🔔 নোটিফিকেশন চালু/বন্ধ"},
        {"command": "status", "description": "📊 বট স্ট্যাটাস"},
        {"command": "help", "description": "ℹ️ সাহায্য"},
    ]
    tg("setMyCommands", commands=base)
    admin_cmds = base + [
        {"command": "add", "description": "➕ সিরিয়াল যোগ (লিংক দিন)"},
        {"command": "remove", "description": "🗑 সিরিয়াল সরান"},
        {"command": "test", "description": "🧪 নমুনা নোটিফিকেশন"},
        {"command": "extras", "description": "🎬 প্রোমো/স্পয়লার রিপোর্ট"},
        {"command": "catalog", "description": "🆕 মুভি/ওয়েব সিরিজ/কার্টুন রিপোর্ট"},
        {"command": "restart", "description": "♻️ বট রিস্টার্ট"},
        {"command": "backupmenu", "description": "💾 ব্যাকআপ প্যানেল"},
        {"command": "backup", "description": "💾 এখনই ব্যাকআপ"},
        {"command": "restore", "description": "♻️ ব্যাকআপ থেকে রিস্টোর"},
    ]
    for aid in ADMIN_IDS:
        tg("setMyCommands", commands=admin_cmds, scope={"type": "chat", "chat_id": aid})
    tg("setChatMenuButton", menu_button={"type": "commands"})


class _Ping(BaseHTTPRequestHandler):
    def _ok(self, body=True):
        data = "AS Notifier Bot (ZEE5 + SonyLIV + SunNXT) is running ✅".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if body:
            self.wfile.write(data)

    def do_GET(self):
        self._ok()

    def do_HEAD(self):
        self._ok(False)

    def log_message(self, *a):
        pass


def start_keepalive():
    """Replit-এ Run দিলে ওয়েব পোর্ট খোলা থাকে; UptimeRobot দিয়ে এই লিংকে পিং করলে বট ঘুমায় না।"""
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", KEEPALIVE_PORT), _Ping)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f"🌐 কিপ-অ্যালাইভ সার্ভার চালু (পোর্ট {KEEPALIVE_PORT})")
    except OSError as e:
        print("কিপ-অ্যালাইভ সার্ভার চালু হয়নি:", e)


def main():
    if ":" not in BOT_TOKEN:
        print("❌ BOT_TOKEN পাওয়া যায়নি।\n"
              "   Replit-এর 🔒 Secrets-এ BOT_TOKEN নামে BotFather-এর টোকেন বসান।")
        raise SystemExit(1)

    restored = auto_restore_from_pin()               # হোস্টিং ডেটা মুছে গেলে পিন করা ব্যাকআপ থেকে ফেরত আনে
    load_state()
    for k in list(state):
        state[k] = _drop_hs(state[k])
    mark_dirty()
    if restored:
        c = bk_cfg()
        if not any(e.get("mid") == restored["mid"] for e in c["hist"]):
            c["hist"].insert(0, restored)
        mark_dirty()
    removed = set(state["removed"])
    for link in SHOW_LINKS + state["links"]:
        sid = show_id_from(link)
        if sid and sid not in removed:
            register_link(link)
    if not SHOW_SLUGS:
        print("⚠️ এখনো কোনো সিরিয়াল নেই — বটে ZEE5/SonyLIV/SunNXT লিংক পাঠান বা SHOW_LINKS এ বসান।")

    start_keepalive()
    setup_commands()
    note = state.pop("restart_notice", None)          # রিস্টার্টের পর অ্যাডমিনকে জানাই
    if note and time.time() - note.get("t", 0) < 300:
        edit_text(note["chat_id"], note["msg_id"],
                  "✅ <b>বট রিস্টার্ট সম্পন্ন!</b>\nআবার চালু হয়ে গেছে।", status_markup(note["chat_id"]))
        mark_dirty()
    threading.Thread(target=saver, daemon=True).start()
    threading.Thread(target=poller, daemon=True).start()
    threading.Thread(target=backup_loop, daemon=True).start()
    if CATALOG_ON:
        if AUTO_SERIAL:
            threading.Thread(target=serial_loop, daemon=True, name="serials").start()
        for _p in ("zee5", "sony", "sunnxt"):
            threading.Thread(target=catalog_loop, args=(_p,), daemon=True, name=f"cat-{_p}").start()
    if restored:
        send_text(OWNER_ID, f"♻️ <b>অটো-রিস্টোর হয়েছে!</b>\n{LINE}\n"
                            f"ডেটা মুছে গিয়েছিল, পিন করা ব্যাকআপ <b>{escape(restored['title'])}</b> থেকে সব ফেরত আনা হয়েছে।")
    print(f"বট চালু হয়েছে ({len(SHOW_SLUGS)}টি সিরিয়াল)... বন্ধ করতে Ctrl+C")
    try:
        checker()
    except KeyboardInterrupt:
        print("বন্ধ করা হচ্ছে...")
    finally:
        save_state()


if __name__ == "__main__":
    main()
