#!/usr/bin/env python3
"""Air Alert Overlay for Steam Frame.

Runs ON the headset as a background service. A small head-locked SteamVR overlay
shows Ukraine's two-level alert system for your city:

    green  = all clear
    yellow = drone threat
    red    = missiles / massive attack

Data: alerts.in.ua (alert_level + threats). Settings: the "Air Alert" tab in the
SteamVR dashboard, or http://localhost:8765 in the headset's browser.
Unofficial - always follow official alerts and sirens.
"""
import argparse, ctypes, glob, html, json, math, os, re, shutil, signal, struct, subprocess
import sys, threading, time, wave
IS_WIN = os.name == "nt"
try:
    import fcntl          # Linux
except ImportError:
    fcntl = None
try:
    import msvcrt         # Windows
    import winsound
except ImportError:
    msvcrt = winsound = None
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote, unquote

import requests
from PIL import Image, ImageDraw, ImageFont

try:
    import openvr
except ImportError:  # --preview works without it
    openvr = None

# --- The maintainer edits these two lines ONCE (on github.com) - users never see or type them ---
RELAY_URL = "https://air-alert.bunnyleos.online"       # your CapRover relay, e.g. "https://air-alert.yourdomain.com"
UPDATE_REPO = "FunnyLeos/air-alert"     # your GitHub repo, e.g. "yourname/air-alert" (releases there are the updates)
# ---------------------------------------------------------------------------------------------
__version__ = "1.5.0"                   # bump this when you publish a release (must equal the release tag)

APP_KEY = "airalert.frameoverlay"
SELF = os.path.abspath(__file__)
DIR = os.path.dirname(SELF)
if IS_WIN:
    CONF_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "AirAlertOverlay")
else:
    CONF_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "air-alert-overlay")
CFG_PATH = os.path.join(CONF_DIR, "config.json")
MARKER = os.path.join(CONF_DIR, "pending_update")   # exists while a fresh update is still on probation
CACHE_DIR = os.path.join(os.environ.get("TEMP", "C:\\Windows\\Temp") if IS_WIN else os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "air-alert-overlay")
API = "https://api.alerts.in.ua/v1/alerts/active.json"
CORNERS = ["top-left", "top-right", "bottom-left", "bottom-right"]

DEFAULTS = {
    "server_url": "",                   # your relay server (https://...). Empty = talk to alerts.in.ua directly
    "client_key": "",                   # access key for the relay, if it requires one
    "update_repo": "",                  # GitHub repo (owner/name) whose releases are the updates; set by install.sh
    "token": "",                        # own alerts.in.ua token (only used when server_url is empty)
    "home_oblast": "м. Київ",           # region (picked in the dashboard tab)
    "home_area": None,                  # which part of the region: None/{"kind":"oblast"|"any"|"city"|"raion",...}
    "home_titles": ["м. Київ"],         # extra exact location names that count as "me" (city/raion/hromada)
    "nearby": ["Київська область"],     # regions shown in the "also:" footer
    "poll_seconds": 20,
    "enabled": True,
    "show_when_calm": False,            # keep a small status badge on screen all the time
    "warning_s": 1.0,                   # how long each warning pop-up stays visible (dashboard selector, 0.2 s steps)
    "sound": True,
    "corner": "top-right",
    "width_m": 0.26,
    "margin_x": 0.30, "margin_y": 0.20, "distance": 1.0,   # metres from the centre of view
    "web_port": 8765,
}
OBLASTS = ["м. Київ", "Київська область", "Автономна Республіка Крим", "м. Севастополь",
    "Вінницька область", "Волинська область", "Дніпропетровська область", "Донецька область",
    "Житомирська область", "Закарпатська область", "Запорізька область", "Івано-Франківська область",
    "Кіровоградська область", "Луганська область", "Львівська область", "Миколаївська область",
    "Одеська область", "Полтавська область", "Рівненська область", "Сумська область",
    "Тернопільська область", "Харківська область", "Херсонська область", "Хмельницька область",
    "Черкаська область", "Чернівецька область", "Чернігівська область"]
def _r(*names): return [n + " район" for n in names]
# The 2020 raions (alerts.in.ua announces alerts per oblast, raion, hromada or city). Crimea/Sevastopol/Kyiv city: oblast level only.
RAIONS = {
 "Вінницька область": _r("Вінницький", "Жмеринський", "Могилів-Подільський", "Хмільницький", "Гайсинський", "Тульчинський"),
 "Волинська область": _r("Луцький", "Ковельський", "Володимирський", "Камінь-Каширський"),
 "Дніпропетровська область": _r("Дніпровський", "Криворізький", "Кам'янський", "Нікопольський", "Павлоградський", "Самарівський", "Синельниківський"),
 "Донецька область": _r("Краматорський", "Бахмутський", "Покровський", "Волноваський", "Маріупольський", "Кальміуський", "Горлівський", "Донецький"),
 "Житомирська область": _r("Житомирський", "Бердичівський", "Коростенський", "Звягельський"),
 "Закарпатська область": _r("Ужгородський", "Мукачівський", "Хустський", "Берегівський", "Рахівський", "Тячівський"),
 "Запорізька область": _r("Запорізький", "Мелітопольський", "Бердянський", "Пологівський", "Василівський"),
 "Івано-Франківська область": _r("Івано-Франківський", "Калуський", "Коломийський", "Надвірнянський", "Косівський", "Верховинський"),
 "Київська область": _r("Білоцерківський", "Броварський", "Бориспільський", "Фастівський", "Бучанський", "Обухівський", "Вишгородський"),
 "Кіровоградська область": _r("Кропивницький", "Олександрійський", "Новоукраїнський", "Голованівський"),
 "Луганська область": _r("Сєвєродонецький", "Щастинський", "Старобільський", "Сватівський", "Довжанський", "Алчевський", "Ровеньківський", "Луганський"),
 "Львівська область": _r("Львівський", "Дрогобицький", "Шептицький", "Стрийський", "Самбірський", "Золочівський", "Яворівський"),
 "Миколаївська область": _r("Миколаївський", "Первомайський", "Вознесенський", "Баштанський"),
 "Одеська область": _r("Одеський", "Ізмаїльський", "Білгород-Дністровський", "Подільський", "Роздільнянський", "Болградський", "Березівський"),
 "Полтавська область": _r("Полтавський", "Кременчуцький", "Лубенський", "Миргородський"),
 "Рівненська область": _r("Рівненський", "Вараський", "Дубенський", "Сарненський"),
 "Сумська область": _r("Сумський", "Конотопський", "Шосткинський", "Охтирський", "Роменський"),
 "Тернопільська область": _r("Тернопільський", "Чортківський", "Кременецький"),
 "Харківська область": _r("Харківський", "Чугуївський", "Куп'янський", "Ізюмський", "Лозівський", "Берестинський", "Богодухівський"),
 "Херсонська область": _r("Херсонський", "Каховський", "Генічеський", "Скадовський", "Бериславський"),
 "Хмельницька область": _r("Хмельницький", "Кам'янець-Подільський", "Шепетівський"),
 "Черкаська область": _r("Черкаський", "Уманський", "Золотоніський", "Звенигородський"),
 "Чернівецька область": _r("Чернівецький", "Дністровський", "Вижницький"),
 "Чернігівська область": _r("Чернігівський", "Ніжинський", "Прилуцький", "Новгород-Сіверський", "Корюківський"),
}
# oblast -> (capital as titled on the alert map, the raion it belongs to)
CAPITALS = {
 "Вінницька область": ("м. Вінниця", "Вінницький район"), "Волинська область": ("м. Луцьк", "Луцький район"),
 "Дніпропетровська область": ("м. Дніпро", "Дніпровський район"), "Житомирська область": ("м. Житомир", "Житомирський район"),
 "Закарпатська область": ("м. Ужгород", "Ужгородський район"), "Запорізька область": ("м. Запоріжжя", "Запорізький район"),
 "Івано-Франківська область": ("м. Івано-Франківськ", "Івано-Франківський район"),
 "Кіровоградська область": ("м. Кропивницький", "Кропивницький район"), "Львівська область": ("м. Львів", "Львівський район"),
 "Миколаївська область": ("м. Миколаїв", "Миколаївський район"), "Одеська область": ("м. Одеса", "Одеський район"),
 "Полтавська область": ("м. Полтава", "Полтавський район"), "Рівненська область": ("м. Рівне", "Рівненський район"),
 "Сумська область": ("м. Суми", "Сумський район"), "Тернопільська область": ("м. Тернопіль", "Тернопільський район"),
 "Харківська область": ("м. Харків", "Харківський район"), "Херсонська область": ("м. Херсон", "Херсонський район"),
 "Хмельницька область": ("м. Хмельницький", "Хмельницький район"), "Черкаська область": ("м. Черкаси", "Черкаський район"),
 "Чернівецька область": ("м. Чернівці", "Чернівецький район"), "Чернігівська область": ("м. Чернігів", "Чернігівський район"),
}

def area_options(oblast):
    """What the second dropdown offers for an oblast: [(label, home_area dict)], first = default."""
    opts = [("Whole oblast (oblast-wide alerts)", {"kind": "oblast"})]
    if oblast in RAIONS:
        opts.append(("Anywhere in the oblast (any raion)", {"kind": "any"}))
        if oblast in CAPITALS:
            cap, rn = CAPITALS[oblast]
            opts.append((cap + " (oblast capital)", {"kind": "city", "city": cap, "raion": rn}))
        for r in RAIONS[oblast]:
            opts.append((r, {"kind": "raion", "title": r}))
    return opts

def area_label(c):
    for lab, a in area_options(c["home_oblast"]):
        if a == (c.get("home_area") or {"kind": "oblast"}):
            return lab
    return area_options(c["home_oblast"])[0][0]

NEARBY = {"м. Київ": ["Київська область"], "Київська область": ["м. Київ"]}

THREATS = {"drones": "Drones", "ballistic_missiles": "Ballistic missiles", "cruise_missiles": "Cruise missiles",
           "unspecified_missiles": "Missiles", "mig31k_departure": "MiG-31K takeoff",
           "tactic_aircraft_activity": "Tactical aviation", "strategic_aircraft_activity": "Strategic aviation",
           "guided_aerial_bombs": "Guided bombs", "air_defense": "Air defence active", "unknown": "Unspecified threat"}
TYPES = {"artillery_shelling": "Artillery shelling", "urban_fights": "Urban fighting",
         "chemical": "Chemical threat", "radiation": "Radiation threat", "nuclear": "Nuclear threat"}
DEFAULT_SUB = {1: "Drone threat", 2: "Missile / mass-strike threat"}

WHITE, GREY = (255, 255, 255), (150, 156, 168)
LEVELS = {-1: ("NO DATA", (120, 120, 125)), 0: ("ALL CLEAR", (46, 170, 70)),
          1: ("YELLOW ALERT", (245, 200, 40)), 2: ("RED ALERT", (230, 45, 45))}


def log(*a):
    try:
        print(*a, flush=True)
    except Exception:
        pass


# ------------------------------------------------------------------ config / state
def save_cfg(cfg):
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(CFG_PATH, 0o600)  # holds the API token
    except OSError:
        pass

def load_cfg():
    cfg = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    except Exception as e:
        log("config error, using defaults:", e)
    if RELAY_URL: cfg["server_url"] = RELAY_URL.rstrip("/")   # hardcoded values win, so an update can move the relay
    if UPDATE_REPO: cfg["update_repo"] = UPDATE_REPO.strip()
    return cfg

class S:  # shared state
    cfg = load_cfg()
    alerts, ok_at, error = [], 0.0, "starting"
    demo_until = 0.0
    wake = threading.Event()
    update_ver, ustatus = None, ""      # newer version found on the server / last update message

def fetch_loop():
    while True:
        try:
            base = S.cfg["server_url"].rstrip("/")
            if base:  # relay server: it owns the alerts.in.ua token and tells us how old its data is
                r = requests.get(base + "/v1/alerts", headers={"X-Client-Key": S.cfg["client_key"]}, timeout=10)
                if r.status_code == 401:
                    raise RuntimeError("server rejected the access key")
                if r.status_code == 503:
                    raise RuntimeError("server has no fresh data")
                r.raise_for_status()
                j = r.json()
                S.alerts, S.error = j.get("alerts", []), ""
                S.ok_at = time.time() - max(0.0, float(j.get("age_s", 0)))  # stale relay data must not look fresh
            else:
                if not S.cfg["token"]:
                    raise RuntimeError("no server or API token - see README")
                r = requests.get(API, headers={"Authorization": "Bearer " + S.cfg["token"]}, timeout=10)
                if r.status_code in (401, 403):
                    raise RuntimeError("API token rejected")
                r.raise_for_status()
                S.alerts, S.ok_at, S.error = r.json().get("alerts", []), time.time(), ""
        except Exception as e:
            S.error = str(e)[:80]
        S.wake.wait(max(10, int(S.cfg["poll_seconds"])))
        S.wake.clear()


# ------------------------------------------------------------------ updates (GitHub releases)
GITHUB, RAW, GH_API = "https://github.com", "https://raw.githubusercontent.com", "https://api.github.com"

def vtuple(s):
    return tuple(int(x) for x in re.findall(r"\d+", s))

def latest_tag(repo):
    """Tag of the newest published GitHub release (drafts and pre-releases don't count)."""
    try:  # cheap and not rate-limited: github.com/<repo>/releases/latest redirects to .../releases/tag/<tag>
        r = requests.get("%s/%s/releases/latest" % (GITHUB, repo), allow_redirects=False, timeout=15)
        m = re.search(r"/releases/tag/([^/?#]+)$", r.headers.get("Location", ""))
        if r.status_code in (301, 302) and m:
            return unquote(m.group(1))
    except requests.RequestException:
        pass
    r = requests.get("%s/repos/%s/releases/latest" % (GH_API, repo),
                     headers={"Accept": "application/vnd.github+json"}, timeout=15)
    if r.status_code == 404:
        raise RuntimeError("no release published yet")
    r.raise_for_status()
    return r.json()["tag_name"]

def update(apply):
    """Look for a newer GitHub release; with apply=True install it. -> (message, new_version or None).
    The new alert_overlay.py is taken from the release's tag, must parse, and must carry the same __version__
    as the tag. Whoever can publish releases in your repo controls the headsets: protect that account with 2FA."""
    repo = S.cfg.get("update_repo", "")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        return "Updates not set up (no GitHub repo)", None
    try:
        tag = latest_tag(repo)
        ver = tag.lstrip("vV")
        if vtuple(ver) <= vtuple(__version__):
            return "Up to date (v%s)" % __version__, None
        if not apply:
            return "Update available: v%s" % ver, ver
        r = requests.get("%s/%s/%s/alert_overlay.py" % (RAW, repo, quote(tag)), timeout=30)
        r.raise_for_status()
        src = r.content
        compile(src, "alert_overlay.py", "exec")  # refuse files that don't even parse
        m = re.search(rb'^__version__ = "(.*?)"', src, flags=re.M)
        if not m or m.group(1).decode() != ver:
            return "v%s not applied: version in file != tag" % ver, None
        tmp = SELF + ".new"
        with open(tmp, "wb") as fh:
            fh.write(src)
        shutil.copy2(SELF, SELF + ".bak")
        os.replace(tmp, SELF)
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(MARKER, "w") as fh:
            fh.write("0")
        return "Updated to v%s - restarting" % ver, ver
    except Exception as e:
        return "Update failed: %s" % str(e)[:60], None

def respawn():
    """Windows has no service manager: start the new copy ourselves (it waits for our lock, then takes over)."""
    if IS_WIN:
        exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        subprocess.Popen([exe if os.path.exists(exe) else sys.executable, SELF] + sys.argv[1:],
                         creationflags=0x08000000 | 0x00000008, close_fds=True)   # no window, detached

def restart_soon():
    """Exit so the service manager (Linux: systemd Restart=always) or respawn() starts the new version."""
    def bye():
        time.sleep(2.5)
        respawn()
        os._exit(0)
    threading.Thread(target=bye, daemon=True).start()

def update_worker():
    """The dashboard's Update button: check, and install straight away if something newer is there."""
    S.ustatus = "Checking for updates..."
    msg, ver = update(True)
    S.ustatus = msg
    if msg.startswith("Up to date"):
        S.update_ver = None
    if ver:
        restart_soon()

def update_watcher():
    """Quietly look for updates now and every hour so the dashboard can say 'update available'."""
    time.sleep(30)
    while True:
        msg, ver = update(False)
        S.update_ver = ver
        time.sleep(3600)

def rollback_guard():
    """If a fresh update keeps crashing at startup, put the previous version back."""
    if not os.path.exists(MARKER):
        return
    try:
        n = int(open(MARKER).read().strip() or 0) + 1
    except ValueError:
        n = 1
    if n > 2 and os.path.exists(SELF + ".bak"):
        log("updated version keeps failing - rolling back")
        os.replace(SELF + ".bak", SELF)
        os.remove(MARKER)
        if IS_WIN:
            respawn()
            os._exit(0)
        os.execv(sys.executable, [sys.executable, SELF] + sys.argv[1:])
        return
    with open(MARKER, "w") as fh:
        fh.write(str(n))

def mark_healthy():  # called 60 s after the overlay is up
    try:
        os.remove(MARKER)
    except OSError:
        pass


# ------------------------------------------------------------------ level logic
def lvl_of(a):
    """yellow = drones, red = missiles/mass attack. No level reported -> red (alerts.in.ua's own rule)."""
    return 1 if a.get("alert_level") == "yellow" else 2

def is_mine(a, ob, area):
    """Does this alert concern the place the user picked? (alerts.in.ua reports per oblast, raion, hromada or city.)"""
    if a.get("location_oblast") != ob:
        return False
    k = area.get("kind")
    typ, t, r = a.get("location_type"), a.get("location_title") or "", a.get("location_raion") or ""
    if k == "any":
        return True
    if k == "raion":
        return t == area["title"] if typ == "raion" else r == area["title"]
    if k == "city":
        if t == area["city"] or (typ == "raion" and t == area["raion"]):
            return True
        stem = area["city"][3:].strip().lower()
        stem = stem[:-2] if len(stem) > 5 else stem[:4]
        tl = t.lower()
        return typ in ("hromada", "city") and tl.startswith(stem) and ("міська" in tl or tl.startswith("м."))
    return False

def home_name(c):
    a = c.get("home_area") or {}
    if a.get("kind") == "raion":
        return a["title"]
    if a.get("kind") == "city":
        return a["city"]
    return (c["home_titles"] or [c["home_oblast"]])[0]

def since_text(started):
    try:
        t = datetime.fromisoformat(started.replace("Z", "+00:00"))
        m = max(0, int((datetime.now(timezone.utc) - t).total_seconds() // 60))
    except Exception:
        return ""
    return "just now" if m < 1 else ("for %d min" % m if m < 60 else "for %d h %02d min" % (m // 60, m % 60))

def view(level, sub="", where="", since="", foot=""):
    return {"level": level, "sub": sub, "where": where, "since": since, "foot": foot}

def evaluate():
    c, now = S.cfg, time.time()
    if now < S.demo_until:  # dashboard "Test" button: yellow, then red
        lvl = 1 if S.demo_until - now > 6 else 2
        return view(lvl, "Drones" if lvl == 1 else "Ballistic missiles", home_name(c), "TEST")
    if now - S.ok_at > max(90, 4 * int(c["poll_seconds"])):
        return view(-1, S.error or "waiting for data")
    home, ob, near = set(c["home_titles"]), c["home_oblast"], set(c["nearby"])
    area = c.get("home_area") or {"kind": "oblast"}
    mine, other = [], []
    for a in S.alerts:
        t, o = a.get("location_title"), a.get("location_oblast")
        if t in home or (a.get("location_type") == "oblast" and t == ob) or is_mine(a, ob, area):
            mine.append(a)
        elif o == ob or t in near or o in near:
            other.append(a)
    other.sort(key=lambda a: -lvl_of(a))
    foot = ""
    if other:
        foot = "also: " + ", ".join("%s (%s)" % (a.get("location_title"), "red" if lvl_of(a) == 2 else "yellow")
                                    for a in other[:2])
        foot += " +%d" % (len(other) - 2) if len(other) > 2 else ""
    if not mine:
        return view(0, "No active alerts", home_name(c), "", foot)
    mine.sort(key=lambda a: (-lvl_of(a), a.get("started_at", "")))
    lvl, labels = lvl_of(mine[0]), []
    for a in mine:
        for th in a.get("threats") or []:
            labels.append(THREATS.get(th.get("threat_type"), "Unspecified threat"))
        if a.get("alert_type") in TYPES:
            labels.append(TYPES[a["alert_type"]])
    labels = list(dict.fromkeys(labels)) or [DEFAULT_SUB[lvl]]
    return view(lvl, ", ".join(labels), mine[0].get("location_title", home_name(c)),
                since_text(mine[0].get("started_at", "")), foot)


# ------------------------------------------------------------------ rendering
@lru_cache(maxsize=None)
def font(size, bold=False):
    names = (["DejaVuSans-Bold.ttf", "NotoSans-Bold.ttf", "segoeuib.ttf", "arialbd.ttf"] if bold
             else ["DejaVuSans.ttf", "NotoSans-Regular.ttf", "segoeui.ttf", "arial.ttf"])
    dirs = [DIR, os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"), "/usr/share/fonts/TTF", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
            "/usr/share/fonts/noto", "/usr/share/fonts/truetype/noto"]
    for d in dirs:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    for p in sorted(glob.glob("/usr/share/fonts/**/DejaVuSans*.ttf", recursive=True)):
        if ("Bold" in p) == bold and "Mono" not in p and "Oblique" not in p:
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)

def fit(text, size, bold, maxw):
    while size > 14:
        f = font(size, bold)
        if f.getlength(text) <= maxw:
            return f
        size -= 2
    return font(14, bold)

def ink(level):  # readable text colour on a level-coloured card
    return (20, 20, 20) if level == 1 else WHITE

def render_card(v, compact):
    name, col = LEVELS[v["level"]]
    if compact:
        im = Image.new("RGBA", (330, 68), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, 329, 67), 18, fill=(0, 0, 0, 215))
        d.ellipse((16, 17, 50, 51), fill=col)
        d.text((66, 34), name, font=fit(name, 30, True, 250), fill=WHITE, anchor="lm")
        return im
    im = Image.new("RGBA", (512, 232), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, 511, 231), 24, fill=(0, 0, 0, 220))
    d.rounded_rectangle((0, 0, 22, 231), 11, fill=col)
    x, w = 44, 450
    d.text((x, 14), name, font=fit(name, 44, True, w), fill=col)
    d.text((x, 74), v["sub"], font=fit(v["sub"], 30, False, w), fill=WHITE)
    line = " · ".join(s for s in (v["where"], v["since"]) if s)
    d.text((x, 124), line, font=fit(line, 26, False, w), fill=(210, 210, 216))
    d.text((x, 176), v["foot"], font=fit(v["foot"], 22, False, w), fill=(140, 146, 158))
    return im

def to_texture(img):
    data = img.tobytes()
    return (ctypes.c_ubyte * len(data)).from_buffer_copy(data)


# ------------------------------------------------------------------ sound (plays through the headset audio)
def make_wav(path, notes):
    rate, frames = 22050, bytearray()
    for f, ms in notes:
        n = int(rate * ms / 1000)
        for i in range(n):
            env = min(1.0, i / 300, (n - i) / 300)
            frames += struct.pack("<h", int(14000 * env * math.sin(2 * math.pi * f * i / rate)))
        frames += b"\0\0" * int(rate * 0.09)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(bytes(frames))

TONES = {"yellow": [(700, 180), (700, 180)], "red": [(1000, 260), (800, 260), (1000, 260), (800, 260)],
         "clear": [(520, 250), (780, 400)]}

def play(kind):
    def work():
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            path = os.path.join(CACHE_DIR, kind + ".wav")
            if not os.path.exists(path):
                make_wav(path, TONES[kind])
            if winsound:
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_NODEFAULT)
                return
            for p in ("pw-play", "paplay", "aplay"):
                if shutil.which(p):
                    subprocess.run([p, path], timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
        except Exception as e:
            log("sound failed:", e)
    threading.Thread(target=work, daemon=True).start()


# ------------------------------------------------------------------ SteamVR: HUD + dashboard tab
class Hud:
    """One head-locked overlay. Its texture is only re-uploaded when the content changes (no flicker)."""
    def __init__(self, ov):
        self.ov, self.visible = ov, False
        self.h = ov.createOverlay(APP_KEY + ".hud", "Air Alert")
        ov.setOverlaySortOrder(self.h, 100)

    def place(self):
        c = S.cfg
        x = -c["margin_x"] if "left" in c["corner"] else c["margin_x"]
        y = c["margin_y"] if "top" in c["corner"] else -c["margin_y"]
        m = openvr.HmdMatrix34_t()
        m[0][0] = m[1][1] = m[2][2] = 1.0
        m[0][3], m[1][3], m[2][3] = x, y, -c["distance"]
        self.ov.setOverlayTransformTrackedDeviceRelative(self.h, openvr.k_unTrackedDeviceIndex_Hmd, m)

    def push(self, im):
        self.ov.setOverlayWidthInMeters(self.h, S.cfg["width_m"] * im.width / 512)
        self.ov.setOverlayRaw(self.h, to_texture(im), im.width, im.height, 4)

    def show(self, v):
        if v != self.visible:
            (self.ov.showOverlay if v else self.ov.hideOverlay)(self.h)
            self.visible = v

class Menu:
    """The "Air Alert" tab in the SteamVR dashboard."""
    W, H = 800, 1060
    BTN, ON, OFF = (24, 47, 103), (24, 157, 255), (120, 30, 40)

    def __init__(self):
        self.buttons = []

    def _btn(self, d, rect, text, action, fill=None, f=None):
        d.rounded_rectangle(rect, 18, fill=fill or self.BTN)
        d.text(((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), text, font=f or font(34), fill=WHITE, anchor="mm")
        self.buttons.append((*rect, action))

    def _choice(self, d, y, label, value, action, fill=None):
        d.text((60, y + 35), label, font=font(32), fill=GREY, anchor="lm")
        self._btn(d, (400, y, 740, y + 70), value, action, fill)

    def render(self, v, c, status):
        self.buttons = []
        im = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        if getattr(S, "dd", False) == "area":
            return self.render_areas(d, im, c)
        if getattr(S, "dd", False):
            return self.render_list(d, im, c)
        name, col = LEVELS[v["level"]]
        d.text((400, 44), "Air Alert Overlay", font=font(48, True), fill=WHITE, anchor="mm")
        d.rounded_rectangle((60, 90, 740, 200), 18, fill=col)
        d.text((400, 128), name, font=font(44, True), fill=ink(v["level"]), anchor="mm")
        line = " · ".join(s for s in (v["where"], v["sub"]) if s)
        d.text((400, 174), line, font=fit(line, 28, False, 640), fill=ink(v["level"]), anchor="mm")
        region = c["home_oblast"]
        self._btn(d, (60, 220, 740, 290), "", "dd")                      # dropdown: opens the region list
        d.text((90, 255), region, font=fit(region, 34, True, 560), fill=WHITE, anchor="lm")
        d.polygon([(690, 245), (718, 245), (704, 266)], fill=WHITE)      # the little arrow
        more = len(area_options(region)) > 1
        self._btn(d, (60, 300, 740, 370), "", "dd2" if more else "none", None if more else (40, 44, 56))
        al = area_label(c)
        d.text((90, 335), al, font=fit(al, 30, False, 580), fill=WHITE if more else GREY, anchor="lm")
        if more:
            d.polygon([(690, 325), (718, 325), (704, 346)], fill=WHITE)
        self._choice(d, 390, "Position", c["corner"].replace("-", " ").capitalize(), "corner")
        d.text((60, 515), "Size", font=font(32), fill=GREY, anchor="lm")
        self._btn(d, (400, 480, 480, 550), "-", "size-")
        d.text((570, 515), "%d cm" % round(c["width_m"] * 100), font=font(34), fill=WHITE, anchor="mm")
        self._btn(d, (660, 480, 740, 550), "+", "size+")
        self._choice(d, 570, "Always-on badge", "Shown" if c["show_when_calm"] else "Hidden", "calm",
                     self.ON if c["show_when_calm"] else None)
        d.text((60, 705), "Warning shows for", font=font(32), fill=GREY, anchor="lm")
        self._btn(d, (400, 670, 480, 740), "-", "warn-")
        d.text((570, 705), "%.1f s" % c["warning_s"], font=font(34), fill=WHITE, anchor="mm")
        self._btn(d, (660, 670, 740, 740), "+", "warn+")
        self._choice(d, 760, "Sound", "On" if c["sound"] else "Off", "sound", self.ON if c["sound"] else None)
        self._btn(d, (60, 860, 380, 930), "ON" if c["enabled"] else "OFF", "toggle",
                  self.ON if c["enabled"] else self.OFF)
        self._btn(d, (420, 860, 740, 930), "Test alert", "test")
        if S.update_ver:
            self._btn(d, (60, 950, 740, 1020), "Install update v%s" % S.update_ver, "update", (230, 130, 30))
        else:
            self._btn(d, (60, 950, 740, 1020), "Check for updates", "update", (40, 44, 56), font(30))
        d.text((400, 1042), status or "v%s" % __version__, font=font(24), fill=(255, 210, 60) if status else GREY,
               anchor="mm")
        return im

    def render_list(self, d, im, c):
        """The dropdown's list: every region as a button, two columns."""
        d.text((400, 48), "Choose your region", font=font(44, True), fill=WHITE, anchor="mm")
        half = (len(OBLASTS) + 1) // 2
        for i, name in enumerate(OBLASTS):
            col, row = divmod(i, half)
            x0 = 40 + col * 370
            y0 = 100 + row * 54
            on = name == c["home_oblast"]
            self._btn(d, (x0, y0, x0 + 350, y0 + 50), "", "pick:%d" % i, self.ON if on else None)
            d.text((x0 + 175, y0 + 25), name, font=fit(name, 24, on, 330), fill=WHITE, anchor="mm")
        self._btn(d, (40, 970, 760, 1040), "Cancel", "dd-close", (40, 44, 56))
        return im

    def render_areas(self, d, im, c):
        """Second dropdown: the oblast capital and/or a raion inside the chosen oblast."""
        d.text((400, 40), "Choose the place", font=font(44, True), fill=WHITE, anchor="mm")
        d.text((400, 84), c["home_oblast"], font=fit(c["home_oblast"], 28, False, 700), fill=GREY, anchor="mm")
        cur = area_label(c)
        for i, (lab, _) in enumerate(area_options(c["home_oblast"])):
            y0 = 120 + i * 76
            self._btn(d, (40, y0, 760, y0 + 66), "", "area:%d" % i, self.ON if lab == cur else None)
            d.text((400, y0 + 33), lab, font=fit(lab, 30, lab == cur, 680), fill=WHITE, anchor="mm")
        self._btn(d, (40, 970, 760, 1040), "Cancel", "dd-close", (40, 44, 56))
        return im

    def hit(self, x, y):
        for x0, y0, x1, y1, a in self.buttons:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return a
        return None

def handle(act):
    c = S.cfg
    if act == "dd":
        S.dd = "oblast"
        return ""
    elif act == "dd2":
        S.dd = "area"
        return ""
    elif act == "none":
        return ""
    elif act.startswith("area:"):
        opts = area_options(c["home_oblast"])
        c["home_area"] = opts[int(act[5:]) % len(opts)][1]
        S.dd = False
    elif act == "dd-close":
        S.dd = False
        return ""
    elif act.startswith("pick:"):
        r = OBLASTS[int(act[5:]) % len(OBLASTS)]
        c.update(home_oblast=r, home_titles=[r] if r.startswith("м.") else [], nearby=NEARBY.get(r, []),
                 home_area=None)
        S.dd = "area" if len(area_options(r)) > 1 else False   # straight on to the second dropdown
    elif act == "corner":
        c["corner"] = CORNERS[(CORNERS.index(c["corner"]) + 1) % len(CORNERS)]
    elif act in ("size-", "size+"):
        c["width_m"] = round(max(0.12, min(0.48, c["width_m"] + (0.03 if act == "size+" else -0.03))), 2)
    elif act in ("warn-", "warn+"):
        c["warning_s"] = round(max(0.2, min(30.0, float(c["warning_s"]) + (0.2 if act == "warn+" else -0.2))), 1)
    elif act == "calm":
        c["show_when_calm"] = not c["show_when_calm"]
    elif act == "sound":
        c["sound"] = not c["sound"]
    elif act == "toggle":
        c["enabled"] = not c["enabled"]
    elif act == "test":
        S.demo_until = time.time() + 12
        return "Test: yellow, then red"
    elif act == "update":
        threading.Thread(target=update_worker, daemon=True).start()
        return ""
    save_cfg(c)
    return ""

def steamvr_running():
    try:
        openvr.init(openvr.VRApplication_Background)
    except openvr.error_code.InitError:
        return False
    openvr.shutdown()
    return True

def register_autostart():
    """Windows: tell SteamVR to launch this app by itself whenever SteamVR starts (no console window)."""
    try:
        os.makedirs(CONF_DIR, exist_ok=True)
        exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        manifest = {"source": "builtin", "applications": [{
            "app_key": "airalert.launcher", "launch_type": "binary", "is_dashboard_overlay": True,
            "binary_path_windows": exe if os.path.exists(exe) else sys.executable,
            "arguments": '"%s"' % SELF, "working_directory": DIR,
            "strings": {"en_us": {"name": "Air Alert Overlay", "description": "Ukraine air raid alerts"}}}]}
        path = os.path.join(CONF_DIR, "airalert.vrmanifest")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        apps = openvr.VRApplications()
        apps.addApplicationManifest(path)
        apps.setApplicationAutoLaunch("airalert.launcher", True)
        log("Registered with SteamVR to start automatically")
    except Exception as e:
        log("could not register SteamVR autostart:", e)

def run():
    vr = openvr.init(openvr.VRApplication_Overlay)
    if IS_WIN:
        register_autostart()
    ov = openvr.VROverlay()
    hud, menu = Hud(ov), Menu()
    mh, th = ov.createDashboardOverlay(APP_KEY + ".dashboard", "Air Alert")
    ov.setOverlayWidthInMeters(mh, 1.5)
    ov.setOverlayInputMethod(mh, openvr.VROverlayInputMethod_Mouse)
    scale = openvr.HmdVector2_t()
    scale[0], scale[1] = Menu.W, Menu.H
    ov.setOverlayMouseScale(mh, scale)
    thumb = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ImageDraw.Draw(thumb).text((128, 128), "!", font=font(180, True), fill=LEVELS[2][1], anchor="mm")
    ov.setOverlayRaw(th, to_texture(thumb), 256, 256, 4)
    hud.place()
    threading.Timer(60, mark_healthy).start()  # the running version survived a minute: keep it

    event = openvr.VREvent_t()
    last, banner_until, hud_key, menu_key, status, status_until = -2, 0.0, None, None, "", 0.0
    ulast, ustamp = "", 0.0
    while True:
        now = time.time()
        if S.ustatus != ulast:
            ulast, ustamp = S.ustatus, now
        if S.ustatus and now - ustamp > 8 and not S.ustatus.startswith(("Checking", "Updating", "Updated")):
            S.ustatus = ""
        while vr.pollNextEvent(event):
            if event.eventType == openvr.VREvent_Quit:
                vr.acknowledgeQuit_Exiting()
                return
        while ov.pollNextOverlayEvent(mh, event)[0]:
            if event.eventType == openvr.VREvent_MouseButtonUp:
                act = menu.hit(event.data.mouse.x, Menu.H - event.data.mouse.y)  # origin is bottom-left
                if act:
                    status, status_until = handle(act), now + 6
                    hud.place()
                    hud_key = None
        if status and now > status_until:
            status = ""

        v = evaluate()
        c = S.cfg
        if v["level"] != last:
            if not (last == -2 and v["level"] == 0) and not (last == -1 and v["level"] == 0):
                banner_until = now + float(c["warning_s"])
            if c["sound"]:
                if v["level"] >= 1 and v["level"] > last:
                    play("red" if v["level"] == 2 else "yellow")
                elif v["level"] == 0 and last >= 1:
                    play("clear")
            last = v["level"]
        full = now < banner_until
        # Every warning (incl. NO DATA and active alerts) vanishes after the chosen time; the optional badge stays.
        visible = bool(c["enabled"]) and (full or c["show_when_calm"])
        if visible:
            key = (tuple(v.values()), full, c["width_m"])
            if key != hud_key:
                hud.push(render_card(v, compact=not full))
                hud_key = key
        hud.show(visible)

        shown = S.ustatus or status
        mkey = (tuple(v.values()), shown, S.update_ver, getattr(S, "dd", False), c["home_oblast"], str(c.get("home_area")), c["corner"], c["width_m"],
                c["show_when_calm"], c["sound"], c["enabled"], c["warning_s"])
        if mkey != menu_key:
            im = menu.render(v, c, shown)
            ov.setOverlayRaw(mh, to_texture(im), im.width, im.height, 4)
            menu_key = mkey
        time.sleep(0.1)


# ------------------------------------------------------------------ settings page (headset browser: http://localhost:8765)
PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Air Alert Overlay</title>
<style>body{font:18px system-ui;max-width:560px;margin:2em auto;padding:0 1em;background:#16161a;color:#eee}
input,select{width:100%;padding:10px;margin:4px 0 16px;background:#222;color:#eee;border:1px solid #444;border-radius:6px;box-sizing:border-box;font-size:18px}
button{padding:12px 24px;border:0;border-radius:6px;background:#2e7d32;color:#fff;font-size:18px}
.s{padding:12px;border-radius:8px;margin-bottom:1em;font-weight:600;color:#111}small{color:#999}</style>
<h2>Air Alert Overlay</h2>
<div class=s style="background:@@COLOR@@">@@STATUS@@</div>
<form method=post>
<label>alerts.in.ua API token</label><input name=token type=password placeholder="@@TOKEN@@">
<label>Region</label><select name=oblast id=ob onchange=fill()>@@OPTS@@</select>
<label>Place <small>(oblast capital or raion)</small></label><select name=area id=ar></select>
<script>var AREAS=@@AREAS@@,CUR=@@CURAREA@@;
function fill(){var o=document.getElementById('ob').value,a=document.getElementById('ar');a.innerHTML='';
(AREAS[o]||['Whole oblast (oblast-wide alerts)']).forEach(function(t,i){var e=document.createElement('option');e.value=i;e.text=t;
if(o==CUR[0]&&t==CUR[1])e.selected=true;a.add(e)})}fill();</script>
<label>My city / district names <small>(comma separated, exact names as on the alert map, e.g. м. Львів)</small></label>
<input name=home value="@@HOME@@">
<label>Also show alerts from <small>(comma separated regions)</small></label>
<input name=nearby value="@@NEAR@@">
<button>Save</button></form>
<p><small>Unofficial. Always follow official alerts and sirens.</small></p>"""

class Web(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _local(self):  # block DNS-rebinding / cross-site posts
        port = str(S.cfg["web_port"])
        host_ok = self.headers.get("Host", "") in ("localhost:" + port, "127.0.0.1:" + port)
        origin = self.headers.get("Origin")
        return host_ok and (origin is None or origin in ("http://localhost:" + port, "http://127.0.0.1:" + port))

    def do_GET(self):
        if not self._local():
            self.send_error(403); return
        c, v = S.cfg, evaluate()
        name, col = LEVELS[v["level"]]
        status = name + (" - " + v["sub"] if v["sub"] else "")
        opts = "".join("<option%s>%s</option>" % (" selected" if o == c["home_oblast"] else "", o) for o in OBLASTS)
        page = (PAGE.replace("@@COLOR@@", "rgb%s" % (col,)).replace("@@STATUS@@", html.escape(status))
                .replace("@@TOKEN@@", "saved - leave blank to keep" if c["token"] else "paste token here")
                .replace("@@OPTS@@", opts)
                .replace("@@AREAS@@", json.dumps({o: [l for l, _ in area_options(o)] for o in OBLASTS}, ensure_ascii=False))
                .replace("@@CURAREA@@", json.dumps([c["home_oblast"], area_label(c)], ensure_ascii=False))
                .replace("@@HOME@@", html.escape(", ".join(c["home_titles"])))
                .replace("@@NEAR@@", html.escape(", ".join(c["nearby"])))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        if not self._local():
            self.send_error(403); return
        form = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8"))
        one = lambda k: form.get(k, [""])[0].strip()
        split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
        c = S.cfg
        if one("token"):
            c["token"] = one("token")
        ob = one("oblast") or c["home_oblast"]
        opts = area_options(ob)
        try:
            area = opts[int(one("area") or 0)][1]
        except (ValueError, IndexError):
            area = None
        c.update(home_oblast=ob, home_area=area, home_titles=split(one("home")), nearby=split(one("nearby")))
        save_cfg(c)
        S.wake.set()
        self.send_response(303); self.send_header("Location", "/"); self.end_headers()


# ------------------------------------------------------------------ preview (no VR needed) + entry
def sample_alerts(kind):
    t = (datetime.now(timezone.utc) - timedelta(minutes=12)).isoformat()
    kyiv = {"location_title": "м. Київ", "location_type": "city", "location_oblast": "м. Київ",
            "alert_type": "air_raid", "started_at": t}
    oblast = {"location_title": "Київська область", "location_type": "oblast", "location_oblast": "Київська область",
              "alert_type": "air_raid", "started_at": t, "alert_level": "yellow"}
    far = {"location_title": "Харківська область", "location_type": "oblast",
           "location_oblast": "Харківська область", "alert_type": "air_raid", "started_at": t, "alert_level": "yellow"}
    th = lambda *k: [{"threat_type": x, "level": "red", "started_at": t} for x in k]
    return {"calm": [far],
            "yellow": [dict(kyiv, alert_level="yellow", threats=th("drones")), oblast],
            "red": [dict(kyiv, alert_level="red", threats=th("ballistic_missiles", "drones")), oblast, far],
            "nolevel": [kyiv]}[kind]

def preview():
    out = os.path.join(DIR, "previews")
    os.makedirs(out, exist_ok=True)
    S.ok_at = time.time()
    for kind in ("calm", "yellow", "red", "nolevel"):
        S.alerts = sample_alerts(kind)
        v = evaluate()
        log(kind, "->", v)
        render_card(v, False).save(os.path.join(out, "%s_full.png" % kind))
        render_card(v, True).save(os.path.join(out, "%s_badge.png" % kind))
    S.ok_at, S.error = 0, "API token rejected"
    render_card(evaluate(), False).save(os.path.join(out, "nodata_full.png"))
    S.ok_at, S.alerts = time.time(), sample_alerts("red")
    Menu().render(evaluate(), S.cfg, "Test: yellow, then red").save(os.path.join(out, "dashboard_tab.png"))
    S.update_ver = "1.0.1"
    Menu().render(evaluate(), S.cfg, "").save(os.path.join(out, "dashboard_update.png"))
    S.update_ver = None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true", help="write preview PNGs and exit")
    ap.add_argument("--set-token", metavar="TOKEN", help="save your own alerts.in.ua API token and exit")
    ap.add_argument("--set-server", metavar="URL", help="save the relay server URL and exit")
    ap.add_argument("--set-key", metavar="KEY", help="save the relay access key and exit")
    ap.add_argument("--set-repo", metavar="OWNER/NAME", help="save the GitHub repo that publishes updates and exit")
    ap.add_argument("--version", action="store_true")
    args = ap.parse_args()
    if args.version:
        return print(__version__)
    if args.set_token or args.set_server or args.set_key or args.set_repo:
        if args.set_token: S.cfg["token"] = args.set_token.strip()
        if args.set_server: S.cfg["server_url"] = args.set_server.strip().rstrip("/")
        if args.set_key: S.cfg["client_key"] = args.set_key.strip()
        if args.set_repo: S.cfg["update_repo"] = args.set_repo.strip()
        save_cfg(S.cfg)
        log("Saved to", CFG_PATH)
        return
    if args.preview:
        return preview()
    if openvr is None:
        sys.exit("pyopenvr is not installed - run install.sh")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if IS_WIN and sys.stdout is None:  # pythonw has no console: keep a small log file instead
        os.makedirs(CONF_DIR, exist_ok=True)
        lp = os.path.join(CONF_DIR, "log.txt")
        if os.path.exists(lp) and os.path.getsize(lp) > 200000:
            os.replace(lp, lp + ".old")
        sys.stdout = sys.stderr = open(lp, "a", encoding="utf-8", buffering=1)
    if fcntl or msvcrt:  # only one copy at a time (autostart + manual start / update respawn): wait for our turn
        os.makedirs(CONF_DIR, exist_ok=True)
        S.lock = open(os.path.join(CONF_DIR, "lock"), "w")
        if fcntl:
            fcntl.flock(S.lock, fcntl.LOCK_EX)
        else:
            while True:
                try:
                    msvcrt.locking(S.lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(1)
    rollback_guard()
    try:
        srv = HTTPServer(("127.0.0.1", int(S.cfg["web_port"])), Web)
    except OSError:
        sys.exit("Already running (port %s busy)." % S.cfg["web_port"])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=fetch_loop, daemon=True).start()
    threading.Thread(target=update_watcher, daemon=True).start()
    while not steamvr_running():  # wait for SteamVR; systemd restarts us after it quits
        time.sleep(5)
    try:
        run()
    finally:
        openvr.shutdown()

if __name__ == "__main__":
    main()
