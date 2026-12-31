import asyncio
import base64
import gzip
import json
import logging
import os
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from database import Database
from audio_engine import (
    google_search_music,
    search_parssource_music,
    search_youtube_music,
    search_gfw_music,
    search_deezer_music,
    search_itunes_music,
    search_8d_music,
    search_google_web_music,
    download_audio,
    download_8d_audio,
    download_from_google_result,
    download_first_from_google_results,
    download_spotify_audio,
    apply_audio_effects,
    get_audio_duration,
)

# جلوگیری از چاپ شدن اطلاعات حساس سشن و کلید خصوصی rubpy در لاگ سرور
logging.basicConfig(level=logging.INFO)
logging.getLogger("rubpy").setLevel(logging.WARNING)
logging.getLogger("rubpy.client").setLevel(logging.WARNING)
print("[Main] Loaded main.py v6_ultra (Anti-Link + Speaker + Fun API + Ultra 320k Frame + SESSION_RP_B64)", flush=True)

# الگوهای پیش‌کامپایل‌شده برای پردازش سریع دستورات
RE_YT_URL = re.compile(r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)/[^\s]+", re.I)
RE_SP_URL = re.compile(r"https?://(?:open\.spotify\.com|spotify\.link)/[^\s]+", re.I)
RE_FIRST_URL = re.compile(r"https?://[^\s]+")
RE_SEARCH_GOOGLE = re.compile(r"^(?:سرچ\s+گوگل|گوگل\s+سرچ|جستجو\s+گوگل|جست‌وجو\s+گوگل)\s+", re.I)
RE_PLAY_GOOGLE = re.compile(r"^(?:پخش\s+از\s+گوگل|پخش\s+گوگل|گوگل)\s+", re.I)
RE_SEARCH_8D = re.compile(r"^(?:سرچ\s+(?:d8|8d)|(?:d8|8d)\s+سرچ)\s+", re.I)
RE_PLAY_8D = re.compile(r"^پخش\s+(?:8d|d8)\s+", re.I)
RE_PLAY_SPOTIFY = re.compile(
    r"^(?:پخش\s+از\s+اسپاتیفای|پخش\s+از\s+استیفایی|پخش\s+از\s+استفایی|"
    r"پخش\s+اسپاتیفای|پخش\s+استیفایی|پخش\s+استفایی|"
    r"دانلود\s+از\s+اسپاتیفای|دانلود\s+از\s+استیفایی|"
    r"دانلود\s+اسپاتیفای|دانلود\s+استیفایی|اسپاتیفای|استیفایی|استفایی)\s+",
    re.I,
)
RE_PLAY_YT = re.compile(r"^(?:پخش\s+از\s+یوتیوب|پخش\s+یوتیوب|یوتیوب)\s+", re.I)
RE_SEARCH_CATALOG = re.compile(r"^(سرچ\s+دیزر|دیزر|سرچ\s+آیتونز|آیتونز)\s+", re.I)
RE_SEARCH_GENERAL = re.compile(r"^(?:سرچ\s+موزیک|سرچ|خواننده)\s+", re.I)
RE_TREBLE = re.compile(r"^(?:تریبل|تربل|شفافیت|treble)(?:\s|$)", re.I)
RE_DIGITS = re.compile(r"\d+")
RE_FLOAT = re.compile(r"\d+(?:\.\d+)?")
RE_LINK_DETECT = re.compile(
    r"(?:https?://\S+|www\.\S+|(?:t\.me|telegram\.me|rubika\.ir|rub\.ir|ig\.me|instagram\.com|youtu\.be|youtube\.com|bit\.ly|zil\.ink)/\S+|\b[a-zA-Z0-9-]{2,}\.(?:ir|com|net|org|me|tv|co|io|xyz|top|site|info|link)\b(?:/\S*)?)",
    re.I,
)
RE_SPEAKER_MANUAL = re.compile(r"^(?:بگو|سخنگو)\s+(.+)$", re.S)

DIV = "━━━━━━━━━━━━━━"
SPEAKER_API_URL = os.getenv("SPEAKER_API_URL", "https://l8pStudio.ir/apis-loop/api-speaker.php").strip()
SPEAKER_TIMEOUT = float(os.getenv("SPEAKER_TIMEOUT", "8") or 8)
FUN_API_URL = os.getenv("FUN_API_URL", "https://l8pStudio.ir/apis-loop/api-fun.php").strip()
FUN_TIMEOUT = float(os.getenv("FUN_TIMEOUT", "8") or 8)

# ==================== پیکربندی وب‌سرویس سرگرمی (دونه‌دونه) ====================
FUN_ITEMS = [
    {"key": "jock", "title": "جوک", "icon": "😂", "aliases": ("جوک", "جک"), "slugs": ("jock", "joke", "جوک")},
    {"key": "hadis", "title": "حدیث", "icon": "📿", "aliases": ("حدیث",), "slugs": ("hadis", "hadith", "حدیث")},
    {"key": "fal", "title": "فال", "icon": "🔮", "aliases": ("فال", "فال حافظ"), "slugs": ("fal", "fal_hafez", "hafez", "فال")},
    {"key": "fact", "title": "فکت", "icon": "🧠", "aliases": ("فکت",), "slugs": ("fact", "fekt", "فکت")},
    {"key": "doa", "title": "دعا", "icon": "🤲", "aliases": ("دعا",), "slugs": ("doa", "dua", "دعا")},
    {"key": "danestani", "title": "دانستنی", "icon": "💡", "aliases": ("دانستنی", "دانستنیها", "دانستنی‌ها"), "slugs": ("danestani", "danestaniha", "دانستنی")},
    {"key": "deghat", "title": "دقت", "icon": "👀", "aliases": ("دقت", "دقت کردین", "دقت کردی"), "slugs": ("deghat", "deghat_kardin", "دقت")},
    {"key": "dastan", "title": "داستان", "icon": "📖", "aliases": ("داستان", "داستان کوتاه"), "slugs": ("dastan", "story", "داستان")},
    {"key": "chistan", "title": "چیستان", "icon": "🧩", "aliases": ("چیستان", "معما"), "slugs": ("chistan", "riddle", "چیستان")},
    {"key": "khatere", "title": "خاطره", "icon": "📝", "aliases": ("خاطره",), "slugs": ("khatere", "khatereh", "خاطره")},
    {"key": "pnp", "title": "پ ن پ", "icon": "😅", "aliases": ("پ ن پ", "پنپ", "پ.ن.پ"), "slugs": ("pnp", "panapa", "pa_na_pa", "پ ن پ")},
]

FUN_ALIAS_MAP = {}
for _fi in FUN_ITEMS:
    for _al in _fi["aliases"]:
        FUN_ALIAS_MAP[_al] = _fi
    FUN_ALIAS_MAP[_fi["key"]] = _fi

_FUN_SLUG_CACHE = {}

db = Database()


class PlayerState:
    def __init__(self):
        self.queue = []
        self.history = []
        self.current = None
        self.paused = False
        self.repeat = "off"  # off | track | list
        self.shuffle = False
        self.volume = 100
        self.speed = 1.0
        self.bass = 0
        self.treble = 0
        self.quality = 320
        self.position = 0
        self.voice_chat_id = None
        self.vc_conn = None
        self.last_search = {}
        self.game = {"active": False, "rounds": 0, "answer": None, "hint": None}


player = PlayerState()
SEND_AUDIO_FILE = {}
ACTIVE_TASKS = {}
FX_LOCK = asyncio.Lock()
SPEAKER_COOLDOWN = {}
SENT_MSG_IDS = deque(maxlen=250)
BOT_SELF_GUID = None


# ==================== تنظیمات ضدلینک، سخنگو و سرگرمی ====================
def is_anti_link_enabled(chat_guid):
    if not chat_guid:
        return False
    groups = db.data.get("anti_link_groups")
    if isinstance(groups, dict):
        return bool(groups.get(str(chat_guid), False))
    if isinstance(groups, list):
        return str(chat_guid) in groups
    return False


def set_anti_link_enabled(chat_guid, enabled: bool):
    if not chat_guid:
        return
    groups = db.data.setdefault("anti_link_groups", {})
    if isinstance(groups, dict):
        groups[str(chat_guid)] = bool(enabled)
        db.save()


def get_speaker_config(chat_guid):
    default_cfg = {"enabled": False, "mode": "rude", "restric": False}
    if not chat_guid:
        return default_cfg
    groups = db.data.get("speaker_groups")
    if isinstance(groups, dict):
        raw = groups.get(str(chat_guid))
        if isinstance(raw, dict):
            return {
                "enabled": bool(raw.get("enabled", False)),
                "mode": "polite" if str(raw.get("mode", "rude")).lower() == "polite" else "rude",
                "restric": bool(raw.get("restric", False)),
            }
    return default_cfg


def update_speaker_config(chat_guid, **kwargs):
    if not chat_guid:
        return get_speaker_config(chat_guid)
    groups = db.data.setdefault("speaker_groups", {})
    cfg = get_speaker_config(chat_guid)
    cfg.update(kwargs)
    groups[str(chat_guid)] = cfg
    db.save()
    return cfg


def _http_post_json(url, payload_dict, timeout=8):
    payload = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
        "Connection": "close",
    }
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        enc = (resp.headers.get("Content-Encoding") or "").lower()
        if "gzip" in enc or raw[:2] == b"\x1f\x8b":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        return raw.decode("utf-8", errors="ignore").strip()


def _extract_api_text(obj):
    if isinstance(obj, str):
        s = obj.strip()
        return s if s else None
    if isinstance(obj, dict):
        if obj.get("ok") is False or str(obj.get("status", "")).lower() in ("error", "false", "fail"):
            return None
        # اگر فال یا چیستان شامل چند فیلد (مثل متن + تعبیر یا سوال + جواب) باشد
        parts = []
        for k, lbl in (
            ("poem", "📜 شعر"), ("ghazal", "📜 غزل"), ("verse", "📜 بیت"),
            ("question", "❓ معما"), ("riddle", "❓ چیستان"),
            ("taabir", "✨ تعبیر"), ("meaning", "✨ تعبیر"), ("interpretation", "✨ تعبیر"),
            ("answer", "✅ پاسخ"), ("source", "📚 منبع"),
        ):
            v = obj.get(k)
            if isinstance(v, str) and v.strip():
                parts.append(f"{lbl}:\n{v.strip()}")
        if parts:
            main_t = obj.get("text") or obj.get("result") or obj.get("content")
            if isinstance(main_t, str) and main_t.strip() and main_t.strip() not in "\n".join(parts):
                parts.insert(0, main_t.strip())
            return "\n\n".join(parts)

        for key in ("result", "reply", "response", "text", "content", "message", "answer", "output", "msg", "joke", "jock", "fact", "fal", "hadis", "story"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for key in ("data", "result", "response", "item"):
            val = obj.get(key)
            if isinstance(val, (dict, list)):
                found = _extract_api_text(val)
                if found:
                    return found
    if isinstance(obj, list):
        for item in obj:
            found = _extract_api_text(item)
            if found:
                return found
    return None


def ask_speaker_api(text, mode="rude", restric=False):
    """ارسال پیام به وب‌سرویس سخنگو (api-speaker.php) با متد POST و JSON."""
    body = _http_post_json(
        SPEAKER_API_URL,
        {
            "text": str(text or "").strip(),
            "mode": "polite" if str(mode).lower() == "polite" else "rude",
            "restric": bool(restric),
        },
        timeout=SPEAKER_TIMEOUT,
    )
    if not body:
        return None
    try:
        return _extract_api_text(json.loads(body))
    except Exception:
        cleaned = re.sub(r"<[^>]+>", " ", body).strip()
        return cleaned[:500] if cleaned else None


def _is_fun_error_text(txt):
    low = (txt or "").strip().lower()
    if not low:
        return True
    return any(
        bad in low
        for bad in ("invalid category", "not found", "category not", "دسته بندی نامعتبر", "دسته‌بندی نامعتبر", "یافت نشد")
    )


def ask_fun_api(item_key, slugs):
    """دریافت سرگرمی از وب‌سرویس api-fun.php با کش هوشمند اسلاگ معتبر."""
    ordered = []
    cached_slug = _FUN_SLUG_CACHE.get(item_key)
    if cached_slug:
        ordered.append(cached_slug)
    for s in slugs:
        if s and s not in ordered:
            ordered.append(s)

    last_err = None
    for slug in ordered:
        try:
            body = _http_post_json(FUN_API_URL, {"category": slug}, timeout=FUN_TIMEOUT)
            if not body:
                continue
            try:
                parsed = json.loads(body)
                ans = _extract_api_text(parsed)
            except Exception:
                ans = re.sub(r"<[^>]+>", " ", body).strip()
            if ans and not _is_fun_error_text(ans):
                _FUN_SLUG_CACHE[item_key] = slug
                return ans
        except Exception as e:
            last_err = e
    if last_err:
        raise last_err
    return None


def build_fun_list_text():
    lines = [
        "🎭 𝗙𝘂𝗻 𝗠𝗲𝗻𝘂 • لیست سرگرمی‌های ربات",
        DIV,
    ]
    for item in FUN_ITEMS:
        lines.append(f"┊ {item['icon']} {item['title']}")
    lines.extend([
        DIV,
        "💡 برای اجرا کافیست نام هر سرگرمی را مستقیم در گروه بفرستید.",
        "✨ مثال: جوک  |  فال  |  حدیث  |  چیستان  |  پ ن پ",
    ])
    return "\n".join(lines)


# ==================== بازیابی سشن از متغیر محیطی ====================
def restore_session_from_env(session_name: str):
    """در صورت وجود SESSION_RP_B64، فایل نشست را بدون چاپ مقدار حساس در لاگ می‌سازد."""
    b64 = os.getenv("SESSION_RP_B64", "").strip()
    if not b64:
        return
    try:
        if "," in b64 and b64.lower().startswith("data:"):
            b64 = b64.split(",", 1)[1]
        cleaned = "".join(b64.split())
        raw_bytes = base64.b64decode(cleaned, validate=False)
        if len(raw_bytes) < 64:
            print("[Session] SESSION_RP_B64 too short; skipped.", flush=True)
            return

        targets = [Path(f"{session_name}.rp")]
        if os.path.isdir("/data"):
            targets.append(Path("/data") / f"{session_name}.rp")

        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = target.with_suffix(".rp.tmp")
            with open(tmp_path, "wb") as f:
                f.write(raw_bytes)
            os.replace(tmp_path, target)
        print(f"[Session] Restored {session_name}.rp from SESSION_RP_B64.", flush=True)
    except Exception as e:
        print(f"[Session] Failed to decode SESSION_RP_B64: {type(e).__name__}", flush=True)


def resolve_client_session_path(session_name: str) -> str:
    """در صورت وجود Volume روی /data، نشست را مستقیم از /data می‌خواند تا بعد از Redeploy حفظ شود."""
    if os.path.isdir("/data"):
        vol_rp = Path("/data") / f"{session_name}.rp"
        local_rp = Path(f"{session_name}.rp")
        if not vol_rp.exists() and local_rp.exists():
            try:
                vol_rp.write_bytes(local_rp.read_bytes())
            except Exception:
                pass
        if vol_rp.exists():
            return str(Path("/data") / session_name)
    return session_name


# ==================== ابزارهای کمکی ====================
def is_creator(user_guid):
    try:
        return db.is_creator(user_guid)
    except Exception:
        return False


def is_owner(user_guid):
    try:
        return db.is_owner(user_guid)
    except Exception:
        return False


def fa_to_en_digits(text):
    return text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹يك", "0123456789یک"))


def format_time(seconds):
    m, s = divmod(max(0, int(seconds or 0)), 60)
    return f"{m:02d}:{s:02d}"


def is_youtube_url(text):
    return bool(RE_YT_URL.search(text or ""))


def is_spotify_url(text):
    return bool(RE_SP_URL.search(text or ""))


def extract_first_url(text):
    m = RE_FIRST_URL.search(text or "")
    return m.group(0).strip() if m else None


def to_plain_dict(obj):
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "to_dict"):
        td = getattr(obj, "to_dict")
        return td() if callable(td) else td
    if hasattr(obj, "original_update") and isinstance(obj.original_update, dict):
        return obj.original_update
    return None


def find_key_recursive(data, target_keys):
    if isinstance(data, dict):
        for k in target_keys:
            val = data.get(k)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for v in data.values():
            found = find_key_recursive(v, target_keys)
            if found:
                return found
    elif isinstance(data, list):
        for item in data:
            found = find_key_recursive(item, target_keys)
            if found:
                return found
    return None


def extract_voice_chat_id(res):
    if not res:
        return None
    target_keys = ("group_voice_chat_id", "voice_chat_id")
    data = to_plain_dict(res)
    if isinstance(data, dict):
        found = find_key_recursive(data, target_keys)
        if found:
            return found
    for attr in target_keys:
        val = getattr(res, attr, None)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


async def run_download_with_timeout(fn, *args, timeout=None):
    return await asyncio.to_thread(fn, *args)


async def fetch_replied_message(client, chat_guid, replied_msg_id):
    if not client or not chat_guid or not replied_msg_id:
        return None
    try:
        res = await client.get_messages_by_id(chat_guid, [str(replied_msg_id)])
        msgs = (to_plain_dict(res) or {}).get("messages") or (to_plain_dict(res) or {}).get("data", {}).get("messages") or []
        if msgs and isinstance(msgs[0], dict):
            return msgs[0]
    except Exception:
        pass
    try:
        res = await client.get_messages(chat_guid, max_id=None, limit=30)
        data = to_plain_dict(res) or {}
        msgs = data.get("messages") or data.get("data", {}).get("messages") or []
        for m in msgs:
            if isinstance(m, dict) and str(m.get("message_id")) == str(replied_msg_id):
                return m
    except Exception:
        pass
    return None


async def get_replied_user_guid(client, chat_guid, replied_msg):
    rmsg = await fetch_replied_message(client, chat_guid, replied_msg)
    return (rmsg.get("author_object_guid") or rmsg.get("author_guid")) if rmsg else None


# ==================== رابط کاربری (فریم Ultra، تقویم و راهنما) ====================
def _make_bar(value, max_val=100, length=8, fill="▰", empty="▱"):
    pct = max(0, min(100, int((value / max_val) * 100))) if max_val > 0 else 0
    filled = max(0, min(length, int(round((pct / 100) * length))))
    return fill * filled + empty * (length - filled), pct


def _make_timeline(elapsed, duration, length=12):
    if not duration or duration <= 0:
        return "━━●─────────", 0
    ratio = max(0.0, min(1.0, elapsed / duration))
    pct = int(round(ratio * 100))
    pos = min(length - 1, int(round(ratio * (length - 1))))
    return ("━" * pos) + "●" + ("─" * (length - 1 - pos)), pct


def build_progress_text(title, source, elapsed, duration, status="در حال پخش ▶️"):
    prog_bar, pct = _make_timeline(elapsed, duration, length=12)
    vol_val = int(getattr(player, "volume", 100))
    vol_bar, _ = _make_bar(min(vol_val, 100), length=8)
    bass_bar, bass_pct = _make_bar(getattr(player, "bass", 0), length=8)
    treble_bar, treble_pct = _make_bar(getattr(player, "treble", 0), length=8)

    repeat_fa = {"off": "خاموش", "track": "تک‌آهنگ", "list": "لیست"}.get(getattr(player, "repeat", "off"), "خاموش")
    queue_len = len(getattr(player, "queue", []))
    speed = getattr(player, "speed", 1.0)
    quality = max(320, int(getattr(player, "quality", 320) or 320))
    is_8d = "8d" in str(source).lower() or "(8d)" in str(title).lower()
    badge = "8D Studio Surround 🎧" if is_8d else "Hi-Res 320k Stereo 🎵"
    channel = os.getenv("CHANNEL_ID", "").strip()
    ch_line = f"\n📢 کانال رسمی: {channel}" if channel else ""
    dur_label = format_time(duration) if duration and duration > 0 else "LIVE"

    return (
        f"╔══ 🎧 𝗨𝗹𝘁𝗿𝗮 𝗡𝗼𝘄 𝗣𝗹𝗮𝘆𝗶𝗻𝗴 ══╗\n"
        f"🎼 {title}\n"
        f"┠ وضعیت : {status}\n"
        f"┠ منبع   : {source} • {badge}\n"
        f"┠ کیفیت : {quality}kbps • 48kHz Stereo • {speed}x\n"
        f"┠ صف     : {queue_len} آهنگ | تکرار: {repeat_fa}\n"
        f"╟──────────────────────────╢\n"
        f"🔊 ولوم  {vol_bar} {vol_val}%\n"
        f"🥁 بیس    {bass_bar} {bass_pct}%\n"
        f"✨ تریبل  {treble_bar} {treble_pct}%\n"
        f"╟──────────────────────────╢\n"
        f"⏱ {format_time(elapsed)} {prog_bar} {dur_label} ({pct}%)\n"
        f"╚══ ⇄   ◃◃   ||   ▹▹   ↻ ══╝"
        f"{ch_line}"
    )


def gregorian_to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100) + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1]
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + (days // 31), 1 + (days % 31)
    else:
        jm, jd = 7 + ((days - 186) // 30), 1 + ((days - 186) % 30)
    return jy, jm, jd


def to_jalali_str(ts):
    if not ts:
        return "ثبت نشده"
    lt = time.localtime(ts)
    jy, jm, jd = gregorian_to_jalali(lt.tm_year, lt.tm_mon, lt.tm_mday)
    return f"{jy:04d}/{jm:02d}/{jd:02d}"


def build_subscription_text(chat_guid):
    info = db.get_group_charge_info(chat_guid) if chat_guid else {"exp": 0, "remaining_sec": 0, "installed_at": None, "last_charge_at": None}
    rem_sec = info["remaining_sec"]
    rem_days = int(rem_sec // 86400)
    rem_str = "کمتر از ۱ روز" if (rem_sec > 0 and rem_days == 0) else f"{rem_days} روز"
    status_str = "🔴 منقضی شده" if rem_sec <= 0 else "🟠 نزدیک به انقضا" if rem_sec <= 3 * 86400 else "🟢 فعال"

    creator_name = os.getenv("CREATOR_NAME", "مهدی").strip()
    renew_id = os.getenv("RENEW_ID", "ثبت نشده").strip()
    channel_id = os.getenv("CHANNEL_ID", "ثبت نشده").strip()

    return (
        f"💳 𝗦𝘂𝗯𝘀𝗰𝗿𝗶𝗽𝘁𝗶𝗼𝗻\n"
        f"{DIV}\n"
        f"◉ وضعیت: {status_str}\n"
        f"◉ اعتبار: {rem_str}\n"
        f"◉ انقضا: {to_jalali_str(info['exp'])}\n"
        f"{DIV}\n"
        f"◉ تاریخ نصب: {to_jalali_str(info['installed_at'])}\n"
        f"◉ آخرین شارژ: {to_jalali_str(info['last_charge_at'])}\n"
        f"◉ سازنده: {creator_name}\n"
        f"◉ تمدید: {renew_id}\n"
        f"◉ کانال: {channel_id}\n"
        f"{DIV}\n"
        f"🆔 گوید گروه:\n{chat_guid or 'نامشخص'}"
    )


HELP_TEXT = f"""🎧 𝗠𝘂𝘀𝗶𝗰 𝗕𝗼𝘁 𝗨𝗹𝘁𝗿𝗮 • راهنمای دستورات
{DIV}
🎵 جست‌وجو و پخش
┊ پخش + نام یا لینک
┊ پخش یوتیوب + نام / لینک
┊ پخش اسپاتیفای + نام / لینک
┊ پخش گوگل + نام / لینک
┊ پخش 8D + نام آهنگ
┊ پخش (ریپلای روی فایل یا لینک)
┊ سرچ + نام آهنگ
┊ سرچ یوتیوب + نام آهنگ
┊ سرچ گوگل + نام آهنگ
┊ سرچ D8 + نام آهنگ
┊ سرچ دیزر / آیتونز + نام
┊ موزیک رندوم | ارسال عدد نتیجه
┊ فایل آهنگ روشن / خاموش

⏯ کنترل پخش
┊ مکث | ادامه | توقف
┊ بعدی | قبلی | از اول
┊ جلو / عقب + ثانیه
┊ صف پخش | تاریخچه پخش
┊ حذف از صف + شماره | پاک کردن صف
┊ پخش تصادفی
┊ تکرار آهنگ | تکرار لیست | لغو تکرار

🎚 اکولایزر و صدا (320kbps)
┊ ولوم + عدد (1 تا 200)
┊ سرعت + عدد (1 تا 5)
┊ بیس / تریبل + عدد (0 تا 100)
┊ کیفیت + 128 / 192 / 256 / 320
┊ ریست صدا

🎤 ویس‌چت
┊ کال | جوین | خروج | قطع کال

🎭 سرگرمی (وب‌سرویس)
┊ لیست سرگرمی
┊ جوک | حدیث | فال | فکت | دعا
┊ دانستنی | دقت | داستان | چیستان
┊ خاطره | پ ن پ

🗣 سخنگو هوشمند
┊ سخنگو روشن | سخنگو خاموش
┊ سخنگو باادب | سخنگو بی‌ادب
┊ سانسور سخنگو روشن / خاموش
┊ وضعیت سخنگو | بگو + متن

🛡 ضد لینک و مدیریت
┊ حذف لینک روشن / خاموش | وضعیت حذف لینک
┊ وضعیت | اشتراک | پینگ | مقام من
┊ روشن | خاموش | تغییر وضعیت
┊ تنظیم تارگت | تارگت من
┊ ادمین / لغو ادمین | لیست ادمین
┊ ویژه / حذف ویژه | لیست ویژه"""


# ==================== موتور پخش و کنترل ویس‌چت ====================
async def _close_vc_conn(vc_conn):
    if not vc_conn:
        return
    for method_name in ("stop", "leave", "close", "disconnect"):
        method = getattr(vc_conn, method_name, None)
        if callable(method):
            try:
                res = method()
                if asyncio.iscoroutine(res):
                    await res
            except Exception:
                pass


async def live_progress_updater(client, chat_guid, message_id, title, source, duration, base_offset=0):
    elapsed = float(max(0, base_offset or 0))
    last_tick = time.monotonic()
    last_rendered = ""
    fail_streak = 0
    try:
        while True:
            now_mono = time.monotonic()
            dt = now_mono - last_tick
            last_tick = now_mono
            if not getattr(player, "paused", False):
                elapsed += dt * float(getattr(player, "speed", 1.0) or 1.0)

            if duration and elapsed >= duration:
                final_text = build_progress_text(title, source, duration, duration, status="پایان پخش ✅")
                if final_text != last_rendered:
                    try:
                        await client.edit_message(chat_guid, message_id, final_text)
                    except Exception:
                        pass
                break

            status_lbl = "توقف موقت ⏸" if getattr(player, "paused", False) else "در حال پخش ▶️"
            text = build_progress_text(title, source, elapsed, duration, status=status_lbl)
            if text != last_rendered:
                try:
                    await client.edit_message(chat_guid, message_id, text)
                    last_rendered = text
                    fail_streak = 0
                except Exception:
                    fail_streak = min(fail_streak + 1, 4)
            await asyncio.sleep(3 + fail_streak * 2)
    except asyncio.CancelledError:
        stopped_text = build_progress_text(title, source, elapsed, duration, status="متوقف شد ⏹")
        if stopped_text != last_rendered:
            try:
                await client.edit_message(chat_guid, message_id, stopped_text)
            except Exception:
                pass
        raise


async def stop_playback(chat_guid):
    state = ACTIVE_TASKS.pop(chat_guid, None)
    if not state:
        await _close_vc_conn(getattr(player, "vc_conn", None))
        player.vc_conn = None
        player.current = None
        player.paused = False
        return False

    progress_task = state.get("progress_task")
    if progress_task and not progress_task.done():
        progress_task.cancel()
        try:
            await progress_task
        except asyncio.CancelledError:
            pass

    await _close_vc_conn(state.get("player") or getattr(player, "vc_conn", None))
    player.vc_conn = None
    player.current = None
    player.paused = False
    return True


async def restart_with_effects(client, chat_guid, reply, explicit_seek=None):
    """اعمال آنی اکولایزر یا جابه‌جایی زمان روی آهنگ در حال پخش با قفل FX_LOCK."""
    async with FX_LOCK:
        if not player.current or not player.current.get("file"):
            return False
        orig_file = player.current["file"]
        if not os.path.exists(orig_file) or not client or not chat_guid:
            return False

        state = ACTIVE_TASKS.get(chat_guid, {})
        if explicit_seek is not None:
            seek_sec = max(0, int(explicit_seek))
        else:
            start_time = state.get("start_time")
            elapsed = (time.time() - start_time) if start_time else 0
            seek_sec = max(0, int((player.position or 0) + elapsed))

        fx_file = os.path.join("downloads", f"fx_{int(time.time() * 1000)}.mp3")
        await asyncio.to_thread(
            apply_audio_effects,
            orig_file,
            fx_file,
            volume=player.volume,
            speed=player.speed,
            bass=player.bass,
            treble=player.treble,
            seek_sec=seek_sec,
            bitrate=f"{max(320, int(getattr(player, 'quality', 320) or 320))}k",
        )
        if not os.path.exists(fx_file) or os.path.getsize(fx_file) <= 1024:
            await reply("✕ خطا در پردازش افکت صوتی.")
            return False

        old_task = state.get("progress_task")
        if old_task and not old_task.done():
            old_task.cancel()
            try:
                await old_task
            except asyncio.CancelledError:
                pass

        await _close_vc_conn(state.get("player") or getattr(player, "vc_conn", None))
        player.position = seek_sec
        player.vc_conn = await asyncio.wait_for(
            client.voice_chat_player(chat_guid, Path(fx_file)),
            timeout=20,
        )

        try:
            for entry in os.scandir("downloads"):
                if entry.is_file() and entry.name.startswith("fx_") and os.path.abspath(entry.path) != os.path.abspath(fx_file):
                    try:
                        os.remove(entry.path)
                    except OSError:
                        pass
        except OSError:
            pass

        title = player.current.get("title") or "نامشخص"
        duration = player.current.get("duration") or 0
        source = player.current.get("source") or "Music"
        msg_id = state.get("msg_id")
        new_task = (
            asyncio.create_task(live_progress_updater(client, chat_guid, msg_id, title, source, duration, base_offset=seek_sec))
            if msg_id
            else None
        )
        ACTIVE_TASKS[chat_guid] = {
            "player": player.vc_conn,
            "progress_task": new_task,
            "msg_id": msg_id,
            "start_time": time.time(),
        }
        return True


async def play_track_file(client, chat_guid, reply, file_path, title, duration=0, source="Rubika"):
    """پخش فایل آماده در ویس‌چت همراه با فریم آنلاین و ارسال اختیاری فایل صوتی."""
    await stop_playback(chat_guid)
    if (not duration or duration <= 0) and file_path and os.path.exists(file_path):
        duration = await asyncio.to_thread(get_audio_duration, str(file_path))

    player.position = 0
    player.paused = False
    player.current = {"title": title, "url": "", "duration": duration, "file": str(file_path), "source": source}

    if not (client and file_path and os.path.exists(file_path)):
        return await reply(f"▶️ آماده پخش: {title}")

    try:
        player.vc_conn = await asyncio.wait_for(
            client.voice_chat_player(chat_guid, Path(file_path)),
            timeout=20,
        )
    except Exception as vc_err:
        await reply(f"⚠️ فایل آماده شد اما اتصال به ویس‌چت ناموفق بود:\n{vc_err}")

    sent_msg = await reply(build_progress_text(title, source, 0, duration, status="در حال پخش ▶️"))
    msg_id = sent_msg.get("message_id") if isinstance(sent_msg, dict) else getattr(sent_msg, "message_id", None)

    if SEND_AUDIO_FILE.get(chat_guid, True) and source != "Rubika":
        try:
            await asyncio.wait_for(
                client.send_music(chat_guid, str(file_path), caption=f"🎵 {title}"),
                timeout=25,
            )
        except asyncio.TimeoutError:
            print("Send Music Timeout (messenger CDN unreachable from server IP)", flush=True)
        except Exception as send_err:
            print("Send Music Error:", send_err, flush=True)

    progress_task = (
        asyncio.create_task(live_progress_updater(client, chat_guid, msg_id, title, source, duration))
        if msg_id
        else None
    )
    ACTIVE_TASKS[chat_guid] = {
        "player": player.vc_conn,
        "progress_task": progress_task,
        "msg_id": msg_id,
        "start_time": time.time(),
    }


# ==================== پردازش دستورات ربات ====================
async def handle_command(reply, text, user_guid, replied_msg=None, chat_guid=None, client=None):
    t = fa_to_en_digits(text.strip())
    start_ts = time.time()

    # ---------- اشتراک و شارژ گروه ----------
    if t.startswith("شارژ "):
        if not is_creator(user_guid):
            return await reply("⛔️ این دستور فقط برای سازنده ربات مجاز است.")
        parts = t.split()
        if len(parts) < 2 or not parts[1].isdigit() or int(parts[1]) <= 0:
            return await reply("⚠️ فرمت صحیح:\nشارژ 30")
        days = int(parts[1])
        db.charge_group(chat_guid, days)
        rem_days = int(db.get_group_charge_remaining(chat_guid) // 86400)
        return await reply(f"✓ اشتراک گروه به مدت {days} روز تمدید شد.\n⏳ اعتبار باقی‌مانده: {rem_days} روز")

    if t == "لغو شارژ":
        if not is_creator(user_guid):
            return await reply("⛔️ این دستور فقط برای سازنده ربات مجاز است.")
        if db.remove_group_charge(chat_guid):
            return await reply("✓ اشتراک این گروه با موفقیت لغو شد.")
        return await reply("ℹ️ این گروه اشتراک فعالی ندارد.")

    if t in ("وضعیت اشتراک", "اعتبار گروه", "اشتراک"):
        return await reply(build_subscription_text(chat_guid))

    if chat_guid and not db.is_group_charged(chat_guid) and not is_creator(user_guid):
        return

    if not db.data.get("active", True) and not (is_owner(user_guid) and t in ("فعال", "روشن", "تغییر وضعیت")):
        return

    # ---------- اطلاعات عمومی ----------
    if t == "راهنما":
        return await reply(HELP_TEXT)

    if t == "پینگ":
        ms = max(1, int((time.time() - start_ts) * 1000))
        return await reply(f"🏓 پینگ سرور: {ms}ms")

    if t == "وضعیت":
        st = "🟢 روشن" if db.data.get("active", True) else "🔴 خاموش"
        cur = player.current["title"] if player.current else "پخشی فعال نیست"
        al_st = "فعال 🛡" if is_anti_link_enabled(chat_guid) else "خاموش 🔓"
        sp_cfg = get_speaker_config(chat_guid)
        sp_st = f"فعال ({'باادب' if sp_cfg['mode'] == 'polite' else 'بی‌ادب'})" if sp_cfg["enabled"] else "خاموش"
        return await reply(
            f"📊 وضعیت ربات\n{DIV}\n"
            f"◉ حالت: {st}\n"
            f"◉ در حال پخش: {cur}\n"
            f"◉ صف انتظار: {len(player.queue)} آهنگ\n"
            f"◉ کیفیت خروجی: {player.quality}kbps\n"
            f"◉ حذف لینک: {al_st}\n"
            f"◉ سخنگو: {sp_st}\n"
            f"◉ سرگرمی‌ها: {len(FUN_ITEMS)} بخش فعال (لیست سرگرمی)"
        )

    if t == "مقام من":
        role = (
            "سازنده 🛠" if is_creator(user_guid)
            else "مالک 👑" if is_owner(user_guid)
            else "ادمین 🛡" if db.is_admin(user_guid)
            else "کاربر ویژه ⭐" if db.is_vip(user_guid)
            else "کاربر عادی 👤"
        )
        return await reply(f"🎖 مقام شما در ربات: {role}")

    if t == "سازنده":
        creator = os.getenv("CREATOR_NAME", "مهدی").strip()
        channel = os.getenv("CHANNEL_ID", "").strip()
        extra = f"\n📢 کانال رسمی: {channel}" if channel else ""
        return await reply(f"🛠 سازنده ربات: {creator}{extra}")

    # ---------- وب‌سرویس سرگرمی (لیست + دستورات تک‌تک) ----------
    if t in ("لیست سرگرمی", "لیست سرگرمی ها", "لیست سرگرمی‌ها", "سرگرمی", "سرگرمی ها", "سرگرمی‌ها", "منوی سرگرمی"):
        return await reply(build_fun_list_text())

    if t.startswith("سرگرمی "):
        sub_key = t[len("سرگرمی "):].strip().lower()
        fun_item = FUN_ALIAS_MAP.get(sub_key)
        if fun_item:
            try:
                ans = await asyncio.to_thread(ask_fun_api, fun_item["key"], fun_item["slugs"])
                if ans:
                    return await reply(f"{fun_item['icon']} {fun_item['title']}\n{DIV}\n{ans}")
                return await reply(f"⚠️ پاسخی برای «{fun_item['title']}» از وب‌سرویس دریافت نشد.")
            except Exception as e:
                print(f"[FUN ERR] ({fun_item['key']}): {e}", flush=True)
                return await reply("⚠️ وب‌سرویس سرگرمی موقتاً پاسخ نداد.")
        elif sub_key:
            try:
                ans = await asyncio.to_thread(ask_fun_api, sub_key, (sub_key,))
                if ans:
                    return await reply(f"🎭 {sub_key}\n{DIV}\n{ans}")
                return await reply("⚠️ این دسته در وب‌سرویس سرگرمی پیدا نشد؛ برای دیدن دستورات بنویسید: لیست سرگرمی")
            except Exception as e:
                print(f"[FUN ERR] ({sub_key}): {e}", flush=True)
                return await reply("⚠️ وب‌سرویس سرگرمی موقتاً پاسخ نداد.")

    fun_direct = FUN_ALIAS_MAP.get(t.lower())
    if fun_direct:
        try:
            ans = await asyncio.to_thread(ask_fun_api, fun_direct["key"], fun_direct["slugs"])
            if ans:
                return await reply(f"{fun_direct['icon']} {fun_direct['title']}\n{DIV}\n{ans}")
            return await reply(f"⚠️ پاسخی برای «{fun_direct['title']}» از وب‌سرویس دریافت نشد.")
        except Exception as e:
            print(f"[FUN ERR] ({fun_direct['key']}): {e}", flush=True)
            return await reply("⚠️ وب‌سرویس سرگرمی موقتاً پاسخ نداد.")

    # ---------- جست‌وجو ----------
    if RE_SEARCH_CATALOG.match(t):
        is_deezer = t.startswith(("سرچ دیزر ", "دیزر "))
        query = RE_SEARCH_CATALOG.sub("", t).strip()
        search_fn, src_label = (search_deezer_music, "Deezer") if is_deezer else (search_itunes_music, "iTunes")
        if not query:
            return await reply("⚠️ نام آهنگ را بعد از دستور بنویسید.")
        results = await asyncio.to_thread(search_fn, query, 5)
        if not results:
            return await reply(f"✕ نتیجه‌ای در {src_label} برای «{query}» پیدا نشد.")

        player.last_search[user_guid] = results
        first = results[0]
        lines = [f"🔎 نتایج {src_label} برای «{query}»", DIV]
        lines.extend([f"{r['id']}. {r['title']}" for r in results])
        lines.append(f"{DIV}\n⏳ در حال دانلود نتیجه ۱: {first['title']}")
        await reply("\n".join(lines))
        try:
            track = await run_download_with_timeout(download_audio, first.get("title") or query)
            await play_track_file(client, chat_guid, reply, track.get("file"), first.get("title") or track.get("title") or query, track.get("duration") or first.get("duration") or 0, source=src_label)
        except Exception as e:
            await reply(f"✕ خطا در دانلود ({src_label}): {e}")
        return

    if RE_SEARCH_GOOGLE.match(t):
        query = RE_SEARCH_GOOGLE.sub("", t).strip()
        if not query:
            return await reply("⚠️ نام آهنگ را بعد از «سرچ گوگل» بنویسید.")
        await reply(f"🌐 در حال جست‌وجوی سریع برای «{query}» ...")
        try:
            results = await asyncio.to_thread(search_google_web_music, query, 5)
            if not results:
                return await reply(f"✕ نتیجه‌ای برای «{query}» پیدا نشد.")
            player.last_search[user_guid] = results
            lines = [f"🌐 نتایج جست‌وجو برای «{query}»", DIV]
            for r in results:
                dom = urllib.parse.urlparse(r.get("url") or "").netloc.replace("www.", "")
                tag = f" ({dom})" if dom else ""
                lines.append(f"{r['id']}. {r['title']}{tag}")
            lines.append(f"{DIV}\n💡 برای دانلود و پخش 320k، شماره نتیجه را ارسال کنید.")
            await reply("\n".join(lines))
        except Exception as e:
            await reply(f"✕ خطا در سرچ گوگل: {e}")
        return

    if t.startswith("سرچ یوتیوب "):
        query = t[len("سرچ یوتیوب "):].strip()
        if not query:
            return await reply("⚠️ نام آهنگ را بعد از «سرچ یوتیوب» بنویسید.")
        await reply(f"🎬 در حال جست‌وجو در یوتیوب برای «{query}» ...")
        results = await asyncio.to_thread(search_youtube_music, query, 5)
        if not results:
            return await reply(f"✕ نتیجه‌ای در یوتیوب برای «{query}» پیدا نشد.")
        player.last_search[user_guid] = results
        lines = [f"🎬 نتایج یوتیوب برای «{query}»", DIV]
        for r in results:
            dur = format_time(r.get("duration") or 0) if r.get("duration") else "--:--"
            lines.append(f"{r['id']}. {r['title']} ({dur})")
        lines.append(f"{DIV}\n💡 برای دانلود و پخش، شماره نتیجه را ارسال کنید.")
        return await reply("\n".join(lines))

    if RE_SEARCH_8D.match(t):
        query = RE_SEARCH_8D.sub("", t).strip()
        if not query:
            return await reply("⚠️ نام آهنگ را بعد از «سرچ D8» بنویسید.")
        await reply(f"🎧 در حال جست‌وجوی 8D برای «{query}» ...")
        try:
            results = await asyncio.to_thread(search_8d_music, query, 5, 1)
            if not results:
                return await reply(f"✕ نتیجه‌ای برای «{query}» پیدا نشد.")
            player.last_search[user_guid] = results
            lines = [f"🎧 نتایج 8D برای «{query}»", DIV]
            for r in results:
                dur = format_time(r.get("duration") or 0) if r.get("duration") else "--:--"
                lines.append(f"{r['id']}. {r['title']} ({dur})")
            lines.append(f"{DIV}\n💡 برای پخش هشت‌بعدی، شماره نتیجه را ارسال کنید.")
            await reply("\n".join(lines))
        except Exception as e:
            await reply(f"✕ خطا در سرچ 8D: {e}")
        return

    if RE_SEARCH_GENERAL.match(t):
        query = RE_SEARCH_GENERAL.sub("", t).strip()
        if not query:
            return await reply("⚠️ نام آهنگ را بعد از دستور بنویسید.")
        results = []
        try:
            results = await asyncio.to_thread(search_parssource_music, query, 5, 1, False)
        except Exception:
            pass
        if not results:
            results = await asyncio.to_thread(google_search_music, query, 5)
        if not results:
            return await reply(f"✕ آهنگی با نام «{query}» پیدا نشد.")
        player.last_search[user_guid] = results
        first = results[0]
        await reply(f"✦ پیدا شد: {first['title']}\n⏳ در حال دانلود با بالاترین کیفیت (320k) ...")
        try:
            dl_target = first.get("url") if first.get("source") in ("Parssource", "YouTube", "GFw Music") else (first.get("title") or query)
            track = await run_download_with_timeout(download_audio, dl_target, None, first.get("title") or query)
            await play_track_file(client, chat_guid, reply, track.get("file"), first.get("title") or track.get("title") or query, track.get("duration") or first.get("duration") or 0, source=track.get("source") or first.get("source") or "Music")
        except Exception as e:
            await reply(f"✕ خطا در پخش آهنگ: {e}")
        return

    # ---------- انتخاب شماره نتیجه ----------
    if t.isdigit() and user_guid in player.last_search:
        idx = int(t) - 1
        results = player.last_search[user_guid]
        if 0 <= idx < len(results):
            item = results[idx]
            await reply(f"⏳ در حال دانلود و پخش:\n🎼 {item['title']}")
            try:
                src_name = item.get("source") or "YouTube"
                item_url = item.get("url") or ""
                is_8d_item = bool(item.get("is_8d"))
                if is_8d_item:
                    term = (item_url or item.get("title")) if (src_name in ("Parssource", "Parssource smusic", "YouTube") or ".mp3" in item_url.lower()) else (item.get("title") or item_url)
                    track = await run_download_with_timeout(download_8d_audio, term)
                    display_title = item.get("title") or track.get("title") or term
                    if "(8d)" not in display_title.lower():
                        display_title = f"{display_title} (8D)"
                    play_source = "8D Audio"
                elif src_name == "Google":
                    track = await run_download_with_timeout(download_from_google_result, item_url, item.get("title") or "", item.get("query") or "")
                    display_title = track.get("title") or item.get("title") or item.get("query") or "Google"
                    play_source = track.get("source") or "Google"
                elif src_name in ("Parssource", "Parssource smusic", "YouTube", "GFw Music") and item_url:
                    track = await run_download_with_timeout(download_audio, item_url, None, item.get("title"))
                    display_title = item.get("title") or track.get("title") or item_url
                    play_source = track.get("source") or src_name
                else:
                    term = item.get("title") or item_url
                    track = await run_download_with_timeout(download_audio, term)
                    display_title = item.get("title") or track.get("title") or term
                    play_source = track.get("source") or src_name
                await play_track_file(client, chat_guid, reply, track.get("file"), display_title, track.get("duration") or item.get("duration") or 0, source=play_source)
            except Exception as e:
                await reply(f"✕ خطا در دانلود و پخش: {e}")
        return

    # ---------- تنظیم ارسال فایل آهنگ ----------
    if t == "فایل آهنگ خاموش":
        SEND_AUDIO_FILE[chat_guid] = False
        return await reply("🔇 ارسال فایل MP3 در این گروه غیرفعال شد.")
    if t == "فایل آهنگ روشن":
        SEND_AUDIO_FILE[chat_guid] = True
        return await reply("🔊 ارسال فایل MP3 در این گروه فعال شد.")

    # ---------- پخش با ریپلای ----------
    if t == "پخش" and replied_msg:
        await reply("⏳ در حال بررسی پیام ریپلای‌شده ...")
        try:
            rmsg = await fetch_replied_message(client, chat_guid, replied_msg)
            if not rmsg:
                return await reply("✕ پیام ریپلای‌شده دریافت نشد.")
            file_inline = rmsg.get("file_inline")
            if isinstance(file_inline, dict) and file_inline.get("file_id"):
                dl_dir = Path("downloads")
                dl_dir.mkdir(exist_ok=True)
                orig_name = file_inline.get("file_name") or f"reply_{replied_msg}.mp3"
                save_path = dl_dir / orig_name
                try:
                    await asyncio.wait_for(client.download(file_inline, save_as=str(save_path)), timeout=30)
                except Exception:
                    await asyncio.wait_for(client.download_file(file_inline, str(save_path)), timeout=30)
                if not save_path.exists() or save_path.stat().st_size == 0:
                    return await reply("✕ دانلود فایل صوتی ریپلای‌شده ناموفق بود.")
                return await play_track_file(client, chat_guid, reply, save_path, Path(orig_name).stem, int(file_inline.get("time") or 0), source="Rubika")

            rtext = (rmsg.get("text") or "").strip()
            if rtext:
                url = extract_first_url(rtext)
                if url and is_spotify_url(url):
                    await reply("🎧 در حال دانلود مستقیم از اسپاتیفای ...")
                    track = await run_download_with_timeout(download_spotify_audio, url)
                    return await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or "Spotify", track.get("duration") or 0, source="Spotify")
                if url and is_youtube_url(url):
                    await reply("🎬 در حال دانلود مستقیم از یوتیوب ...")
                    track = await run_download_with_timeout(download_audio, url)
                    return await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or "YouTube", track.get("duration") or 0, source=track.get("source") or "YouTube")
                await reply(f"⏳ در حال جست‌وجو و دانلود: «{rtext}»")
                track = await run_download_with_timeout(download_audio, rtext)
                return await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or rtext, track.get("duration") or 0, source=track.get("source") or "Music")

            return await reply("⚠️ پیام ریپلای‌شده شامل فایل صوتی، لینک یا نام آهنگ نیست.")
        except Exception as e:
            return await reply(f"✕ خطا در پخش ریپلای: {e}")

    # ---------- پخش مستقیم اسپاتیفای ----------
    if RE_PLAY_SPOTIFY.match(t):
        query = RE_PLAY_SPOTIFY.sub("", t).strip()
        if not query:
            return await reply("⚠️ نام آهنگ یا لینک اسپاتیفای را بعد از دستور بنویسید.")
        await reply(f"🎧 در حال دانلود مستقیم از اسپاتیفای:\n🎼 {query}")
        try:
            track = await run_download_with_timeout(download_spotify_audio, query)
            await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or query, track.get("duration") or 0, source="Spotify")
        except Exception as e:
            await reply(f"✕ خطا در دانلود از اسپاتیفای: {e}")
        return

    # ---------- پخش مستقیم یوتیوب ----------
    if RE_PLAY_YT.match(t):
        query = RE_PLAY_YT.sub("", t).strip()
        if not query:
            return await reply("⚠️ نام آهنگ یا لینک یوتیوب را بعد از دستور بنویسید.")
        url = extract_first_url(query)
        if url and is_youtube_url(url):
            yt_url, yt_title, yt_dur, fb_query = url, "YouTube", 0, None
            await reply("🎬 در حال دانلود سریع از لینک یوتیوب ...")
        else:
            await reply(f"🎬 در حال جست‌وجو در یوتیوب برای «{query}» ...")
            results = await asyncio.to_thread(search_youtube_music, query, 1)
            if not results:
                yt_url, yt_title, yt_dur, fb_query = query, query, 0, query
                await reply(f"ℹ️ مورد مستقیمی در یوتیوب یافت نشد؛ دانلود از منبع جایگزین برای «{query}» ...")
            else:
                first = results[0]
                yt_url, yt_title, yt_dur, fb_query = first.get("url"), first.get("title") or query, first.get("duration") or 0, query
                await reply(f"✦ پیدا شد: {yt_title}\n⏳ در حال دانلود و پخش 320k ...")
        try:
            track = await run_download_with_timeout(download_audio, yt_url, None, fb_query)
            await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or yt_title, track.get("duration") or yt_dur, source=track.get("source") or "YouTube")
        except Exception as e:
            await reply(f"✕ خطا در دانلود از یوتیوب: {e}")
        return

    # ---------- پخش مستقیم گوگل ----------
    if RE_PLAY_GOOGLE.match(t):
        query = RE_PLAY_GOOGLE.sub("", t).strip()
        if not query:
            return await reply("⚠️ نام آهنگ یا لینک را بعد از «پخش گوگل» بنویسید.")
        url = extract_first_url(query)
        try:
            if url:
                await reply("🌐 در حال بررسی و استخراج مستقیم فایل صوتی ...")
                track = await run_download_with_timeout(download_from_google_result, url, "", query)
                title = track.get("title") or query
            else:
                await reply(f"🌐 در حال جست‌وجوی سریع برای «{query}» ...")
                results = await asyncio.to_thread(search_google_web_music, query, 5)
                if not results:
                    return await reply(f"✕ نتیجه‌ای برای «{query}» پیدا نشد.")
                player.last_search[user_guid] = results
                first = results[0]
                dom = urllib.parse.urlparse(first.get("url") or "").netloc.replace("www.", "")
                tag = f" ({dom})" if dom else ""
                await reply(f"✦ پیدا شد: {first['title']}{tag}\n⏳ در حال دانلود مستقیم 320k ...")
                track = await run_download_with_timeout(download_first_from_google_results, results, query)
                title = track.get("title") or first.get("title") or query
            await play_track_file(client, chat_guid, reply, track.get("file"), title, track.get("duration") or 0, source=track.get("source") or "Google")
        except Exception as e:
            await reply(f"✕ خطا در پخش گوگل: {e}")
        return

    # ---------- پخش مستقیم 8D ----------
    if RE_PLAY_8D.match(t):
        query = RE_PLAY_8D.sub("", t).strip()
        if not query:
            return await reply("⚠️ نام آهنگ را بعد از «پخش 8D» بنویسید.")
        await reply(f"🎧 در حال آماده‌سازی نسخه 8D برای «{query}» ...")
        try:
            track = await run_download_with_timeout(download_8d_audio, query)
            await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or f"{query} (8D)", track.get("duration") or 0, source="8D Audio")
        except Exception as e:
            await reply(f"✕ خطا در پخش 8D: {e}")
        return

    # ---------- پخش عمومی ----------
    if t.startswith("پخش "):
        query = t[4:].strip()
        if not query:
            return await reply("⚠️ نام آهنگ یا لینک را بعد از «پخش» بنویسید.")
        try:
            url = extract_first_url(query)
            if url and is_spotify_url(url):
                await reply("🎧 در حال دانلود مستقیم از اسپاتیفای ...")
                track = await run_download_with_timeout(download_spotify_audio, url)
                await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or "Spotify", track.get("duration") or 0, source="Spotify")
            elif url and is_youtube_url(url):
                await reply("🎬 در حال دانلود سریع از یوتیوب ...")
                track = await run_download_with_timeout(download_audio, url)
                await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or "YouTube", track.get("duration") or 0, source=track.get("source") or "YouTube")
            else:
                await reply(f"⏳ در حال جست‌وجو و دانلود 320k: «{query}»")
                track = await run_download_with_timeout(download_audio, query)
                await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or query, track.get("duration") or 0, source=track.get("source") or "Music")
        except Exception as e:
            await reply(f"✕ خطا در دانلود و پخش: {e}")
        return

    if t == "موزیک رندوم":
        q = random.choice(["محسن چاوشی", "شادمهر عقیلی", "حامیم", "آرون افشار", "موزیک پاپ جدید ایرانی"])
        await reply(f"🎲 انتخاب تصادفی: «{q}»\n⏳ در حال دانلود و پخش ...")
        try:
            track = await run_download_with_timeout(download_audio, q)
            await play_track_file(client, chat_guid, reply, track.get("file"), track.get("title") or q, track.get("duration") or 0, source=track.get("source") or "Random")
        except Exception as e:
            await reply(f"✕ خطا در پخش تصادفی: {e}")
        return

    # ---------- کنترل پخش ----------
    if t == "مکث":
        player.paused = True
        return await reply("⏸ پخش به حالت مکث درآمد.")
    if t == "ادامه":
        player.paused = False
        return await reply("▶️ پخش ادامه یافت.")
    if t in ("توقف", "اتمام", "استپ", "قطع", "/stop"):
        stopped = await stop_playback(chat_guid)
        return await reply("⏹ پخش متوقف شد." if stopped else "ℹ️ در حال حاضر آهنگی پخش نمی‌شود.")
    if t == "بعدی":
        if not player.queue:
            return await reply("ℹ️ صف پخش خالی است.")
        if player.current:
            player.history.append(player.current)
        nxt = player.queue.pop(0)
        if nxt.get("file") and os.path.exists(nxt["file"]):
            return await play_track_file(client, chat_guid, reply, nxt["file"], nxt.get("title") or "بعدی", nxt.get("duration") or 0, source=nxt.get("source") or "Queue")
        player.current = nxt
        return await reply(f"⏭ آهنگ بعدی: {nxt['title']}")
    if t == "قبلی":
        if not player.history:
            return await reply("ℹ️ تاریخچه پخش خالی است.")
        prev_t = player.history.pop()
        if prev_t.get("file") and os.path.exists(prev_t["file"]):
            return await play_track_file(client, chat_guid, reply, prev_t["file"], prev_t.get("title") or "قبلی", prev_t.get("duration") or 0, source=prev_t.get("source") or "History")
        player.current = prev_t
        return await reply(f"⏮ برگشت به: {prev_t['title']}")
    if t == "از اول":
        if player.current and chat_guid in ACTIVE_TASKS:
            await reply("🔄 در حال پخش مجدد از ابتدا ...")
            await restart_with_effects(client, chat_guid, reply, explicit_seek=0)
            return
        player.position = 0
        return await reply("🔄 موقعیت پخش به ابتدا بازگشت.")
    if t.startswith(("جلو ", "عقب ")):
        nums = RE_DIGITS.findall(t)
        sec = int(nums[0]) if nums else 10
        state = ACTIVE_TASKS.get(chat_guid, {})
        cur_pos = int((player.position or 0) + ((time.time() - state["start_time"]) if state.get("start_time") else 0))
        new_pos = (cur_pos + sec) if t.startswith("جلو ") else max(0, cur_pos - sec)
        if player.current and chat_guid in ACTIVE_TASKS:
            await reply(f"{'⏩' if t.startswith('جلو ') else '⏪'} جابه‌جایی به {format_time(new_pos)} ...")
            await restart_with_effects(client, chat_guid, reply, explicit_seek=new_pos)
            return
        player.position = new_pos
        return await reply(f"✓ زمان پخش روی {format_time(new_pos)} تنظیم شد.")
    if t == "صف پخش":
        if not player.queue:
            return await reply("ℹ️ صف پخش خالی است.")
        items = "\n".join(f"{i + 1}. {x['title']}" for i, x in enumerate(player.queue))
        return await reply(f"📜 صف پخش ({len(player.queue)})\n{DIV}\n{items}")
    if t == "تاریخچه پخش":
        if not player.history:
            return await reply("ℹ️ تاریخچه پخش خالی است.")
        items = "\n".join(f"{i + 1}. {x['title']}" for i, x in enumerate(player.history[-10:]))
        return await reply(f"🕒 تاریخچه پخش\n{DIV}\n{items}")
    if t.startswith("حذف از صف "):
        nums = RE_DIGITS.findall(t)
        if nums and 0 <= int(nums[0]) - 1 < len(player.queue):
            rem = player.queue.pop(int(nums[0]) - 1)
            return await reply(f"🗑 از صف حذف شد: {rem['title']}")
        return await reply("⚠️ شماره واردشده در صف معتبر نیست.")
    if t == "پاک کردن صف":
        player.queue.clear()
        return await reply("🧹 صف پخش پاک‌سازی شد.")
    if t == "پخش تصادفی":
        player.shuffle = not player.shuffle
        if player.shuffle:
            random.shuffle(player.queue)
        return await reply(f"🔀 پخش تصادفی: {'روشن ✅' if player.shuffle else 'خاموش ❌'}")
    if t == "تکرار آهنگ":
        player.repeat = "track"
        return await reply("🔂 تکرار تک‌آهنگ فعال شد.")
    if t == "تکرار لیست":
        player.repeat = "list"
        return await reply("🔁 تکرار لیست فعال شد.")
    if t == "لغو تکرار":
        player.repeat = "off"
        return await reply("✓ حالت تکرار خاموش شد.")

    # ---------- اکولایزر و تنظیمات صدا ----------
    if t.startswith("ولوم "):
        nums = RE_DIGITS.findall(t)
        if nums:
            player.volume = max(1, min(200, int(nums[0])))
            if player.current and chat_guid in ACTIVE_TASKS:
                await reply(f"🔊 اعمال ولوم {player.volume}% ...")
                await restart_with_effects(client, chat_guid, reply)
                return
            return await reply(f"🔊 ولوم روی {player.volume}% تنظیم شد.")
    if t.startswith("سرعت "):
        nums = RE_FLOAT.findall(t)
        if nums:
            player.speed = max(1.0, min(5.0, float(nums[0])))
            if player.current and chat_guid in ACTIVE_TASKS:
                await reply(f"⏩ اعمال سرعت {player.speed}x ...")
                await restart_with_effects(client, chat_guid, reply)
                return
            return await reply(f"⏩ سرعت پخش روی {player.speed}x تنظیم شد.")
    if t.startswith("بیس "):
        nums = RE_DIGITS.findall(t)
        if nums:
            player.bass = max(0, min(100, int(nums[0])))
            if player.current and chat_guid in ACTIVE_TASKS:
                await reply(f"🥁 اعمال بیس {player.bass}% ...")
                await restart_with_effects(client, chat_guid, reply)
                return
            return await reply(f"🥁 بیس روی {player.bass}% تنظیم شد.")
    if RE_TREBLE.match(t):
        nums = RE_DIGITS.findall(t)
        if not nums:
            return await reply(f"✨ تریبل فعلی: {player.treble}%\n💡 نمونه: تریبل 50 (بین 0 تا 100)")
        player.treble = max(0, min(100, int(nums[0])))
        if player.current and chat_guid in ACTIVE_TASKS:
            await reply(f"✨ اعمال تریبل {player.treble}% ...")
            await restart_with_effects(client, chat_guid, reply)
            return
        return await reply(f"✨ تریبل روی {player.treble}% تنظیم شد.")
    if t.startswith("کیفیت "):
        nums = RE_DIGITS.findall(t)
        if nums:
            q = int(nums[0])
            if q not in (128, 192, 256, 320):
                return await reply("⚠️ کیفیت مجاز فقط 128، 192، 256 یا 320 است.")
            player.quality = q
            if player.current and chat_guid in ACTIVE_TASKS:
                await reply(f"🎧 اعمال کیفیت {player.quality}kbps ...")
                await restart_with_effects(client, chat_guid, reply)
                return
            return await reply(f"🎧 کیفیت خروجی روی {player.quality}kbps تنظیم شد.")
    if t == "ریست صدا":
        player.volume, player.speed, player.bass, player.treble, player.quality = 100, 1.0, 0, 0, 320
        if player.current and chat_guid in ACTIVE_TASKS:
            await reply("♻️ تنظیمات اکولایزر ریست و اعمال شد.")
            await restart_with_effects(client, chat_guid, reply)
            return
        return await reply("♻️ تنظیمات اکولایزر به حالت استاندارد (320kbps) بازگشت.")

    # ---------- لیست شخصی ----------
    if t in ("لیست 1", "لیست 2", "لیست 3") and replied_msg:
        slot = t.split()[1]
        db.data["playlists"].setdefault(user_guid, {"1": [], "2": [], "3": []})[slot].append(str(replied_msg))
        db.save()
        return await reply(f"✓ با موفقیت به لیست {slot} اضافه شد.")
    if t == "نمایش لیست":
        user_pl = db.data["playlists"].get(user_guid, {"1": [], "2": [], "3": []})
        msg = "\n".join(f"◉ لیست {k}: {len(v)} آهنگ" for k, v in user_pl.items())
        return await reply(f"📂 لیست‌های شخصی شما\n{DIV}\n{msg}")
    if t.startswith("پاک لیست "):
        slot = t.split()[-1]
        if slot in ("1", "2", "3"):
            db.data["playlists"].setdefault(user_guid, {"1": [], "2": [], "3": []})[slot] = []
            db.save()
            return await reply(f"🗑 لیست {slot} پاک‌سازی شد.")

    # ---------- مسابقه حدس آهنگ ----------
    if t.startswith("شروع مسابقه"):
        nums = RE_DIGITS.findall(t)
        rounds = int(nums[0]) if nums else 5
        player.game = {"active": True, "rounds": rounds, "answer": "نمونه", "hint": "شروع با حرف ن"}
        return await reply(f"🏆 مسابقه حدس آهنگ ({rounds} راند) آغاز شد!\n✨ هر پاسخ صحیح: +۳ امتیاز")
    if t == "راهنمایی" and player.game["active"]:
        return await reply(f"💡 راهنمایی: {player.game['hint']}")
    if t == "امتیاز مسابقه":
        scores = sorted(db.data["game_scores"].items(), key=lambda x: x[1], reverse=True)
        msg = "\n".join(f"{i + 1}. {k} — {v} امتیاز" for i, (k, v) in enumerate(scores[:10])) or "هنوز امتیازی ثبت نشده است."
        return await reply(f"🏅 جدول امتیازات\n{DIV}\n{msg}")
    if t == "پایان مسابقه":
        player.game["active"] = False
        return await reply("🏁 مسابقه به پایان رسید.")
    if player.game["active"] and player.game["answer"] and player.game["answer"] in t:
        db.data["game_scores"][user_guid] = db.data["game_scores"].get(user_guid, 0) + 3
        db.save()
        player.game["active"] = False
        return await reply("🎉 پاسخ صحیح بود! +۳ امتیاز ثبت شد.")

    # ---------- ویس‌چت ----------
    if t == "کال":
        try:
            res = await client.create_group_voice_chat(chat_guid)
            vc_id = extract_voice_chat_id(res)
            player.voice_chat_id = vc_id
            return await reply(f"🎤 ویس‌چت گروه ایجاد شد.\n🆔 شناسه: {vc_id}")
        except Exception as e:
            return await reply(f"✕ خطا در ایجاد ویس‌چت: {e}")

    if t in ("جوین", "جوین کال"):
        try:
            vc_id = player.voice_chat_id or extract_voice_chat_id(await client.get_group_info(chat_guid))
            player.voice_chat_id = vc_id
            if not vc_id:
                return await reply("⚠️ ویس‌چت فعالی یافت نشد؛ ابتدا دستور «کال» را ارسال کنید.")
            if player.current and player.current.get("file") and os.path.exists(player.current["file"]):
                player.vc_conn = await asyncio.wait_for(
                    client.voice_chat_player(chat_guid, Path(player.current["file"])),
                    timeout=20,
                )
                return await reply("✓ اتصال به ویس‌چت برقرار و پخش آغاز شد.")
            return await reply("ℹ️ ویس‌چت آماده است؛ برای شروع پخش بنویسید: پخش + نام آهنگ")
        except Exception as e:
            return await reply(f"✕ خطا در اتصال به ویس‌چت: {e}")

    if t in ("خروج", "خروج از کال", "لفت کال"):
        try:
            await stop_playback(chat_guid)
            vc_id = player.voice_chat_id or extract_voice_chat_id(await client.get_group_info(chat_guid))
            if vc_id:
                await client.leave_group_voice_chat(chat_guid, vc_id)
                player.voice_chat_id = None
                return await reply("👋 ربات از ویس‌چت خارج شد.")
            return await reply("⏹ پخش متوقف شد (ویس‌چت فعالی برای خروج ثبت نشده بود).")
        except Exception as e:
            return await reply(f"✕ خطا در خروج از ویس‌چت: {e}")

    if t in ("قطع کال", "لغو کال"):
        try:
            if not player.voice_chat_id:
                return await reply("ℹ️ ویس‌چت فعالی ثبت نشده است.")
            await client.discard_voice_chat(chat_guid, player.voice_chat_id)
            player.voice_chat_id = None
            return await reply("🛑 ویس‌چت گروه بسته شد.")
        except Exception as e:
            return await reply(f"✕ خطا در بستن ویس‌چت: {e}")

    if t in ("میوت همه", "آنمیوت همه"):
        return await reply(f"🎤 دستور «{t}» ثبت شد.")

    # ---------- ضد لینک (حذف لینک) ----------
    if t in ("حذف لینک روشن", "ضد لینک روشن", "قفل لینک روشن"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        set_anti_link_enabled(chat_guid, True)
        return await reply("🛡 سیستم حذف لینک فعال شد؛ لینک‌های ارسالی کاربران عادی به‌صورت خودکار حذف می‌شوند.")
    if t in ("حذف لینک خاموش", "ضد لینک خاموش", "قفل لینک خاموش"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        set_anti_link_enabled(chat_guid, False)
        return await reply("🔓 سیستم حذف لینک غیرفعال شد.")
    if t in ("وضعیت حذف لینک", "حذف لینک"):
        state_fa = "فعال 🛡" if is_anti_link_enabled(chat_guid) else "غیرفعال 🔓"
        return await reply(f"🔗 وضعیت حذف لینک در این گروه: {state_fa}\n💡 دستورات: حذف لینک روشن / حذف لینک خاموش")

    # ---------- سخنگو هوشمند (api-speaker.php) ----------
    if t in ("سخنگو روشن", "روشن کردن سخنگو"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        cfg = update_speaker_config(chat_guid, enabled=True)
        mode_fa = "باادب 😊" if cfg["mode"] == "polite" else "بی‌ادب 😈"
        res_fa = "روشن" if cfg["restric"] else "خاموش"
        return await reply(f"🗣 سخنگو گروه فعال شد!\n◉ حالت: {mode_fa}\n◉ سانسور: {res_fa}")

    if t in ("سخنگو خاموش", "خاموش کردن سخنگو"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        update_speaker_config(chat_guid, enabled=False)
        return await reply("🔇 سخنگو خودکار گروه خاموش شد.")

    if t in ("سخنگو باادب", "سخنگو با ادب"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        update_speaker_config(chat_guid, mode="polite")
        return await reply("😊 حالت سخنگو روی «باادب» (polite) تنظیم شد.")

    if t in ("سخنگو بی‌ادب", "سخنگو بی ادب"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        update_speaker_config(chat_guid, mode="rude")
        return await reply("😈 حالت سخنگو روی «بی‌ادب» (rude) تنظیم شد.")

    if t in ("سانسور سخنگو روشن", "سخنگو سانسور روشن"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        update_speaker_config(chat_guid, restric=True)
        return await reply("🔒 سانسور سخنگو فعال شد (restric: true).")

    if t in ("سانسور سخنگو خاموش", "سخنگو سانسور خاموش"):
        if not (is_owner(user_guid) or db.is_admin(user_guid)):
            return await reply("⛔️ این دستور فقط برای ادمین‌ها و مالک گروه مجاز است.")
        update_speaker_config(chat_guid, restric=False)
        return await reply("🔓 سانسور سخنگو غیرفعال شد (restric: false).")

    if t in ("وضعیت سخنگو", "سخنگو"):
        cfg = get_speaker_config(chat_guid)
        en_fa = "فعال 🟢" if cfg["enabled"] else "خاموش 🔴"
        mode_fa = "باادب (polite)" if cfg["mode"] == "polite" else "بی‌ادب (rude)"
        res_fa = "روشن 🔒" if cfg["restric"] else "خاموش 🔓"
        return await reply(
            f"🗣 وضعیت سخنگو\n{DIV}\n"
            f"◉ پاسخ خودکار: {en_fa}\n"
            f"◉ حالت: {mode_fa}\n"
            f"◉ سانسور: {res_fa}\n"
            f"{DIV}\n"
            f"💡 دستورات:\nسخنگو روشن / خاموش\nسخنگو باادب / بی‌ادب\nسانسور سخنگو روشن / خاموش\nبگو + متن"
        )

    m_sp = RE_SPEAKER_MANUAL.match(t)
    if m_sp:
        prompt_text = m_sp.group(1).strip()
        if prompt_text:
            cfg = get_speaker_config(chat_guid)
            try:
                ans = await asyncio.to_thread(ask_speaker_api, prompt_text, cfg["mode"], cfg["restric"])
                if ans:
                    return await reply(ans)
                return await reply("⚠️ پاسخی از وب‌سرویس سخنگو دریافت نشد.")
            except Exception as e:
                print(f"[SPEAKER ERR] {e}", flush=True)
                return await reply("⚠️ وب‌سرویس سخنگو موقتاً پاسخ نداد.")

    # ---------- مدیریت (مالک و ادمین) ----------
    if t == "تغییر وضعیت" and db.is_admin(user_guid):
        db.data["active"] = not db.data["active"]
        db.save()
        return await reply(f"⚙️ وضعیت ربات: {'فعال 🟢' if db.data['active'] else 'غیرفعال 🔴'}")
    if t in ("فعال", "روشن") and is_owner(user_guid):
        db.data["active"] = True
        db.save()
        return await reply("✓ ربات روشن و فعال شد 🟢")
    if t in ("غیرفعال", "خاموش") and is_owner(user_guid):
        db.data["active"] = False
        db.save()
        return await reply("✓ ربات خاموش شد 🔴")
    if t == "تنظیم تارگت" and is_owner(user_guid):
        db.data["target_group"] = chat_guid
        db.save()
        return await reply("🎯 این گروه به‌عنوان گروه هدف (تارگت) ثبت شد.")
    if t == "تارگت من" and is_owner(user_guid):
        return await reply(f"🎯 تارگت فعلی:\n{db.data.get('target_group') or 'تنظیم نشده'}")
    if t == "ادمین" and is_owner(user_guid):
        target = await get_replied_user_guid(client, chat_guid, replied_msg)
        if not target:
            return await reply("⚠️ روی پیام کاربر ریپلای کنید و بنویسید: ادمین")
        if any(str(a).lower() == str(target).lower() for a in db.data["admins"]):
            return await reply("ℹ️ این کاربر از قبل ادمین است.")
        db.data["admins"].append(target)
        db.save()
        return await reply(f"🛡 کاربر به لیست ادمین‌ها اضافه شد:\n{target}")
    if t == "لغو ادمین" and is_owner(user_guid):
        target = await get_replied_user_guid(client, chat_guid, replied_msg)
        if not target:
            return await reply("⚠️ روی پیام کاربر ریپلای کنید و بنویسید: لغو ادمین")
        before = len(db.data["admins"])
        db.data["admins"] = [a for a in db.data["admins"] if str(a).lower() != str(target).lower()]
        db.save()
        return await reply(f"✓ دسترسی ادمین لغو شد:\n{target}" if len(db.data["admins"]) < before else "ℹ️ این کاربر در لیست ادمین‌ها نبود.")
    if t == "لیست ادمین" and db.is_admin(user_guid):
        admins = "\n".join(f"• {a}" for a in db.data["admins"]) or "خالی"
        return await reply(f"🛡 لیست ادمین‌ها\n{DIV}\n{admins}")
    if t == "ویژه" and is_owner(user_guid):
        target = await get_replied_user_guid(client, chat_guid, replied_msg)
        if not target:
            return await reply("⚠️ روی پیام کاربر ریپلای کنید و بنویسید: ویژه")
        if any(str(v).lower() == str(target).lower() for v in db.data["vips"]):
            return await reply("ℹ️ این کاربر از قبل ویژه است.")
        db.data["vips"].append(target)
        db.save()
        return await reply(f"⭐ کاربر به لیست ویژه اضافه شد:\n{target}")
    if t == "حذف ویژه" and is_owner(user_guid):
        target = await get_replied_user_guid(client, chat_guid, replied_msg)
        if not target:
            return await reply("⚠️ روی پیام کاربر ریپلای کنید و بنویسید: حذف ویژه")
        before = len(db.data["vips"])
        db.data["vips"] = [v for v in db.data["vips"] if str(v).lower() != str(target).lower()]
        db.save()
        return await reply(f"✓ کاربر از لیست ویژه حذف شد:\n{target}" if len(db.data["vips"]) < before else "ℹ️ این کاربر در لیست ویژه نبود.")
    if t == "لیست ویژه" and is_owner(user_guid):
        vips = "\n".join(f"• {v}" for v in db.data["vips"]) or "خالی"
        return await reply(f"⭐ لیست کاربران ویژه\n{DIV}\n{vips}")
    if t == "انتقال مالکیت" and is_owner(user_guid):
        target = await get_replied_user_guid(client, chat_guid, replied_msg)
        if not target:
            return await reply("⚠️ روی پیام کاربر ریپلای کنید و بنویسید: انتقال مالکیت")
        db.data["pending_owner"] = target
        db.save()
        return await reply(f"👑 درخواست انتقال مالکیت ثبت شد برای:\n{target}\n\nبرای نهایی‌سازی بنویسید: تایید انتقال")
    if t == "تایید انتقال" and is_owner(user_guid):
        pending = db.data.get("pending_owner")
        if not pending:
            return await reply("ℹ️ درخواست انتقال مالکیتی ثبت نشده است.")
        db.data["owner_guid"] = pending
        db.data["pending_owner"] = None
        db.save()
        return await reply(f"👑 مالکیت با موفقیت منتقل شد به:\n{pending}")
    if t == "ویس روشن" and is_owner(user_guid):
        db.data["owner_voice"]["enabled"] = True
        db.save()
        return await reply("✓ ویس مالک روشن شد.")
    if t == "ویس خاموش" and is_owner(user_guid):
        db.data["owner_voice"]["enabled"] = False
        db.save()
        return await reply("✓ ویس مالک خاموش شد.")

    # ---------- پاسخ خودکار سخنگو برای پیام‌های عادی گروه ----------
    sp_cfg = get_speaker_config(chat_guid)
    if (
        sp_cfg["enabled"]
        and 1 <= len(t) <= 300
        and not t.isdigit()
        and not RE_LINK_DETECT.search(t)
    ):
        now_mono = time.monotonic()
        if (now_mono - SPEAKER_COOLDOWN.get(chat_guid, 0.0)) >= 1.5:
            SPEAKER_COOLDOWN[chat_guid] = now_mono
            try:
                ans = await asyncio.to_thread(ask_speaker_api, t, sp_cfg["mode"], sp_cfg["restric"])
                if ans:
                    return await reply(ans)
            except Exception as e:
                print(f"[AUTO-SPEAKER ERR] {e}", flush=True)


# ==================== اجرای اصلی و HTTP Polling ====================
if __name__ == "__main__":
    from rubpy import Client

    session_name = os.getenv("SESSION_NAME", "music_bot").strip() or "music_bot"
    restore_session_from_env(session_name)
    client_session_path = resolve_client_session_path(session_name)
    TARGET_GROUP_GUID = os.getenv("TARGET_GROUP_GUID", "").strip()

    async def poll_loop(client):
        global BOT_SELF_GUID
        try:
            me = to_plain_dict(await client.get_me()) or {}
            BOT_SELF_GUID = find_key_recursive(me, ("user_guid", "object_guid"))
            if BOT_SELF_GUID:
                print("[Bot] Self GUID detected.", flush=True)
        except Exception:
            BOT_SELF_GUID = None

        last_ids = {}
        print("Bot is running in HTTP Polling mode...", flush=True)
        while True:
            try:
                chats = []
                if TARGET_GROUP_GUID:
                    chats.append(TARGET_GROUP_GUID)
                elif db.data.get("target_group"):
                    chats.append(db.data["target_group"])
                else:
                    chats_data = to_plain_dict(await client.get_chats()) or {}
                    chat_list = chats_data.get("chats") or chats_data.get("data", {}).get("chats") or []
                    for ch in chat_list[:5]:
                        og = ch.get("object_guid") if isinstance(ch, dict) else None
                        if og and str(og).startswith("g0"):
                            chats.append(og)

                for chat_guid in chats:
                    try:
                        data = to_plain_dict(await client.get_messages(chat_guid, max_id=None, limit=5)) or {}
                        msgs = data.get("messages") or data.get("data", {}).get("messages") or []
                        if not msgs:
                            continue
                        if chat_guid not in last_ids:
                            mids = [str(m.get("message_id")) for m in msgs if isinstance(m, dict) and m.get("message_id")]
                            if mids:
                                last_ids[chat_guid] = max(mids, key=lambda x: int(x) if x.isdigit() else 0)
                            continue

                        for msg in reversed(msgs):
                            if not isinstance(msg, dict):
                                continue
                            mid = str(msg.get("message_id", ""))
                            if not mid:
                                continue
                            prev = last_ids[chat_guid]
                            is_newer = (int(mid) > int(prev)) if (mid.isdigit() and prev.isdigit()) else (mid != prev)
                            if not is_newer:
                                continue
                            last_ids[chat_guid] = mid

                            if mid in SENT_MSG_IDS:
                                continue

                            text = msg.get("text")
                            author = msg.get("author_object_guid") or msg.get("author_guid")
                            if not text:
                                continue

                            is_self_msg = bool(BOT_SELF_GUID and author and str(author).lower() == str(BOT_SELF_GUID).lower())

                            # حذف خودکار لینک کاربران عادی قبل از هر پردازشی
                            if not is_self_msg and is_anti_link_enabled(chat_guid) and RE_LINK_DETECT.search(str(text)):
                                if not (is_creator(author) or is_owner(author) or db.is_admin(author)):
                                    async def _del_link(cg=chat_guid, m_id=mid):
                                        try:
                                            await client.delete_messages(cg, [str(m_id)])
                                        except Exception:
                                            try:
                                                await client.delete_messages(cg, [int(m_id)])
                                            except Exception as del_err:
                                                print(f"[ANTI-LINK ERR] {del_err}", flush=True)
                                    asyncio.create_task(_del_link())
                                    continue

                            # جلوگیری از پاسخ سخنگو به پیام‌های خود ربات (اجازه اجرای دستورات روی سلف)
                            if is_self_msg:
                                t_chk = fa_to_en_digits(text.strip())
                                is_known_cmd = (
                                    t_chk.lower() in FUN_ALIAS_MAP
                                    or t_chk.startswith((
                                        "پخش", "سرچ", "یوتیوب", "اسپاتیفای", "گوگل", "دیزر", "آیتونز",
                                        "شارژ", "لغو شارژ", "اشتراک", "وضعیت", "راهنما", "پینگ", "مقام", "سازنده",
                                        "مکث", "ادامه", "توقف", "بعدی", "قبلی", "از اول", "جلو", "عقب", "صف", "تاریخچه",
                                        "ولوم", "سرعت", "بیس", "تریبل", "تربل", "کیفیت", "ریست",
                                        "کال", "جوین", "خروج", "قطع کال", "لیست", "پاک لیست",
                                        "حذف لینک", "ضد لینک", "قفل لینک", "سخنگو", "سانسور سخنگو", "بگو",
                                        "سرگرمی", "منوی سرگرمی",
                                        "روشن", "خاموش", "فعال", "غیرفعال", "تغییر وضعیت", "تنظیم تارگت", "تارگت",
                                        "ادمین", "لغو ادمین", "ویژه", "حذف ویژه", "فایل آهنگ", "موزیک رندوم",
                                    ))
                                    or t_chk.isdigit()
                                )
                                if not is_known_cmd:
                                    continue

                            async def _run_cmd(cg=chat_guid, r_to=mid, txt=text, auth=author, rmid=msg.get("reply_to_message_id")):
                                async def _reply(content):
                                    res = await client.send_message(cg, content, reply_to_message_id=r_to)
                                    sent_id = (res.get("message_id") if isinstance(res, dict) else getattr(res, "message_id", None))
                                    if sent_id:
                                        SENT_MSG_IDS.append(str(sent_id))
                                    return res
                                try:
                                    await handle_command(_reply, txt, auth, replied_msg=rmid, chat_guid=cg, client=client)
                                except Exception as cmd_err:
                                    print(f"[CMD ERROR] ({txt}): {cmd_err}", flush=True)

                            asyncio.create_task(_run_cmd())
                    except Exception as chat_err:
                        print(f"[CHAT ERROR] {chat_guid}: {chat_err}", flush=True)
            except Exception as e:
                print(f"[POLL ERROR] {e}", flush=True)
            await asyncio.sleep(1.5)

    class KeepAliveHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, format, *args):
            pass

    def start_keep_alive_server():
        port = int(os.getenv("PORT", 10000))
        server = HTTPServer(("0.0.0.0", port), KeepAliveHandler)
        print(f"Keep-Alive server listening on port {port}...", flush=True)
        server.serve_forever()

    async def main():
        async with Client(name=client_session_path) as client:
            await poll_loop(client)

    threading.Thread(target=start_keep_alive_server, daemon=True).start()
    asyncio.run(main())
