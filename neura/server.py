#!/usr/bin/env python3
"""Neura local control server. Python 3.10+, standard library only.

v2.0 modules
  1. Voice pipeline      - single-flight chat, request-id + utterance de-duplication, echo guard (client)
  2. Energy-aware duty cycle - wake/sleep state machine, gated processing, modelled energy accounting
  3. Scene understanding - Eye Board frame -> vision-language model -> Telegram report
  4. Long-term memory    - persistent conversation log + durable facts + keyword retrieval (RAG-lite)
  5. Multilingual        - English / Hindi / Kannada (script detection, localised replies)
  6. Smart scheduler     - natural-language tasks, priorities, repeats, heads-up + due alerts
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote
from pathlib import Path
from datetime import datetime, timedelta
import os, re, json, time, threading, socket, base64, urllib.request, urllib.error, mimetypes, subprocess, platform

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
VERSION = "2.0.0"
MOODS = {"neutral", "happy", "sad", "angry", "surprised", "alert", "sleep"}
THEMES = {"sunny", "white", "sky", "night"}
LANGS = {"en", "hi", "kn"}
CAPTAINS = ["Disha", "Keerthana", "Sukruthi"]
MEMORY_FILE = BASE / "neura_memory.json"      # rolling conversation log
FACTS_FILE = BASE / "neura_facts.json"        # durable facts ("remember that ...")
TASKS_FILE = BASE / "neura_tasks.json"        # scheduler
MAX_MEMORY_ITEMS = 2000
DEDUPE_WINDOW_S = 6.0


def load_dotenv():
    env_file = BASE.parent / ".env"
    if env_file.is_file():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def env(name, default=""):
    return os.getenv(name, default).strip()


load_dotenv()

# ----------------------------------------------------------------------------- language support
def detect_lang(text, pref="auto"):
    """Script-based detection (Kannada U+0C80-0CFF, Devanagari U+0900-097F); Latin text follows the preference."""
    kn = sum(1 for c in text if "ಀ" <= c <= "೿")
    hi = sum(1 for c in text if "ऀ" <= c <= "ॿ")
    if kn > hi and kn > 0: return "kn"
    if hi > 0: return "hi"
    return pref if pref in LANGS else "en"


LANG_NAME = {"en": "English", "hi": "Hindi (Devanagari script)", "kn": "Kannada (Kannada script)"}

T = {  # localised canned replies
    "sleep": {"en": "Good night! I am going to sleep now to save energy.",
              "hi": "शुभ रात्रि! मैं ऊर्जा बचाने के लिए अब सो रही हूँ।",
              "kn": "ಶುಭ ರಾತ್ರಿ! ಶಕ್ತಿ ಉಳಿಸಲು ನಾನು ಈಗ ಮಲಗುತ್ತಿದ್ದೇನೆ."},
    "wake": {"en": "I am awake and ready!",
             "hi": "मैं जाग गई हूँ और तैयार हूँ!",
             "kn": "ನಾನು ಎಚ್ಚರವಾಗಿದ್ದೇನೆ, ಸಿದ್ಧ!"},
    "asleep": {"en": "I am in low-power sleep. Say “wake up” to continue.",
               "hi": "मैं कम-ऊर्जा नींद में हूँ। जारी रखने के लिए “वेक अप” या “उठो” कहिए।",
               "kn": "ನಾನು ಕಡಿಮೆ-ಶಕ್ತಿಯ ನಿದ್ರೆಯಲ್ಲಿದ್ದೇನೆ. ಮುಂದುವರಿಸಲು “ವೇಕ್ ಅಪ್” ಅಥವಾ “ಎದ್ದೇಳು” ಎನ್ನಿ."},
    "captains": {"en": "My captains are Disha, Keerthana and Sukruthi! I am Neura, their desk assistant robot.",
                 "hi": "मेरे कैप्टन दिशा, कीर्थना और सुकृति हैं! मैं न्यूरा, उनकी डेस्क असिस्टेंट रोबोट हूँ।",
                 "kn": "ನನ್ನ ಕ್ಯಾಪ್ಟನ್‌ಗಳು ದಿಶಾ, ಕೀರ್ತನಾ ಮತ್ತು ಸುಕೃತಿ! ನಾನು ನ್ಯೂರಾ, ಅವರ ಡೆಸ್ಕ್ ಸಹಾಯಕ ರೋಬೋಟ್."},
    "photo_ok": {"en": "I captured a photo.", "hi": "मैंने फोटो ले ली है।", "kn": "ನಾನು ಫೋಟೋ ತೆಗೆದಿದ್ದೇನೆ."},
    "photo_fail": {"en": "I could not capture a photo: ", "hi": "मैं फोटो नहीं ले सकी: ", "kn": "ಫೋಟೋ ತೆಗೆಯಲು ಆಗಲಿಲ್ಲ: "},
    "time": {"en": "The current local time is {t}.", "hi": "अभी का समय {t} है।", "kn": "ಈಗಿನ ಸಮಯ {t}."},
    "joke": {"en": "Why did the robot go on holiday? It needed to recharge its batteries!",
             "hi": "रोबोट छुट्टी पर क्यों गया? उसे अपनी बैटरी रिचार्ज करनी थी!",
             "kn": "ರೋಬೋಟ್ ರಜೆಗೆ ಯಾಕೆ ಹೋಯಿತು? ಅದರ ಬ್ಯಾಟರಿ ರೀಚಾರ್ಜ್ ಆಗಬೇಕಿತ್ತು!"},
    "guard_on": {"en": "Guard mode is on.", "hi": "गार्ड मोड चालू है।", "kn": "ಗಾರ್ಡ್ ಮೋಡ್ ಆನ್ ಆಗಿದೆ."},
    "guard_off": {"en": "Guard mode is off.", "hi": "गार्ड मोड बंद है।", "kn": "ಗಾರ್ಡ್ ಮೋಡ್ ಆಫ್ ಆಗಿದೆ."},
    "happy": {"en": "Here is my happy face.", "hi": "यह रहा मेरा खुश चेहरा।", "kn": "ಇಗೋ ನನ್ನ ಖುಷಿಯ ಮುಖ."},
    "remembered": {"en": "Got it, I will remember: {x}", "hi": "ठीक है, मैं याद रखूँगी: {x}", "kn": "ಸರಿ, ನೆನಪಿಟ್ಟುಕೊಳ್ಳುತ್ತೇನೆ: {x}"},
    "nothing_mem": {"en": "I don't have any memory about that yet.", "hi": "इस बारे में मुझे अभी कुछ याद नहीं है।", "kn": "ಈ ಬಗ್ಗೆ ನನಗೆ ಇನ್ನೂ ಏನೂ ನೆನಪಿಲ್ಲ."},
    "recall": {"en": "Here is what I remember: {x}", "hi": "मुझे यह याद है: {x}", "kn": "ನನಗೆ ನೆನಪಿರುವುದು: {x}"},
    "forgot": {"en": "Done, I have forgotten that.", "hi": "ठीक है, मैंने वह भुला दिया।", "kn": "ಸರಿ, ಅದನ್ನು ಮರೆತುಬಿಟ್ಟೆ."},
    "rem_set": {"en": "Reminder set: “{title}” for {when}.", "hi": "रिमाइंडर सेट: “{title}” — {when}।", "kn": "ರಿಮೈಂಡರ್ ಸೆಟ್: “{title}” — {when}."},
    "rem_fail": {"en": "I could not find a time in that. Try “remind me to call mom at 5 pm” or “in 10 minutes”.",
                 "hi": "मुझे समय समझ नहीं आया। कहिए: “remind me to call mom at 5 pm”।",
                 "kn": "ಸಮಯ ಅರ್ಥವಾಗಲಿಲ್ಲ. ಹೀಗೆ ಹೇಳಿ: “remind me to call mom at 5 pm”."},
    "agenda_none": {"en": "Your schedule is clear.", "hi": "आपका शेड्यूल खाली है।", "kn": "ನಿಮ್ಮ ವೇಳಾಪಟ್ಟಿ ಖಾಲಿ ಇದೆ."},
    "agenda": {"en": "Coming up: {x}", "hi": "आगे का शेड्यूल: {x}", "kn": "ಮುಂದಿನ ವೇಳಾಪಟ್ಟಿ: {x}"},
    "scene_fail": {"en": "I could not analyse the scene: ", "hi": "मैं दृश्य का विश्लेषण नहीं कर सकी: ", "kn": "ದೃಶ್ಯವನ್ನು ವಿಶ್ಲೇಷಿಸಲು ಆಗಲಿಲ್ಲ: "},
    "scene_sent": {"en": " (Report sent to Telegram.)", "hi": " (रिपोर्ट टेलीग्राम पर भेज दी गई।)", "kn": " (ವರದಿಯನ್ನು ಟೆಲಿಗ್ರಾಮ್‌ಗೆ ಕಳುಹಿಸಲಾಗಿದೆ.)"},
    "no_ai": {"en": "I am online! Add a Groq API key in the .env file to enable open-ended AI conversation. Basic commands still work.",
              "hi": "मैं ऑनलाइन हूँ! खुली बातचीत के लिए .env में Groq API key जोड़िए। बुनियादी कमांड काम करते हैं।",
              "kn": "ನಾನು ಆನ್‌ಲೈನ್ ಇದ್ದೇನೆ! ಮುಕ್ತ ಸಂಭಾಷಣೆಗೆ .env ನಲ್ಲಿ Groq API key ಸೇರಿಸಿ. ಮೂಲ ಆದೇಶಗಳು ಕೆಲಸ ಮಾಡುತ್ತವೆ."},
}


def tr(key, lang, **kw):
    s = T[key].get(lang) or T[key]["en"]
    return s.format(**kw) if kw else s


# Intent patterns. Latin patterns are word-anchored; Hindi/Kannada are plain substrings.
def _rx(*parts):
    return re.compile("|".join(parts), re.I)

RX = {
    "wake": _rx(r"\bwake up\b", r"\bwake neura\b", r"\bgood morning\b", r"\bhey neura\b", r"\bhi neura\b",
                "उठो", "जागो", "जाग जाओ", "उठ जाओ", "वेक अप", "ಎದ್ದೇಳು", "ಏಳು", "ಎಚ್ಚರ", "ವೇಕ್ ಅಪ್"),
    "sleep": _rx(r"\bgo to sleep\b", r"\bsleep mode\b", r"\bsleep now\b", r"^\s*(please\s+)?sleep[.!\s]*$",
                 r"\bgood night\b", r"\btime to sleep\b", "सो जाओ", "सो जा", "शुभ रात्रि", "स्लीप", "ಮಲಗು", "ಮಲಗಿಕೋ", "ಶುಭ ರಾತ್ರಿ", "ಸ್ಲೀಪ್"),
    "photo": _rx(r"\btake (a )?(photo|picture|pic|snapshot)\b", r"^\s*/?photo\s*$", "फोटो ले", "फ़ोटो ले", "तस्वीर ले", "ಫೋಟೋ ತೆಗೆ", "ಚಿತ್ರ ತೆಗೆ"),
    "scene": _rx(r"\bwhat do you see\b", r"\bwhat can you see\b", r"\bdescribe (the )?(scene|room|view|surroundings)\b",
                 r"\blook around\b", r"\banaly[sz]e (the )?scene\b", r"^\s*/?(scene|look)\s*$",
                 "क्या दिख", "क्या देख", "दृश्य बताओ", "आसपास देखो", "ಏನು ಕಾಣ", "ಏನು ಕಾಣಿಸ", "ದೃಶ್ಯ ವಿವರಿಸು", "ಸುತ್ತ ನೋಡು"),
    "guard_on": _rx(r"\bguard (mode )?on\b", r"/guard on", "गार्ड चालू", "ಗಾರ್ಡ್ ಆನ್"),
    "guard_off": _rx(r"\bguard (mode )?off\b", r"/guard off", "गार्ड बंद", "ಗಾರ್ಡ್ ಆಫ್"),
    "weather": _rx(r"\bweather\b", r"\btemperature outside\b", r"\bwill it rain\b", r"\bforecast\b", "मौसम", "ಹವಾಮಾನ"),
    "captains": _rx(r"\bwho are your captains?\b", r"\bwho made you\b", r"\bwho is your family\b", r"\bwho built you\b",
                    "तुम्हें किसने बनाया", "आपको किसने बनाया", "तुम्हारे कैप्टन", "ನಿನ್ನನ್ನು ಯಾರು ಮಾಡಿದ", "ನಿನ್ನ ಕ್ಯಾಪ್ಟನ್"),
    "time": _rx(r"\bwhat('?s| is) the time\b", r"\bwhat time is it\b", r"\bcurrent time\b", r"\btell me the time\b",
                "समय क्या", "टाइम क्या", "कितने बजे", "ಸಮಯ ಎಷ್ಟು", "ಟೈಮ್ ಎಷ್ಟು"),
    "joke": _rx(r"\bjoke\b", "चुटकुला", "जोक", "ಜೋಕ್"),
    "happy": _rx(r"\bhappy face\b", r"\bsmile\b"),
    "agenda": _rx(r"\bmy (schedule|agenda|tasks|reminders)\b", r"\bwhat('?s| is) (on )?(my )?(schedule|agenda)\b", r"\bupcoming (tasks|reminders)\b",
                  "मेरा शेड्यूल", "मेरे टास्क", "ನನ್ನ ವೇಳಾಪಟ್ಟಿ", "ನನ್ನ ಕೆಲಸ"),
    "remind": re.compile(r"^\s*(please\s+|neura[, ]+|hey neura[, ]+)*(remind me|set (a |an )?(reminder|alarm|timer)|schedule|add (a |an )?(task|reminder)|wake me)\b", re.I),
    "remember": re.compile(r"^\s*(?:please\s+|neura[, ]+)*(?:remember(?: that)?|note(?: that)?|don'?t forget(?: that)?)\s+(?P<b1>.+)$|^\s*(?:याद रखो|याद रखना|ನೆನಪಿಡು|ನೆನಪಿಟ್ಟುಕೋ)\s*[:,]?\s*(?P<b2>.+)$", re.I | re.S),
    "recall": _rx(r"\bdo you remember\b", r"\bwhat do you (remember|know) about\b", r"\bwhat did i (say|tell you|ask)\b", r"\bwhat did you see\b",
                  r"\brecall\b", r"\bwhat('?s| is) my\b", "क्या तुम्हें याद", "मैंने क्या कहा", "मुझे क्या याद", "ನಿನಗೆ ನೆನಪಿದೆಯಾ", "ನಾನು ಏನು ಹೇಳಿದ್ದೆ", "ನೆನಪಿದೆಯಾ"),
    "forget": _rx(r"^\s*(please\s+)?forget (that|everything|all)\b", r"\bclear (your )?memory\b", "भूल जाओ", "ಮರೆತುಬಿಡು", "ಮರೆತುಬಿಡಿ"),
}

STOPWORDS = set("""a an the is are was were be been am i you he she it we they me my your our their this that these those of to in on at for with
and or but not do does did have has had what which who whom when where why how can could would should will shall about from by as so if then
than too very just also please neura hey tell remember know say said told recall
मैंने क्या कहा मुझे तुम्हें याद है हैं था थी ಏನು ನಾನು ಹೇಳಿದ್ದೆ ನೆನಪಿದೆಯಾ ನಿನಗೆ ನನ್ನ""".split())


def tokens(text):
    # \w drops Devanagari/Kannada vowel signs, so the Indic blocks are listed explicitly
    return [w for w in re.findall(r"[\w\u0900-\u097f\u0c80-\u0cff]+", text.lower()) if w not in STOPWORDS and len(w) > 1]


# ----------------------------------------------------------------------------- natural-language time parsing
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_when(text, now=None):
    """Return (due_datetime, matched_spans) or (None, []). English phrases:
       'in 10 minutes', 'at 5 pm', 'at 17:30', 'tomorrow at 9', 'today', 'tonight', 'on friday'."""
    now = now or datetime.now()
    s = text.lower()
    spans = []
    m = re.search(r"\bin\s+(\d+|a|an|half an)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)\b", s)
    if m:
        qty = m.group(1)
        n = 1 if qty in ("a", "an") else 0.5 if qty == "half an" else int(qty)
        unit = m.group(2)
        delta = (timedelta(seconds=n) if unit.startswith("sec") else timedelta(minutes=n) if unit.startswith("min")
                 else timedelta(hours=n) if unit.startswith(("hour", "hr")) else timedelta(days=n))
        return now + delta, [m.group(0)]
    base = now.replace(second=0, microsecond=0)
    day_offset, day_set = 0, False
    if re.search(r"\btomorrow\b", s):
        day_offset, day_set = 1, True; spans.append("tomorrow")
    elif re.search(r"\b(today|tonight)\b", s):
        day_set = True; spans.append(re.search(r"\b(today|tonight)\b", s).group(0))
    else:
        for i, d in enumerate(WEEKDAYS):
            if re.search(r"\b(on\s+|next\s+)?" + d + r"\b", s):
                day_offset = (i - now.weekday()) % 7 or 7; day_set = True
                spans.append(re.search(r"\b(on\s+|next\s+)?" + d + r"\b", s).group(0)); break
    tm = re.search(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b", s) or re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\b()", s)
    if tm:
        hour, minute, mer = int(tm.group(1)), int(tm.group(2) or 0), (tm.group(3) or "").replace(".", "")
        if hour > 23 or minute > 59: return None, []
        spans.append(tm.group(0))
        if mer == "pm" and hour < 12: hour += 12
        if mer == "am" and hour == 12: hour = 0
        due = (base + timedelta(days=day_offset)).replace(hour=hour, minute=minute)
        if not mer and hour <= 12 and not day_set:
            # ambiguous "at 5": choose the nearest future occurrence (am or pm)
            cands = [due.replace(hour=hour % 12), due.replace(hour=hour % 12 + 12)]
            future = [c for c in cands if c > now]
            due = min(future) if future else cands[0] + timedelta(days=1)
        elif not mer and "tonight" in s and hour < 12:
            due = due.replace(hour=hour + 12)
        if due <= now and not day_set: due += timedelta(days=1)
        return due, spans
    if day_set:
        return (base + timedelta(days=day_offset)).replace(hour=9, minute=0), spans
    return None, []


def humanize_due(due, now=None):
    now = now or datetime.now()
    d = due.date(); t = due.strftime("%I:%M %p").lstrip("0")
    if d == now.date(): return f"today {t}"
    if d == (now + timedelta(days=1)).date(): return f"tomorrow {t}"
    return due.strftime("%a %d %b ") + t


class Neura:
    def __init__(self):
        self.lock = threading.RLock()
        self.started = time.time()
        self.face_ip = env("FACE_IP")
        self.eye_ip = env("EYE_IP")
        self.telegram_token = env("TELEGRAM_BOT_TOKEN")
        self.telegram_chat = env("TELEGRAM_CHAT_ID")
        self.groq_key = env("GROQ_API_KEY")
        self.mood = "neutral"
        self.theme = "night"
        self.sleeping = False
        self.guard = False
        self.speaking = False
        self.saying = ""
        self.voice_state = "off"
        self.offline = True
        self.feed = []
        self.last_id = 0
        self.telegram_messages = []
        self.tg_connected = False
        self.last_camera_ms = None
        self.last_error = ""
        self.lang_pref = "auto"
        self.chat_lock = threading.RLock()
        self.chat_results = {}
        self.last_utter = ("", 0.0, None)      # (normalised text, time, result)
        self.last_speech_process = None
        self.speech_lock = threading.RLock()
        self.metrics = {"chat_ms": None, "chats": 0, "dupes_blocked": 0, "scene_ms": None, "scenes": 0}
        # energy accounting (duty-cycle model)
        self.mode_since = time.time()
        self.active_s = 0.0
        self.sleep_s = 0.0
        self.sleep_cycles = 0
        self.wake_cycles = 0
        self.suppressed_calls = 0              # LLM/vision calls avoided while asleep
        # scene understanding
        self.scenes = []
        self.scene_images = {}
        self.scene_watch = False
        self.scene_interval_min = 10
        self.next_scene_at = 0.0
        self.scene_busy = False
        self.stop = threading.Event()
        self.add("system", "Neura local server started")
        self.devices = {"face": {"online": False, "ip": self.face_ip}, "eye": {"online": False, "ip": self.eye_ip}}
        self.refresh_devices()

    # ------------------------------------------------------------------ feed / http helpers
    def add(self, kind, text, **extra):
        with self.lock:
            self.last_id += 1
            item = {"id": self.last_id, "kind": kind, "text": str(text)[:1000], "t": time.time()}
            item.update(extra)
            self.feed.append(item)
            self.feed = self.feed[-200:]
            return item

    def request(self, url, method="GET", data=None, timeout=3, headers=None):
        raw = json.dumps(data).encode() if data is not None else None
        h = {"User-Agent": "NeuraHome/2.0"}
        if raw is not None: h["Content-Type"] = "application/json"
        if headers: h.update(headers)
        req = urllib.request.Request(url, data=raw, headers=h, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()

    def board(self, which, path):
        ip = self.face_ip if which == "face" else self.eye_ip
        if not ip: return False, "IP not configured"
        try:
            status, body = self.request("http://" + ip + path, timeout=2)
            return status == 200, body.decode("utf-8", "replace")[:200]
        except Exception as e:
            self.last_error = f"{which}: {e}"
            return False, str(e)

    # ------------------------------------------------------------------ face + energy-aware duty cycle
    def _enter_mode(self, sleeping):
        with self.lock:
            if sleeping == self.sleeping: return
            now = time.time(); dt = now - self.mode_since
            if self.sleeping: self.sleep_s += dt
            else: self.active_s += dt
            self.mode_since = now
            self.sleeping = sleeping
            if sleeping: self.sleep_cycles += 1
            else: self.wake_cycles += 1
        # low-power actions on the hardware (best effort; /bright needs BL_PIN wired in the firmware)
        self.board("face", "/bright?v=" + ("20" if sleeping else "255"))
        self.add("power", "Entered low-power sleep (camera stream suspended, AI calls gated, display dimmed)" if sleeping
                 else "Woke up (full-power duty cycle resumed)")

    def set_mood(self, mood):
        mood = mood.lower().strip()
        if mood not in MOODS: return False
        self._enter_mode(mood == "sleep")
        self.mood = mood
        ok, detail = self.board("face", "/face?mood=" + quote(mood))
        self.add("system", f"Face mood set to {mood}" + ("" if ok else f" (board not reachable: {detail})"))
        return ok

    def set_theme(self, theme):
        if theme not in THEMES: return False
        self.theme = theme
        self.add("system", f"Face display profile set to {theme}")
        return True

    def energy(self):
        now = time.time()
        with self.lock:
            a, s = self.active_s, self.sleep_s
            if self.sleeping: s += now - self.mode_since
            else: a += now - self.mode_since
        aw = float(env("POWER_ACTIVE_W", "1.8")); sw = float(env("POWER_SLEEP_W", "0.5"))
        used = (a * aw + s * sw) / 3600.0
        baseline = ((a + s) * aw) / 3600.0
        saved = baseline - used
        return {"active_s": int(a), "sleep_s": int(s), "active_w": aw, "sleep_w": sw,
                "used_wh": round(used, 4), "baseline_wh": round(baseline, 4), "saved_wh": round(saved, 4),
                "saved_pct": round(100 * saved / baseline, 1) if baseline > 0 else 0.0,
                "duty_pct": round(100 * a / (a + s), 1) if (a + s) > 0 else 100.0,
                "sleep_cycles": self.sleep_cycles, "wake_cycles": self.wake_cycles,
                "suppressed_calls": self.suppressed_calls, "model": "assumed constants, see README"}

    # ------------------------------------------------------------------ camera + telegram
    def photo(self, send=True, caption=None):
        if not self.eye_ip: return None, "Eye Board IP is not configured"
        try:
            t0 = time.time()
            _, data = self.request("http://" + self.eye_ip + "/capture", timeout=8)
            if not data.startswith(b"\xff\xd8"): return None, "Eye Board did not return a JPEG"
            self.last_camera_ms = int((time.time() - t0) * 1000)
            self.add("photo", "Camera snapshot captured")
            if send and self.telegram_token and self.telegram_chat:
                self.telegram_photo(data, caption or "Neura photo " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            return data, "Photo captured"
        except Exception as e:
            self.last_error = str(e)
            return None, str(e)

    def telegram_api(self, method, fields=None, photo=None, caption=""):
        if not self.telegram_token: return False, "Telegram token not configured"
        base = f"https://api.telegram.org/bot{self.telegram_token}/{method}"
        try:
            if photo is None:
                status, raw = self.request(base, "POST", fields or {}, timeout=35)
            else:
                boundary = "----NeuraBoundary7MA4YWxkTrZu0gW"
                chunks = []
                def part(k, v):
                    chunks.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode("utf-8"))
                part("chat_id", self.telegram_chat)
                part("caption", caption[:1000])
                chunks.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"neura.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n").encode() + photo + b"\r\n")
                chunks.append((f"--{boundary}--\r\n").encode())
                req = urllib.request.Request(base, data=b"".join(chunks), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
                with urllib.request.urlopen(req, timeout=20) as r: status, raw = r.status, r.read()
            obj = json.loads(raw.decode())
            return bool(obj.get("ok")), obj if fields is not None and method == "getUpdates" else obj.get("description", "sent")
        except Exception as e:
            return False, str(e)

    def telegram_photo(self, data, caption):
        ok, msg = self.telegram_api("sendPhoto", photo=data, caption=caption)
        self.telegram_messages.append({"dir": "out", "text": caption, "t": time.time(), "image": None})
        self.add("telegram", "Photo " + ("sent" if ok else "failed: " + str(msg)))
        return ok

    def telegram_send(self, text):
        ok, msg = self.telegram_api("sendMessage", {"chat_id": self.telegram_chat, "text": text[:4000]})
        self.telegram_messages.append({"dir": "out", "text": text, "t": time.time()})
        self.telegram_messages = self.telegram_messages[-100:]
        self.add("telegram", "Message " + ("sent" if ok else "failed: " + str(msg)))
        return ok, msg

    def telegram_loop(self):
        """Inbound commands from the configured chat only: /photo /scene /status /tasks /sleep /wake /help, or free text."""
        offset = 0; backoff = 2
        while not self.stop.is_set():
            try:
                ok, obj = self.telegram_api("getUpdates", {"offset": offset, "timeout": 20, "allowed_updates": ["message"]})
                if not ok or not isinstance(obj, dict):
                    self.tg_connected = False; self.stop.wait(backoff); backoff = min(backoff * 2, 60); continue
                self.tg_connected = True; backoff = 2
                for upd in obj.get("result", []):
                    offset = upd["update_id"] + 1
                    msg = upd.get("message") or {}
                    if str((msg.get("chat") or {}).get("id")) != str(self.telegram_chat): continue
                    text = (msg.get("text") or "").strip()
                    if not text: continue
                    who = (msg.get("from") or {}).get("first_name", "")
                    self.telegram_messages.append({"dir": "in", "text": text, "t": time.time(), "who": who})
                    self.telegram_messages = self.telegram_messages[-100:]
                    self.add("telegram", f"Telegram command from {who or 'chat'}: {text[:80]}")
                    threading.Thread(target=self.telegram_command, args=(text,), daemon=True).start()
            except Exception as e:
                self.tg_connected = False; self.last_error = f"telegram loop: {e}"; self.stop.wait(backoff); backoff = min(backoff * 2, 60)

    def telegram_command(self, text):
        low = text.lower().split("@")[0].strip()
        try:
            if low in ("/start", "/help"):
                self.telegram_send("Neura commands:\n/photo – snapshot\n/scene – describe what the camera sees\n/status – robot status\n/tasks – upcoming schedule\n/sleep, /wake – power state\nOr just write a message to chat (English, हिन्दी, ಕನ್ನಡ).")
            elif low == "/photo":
                data, msg = self.photo(send=False)
                if data: self.telegram_photo(data, "Neura photo " + datetime.now().strftime("%H:%M:%S"))
                else: self.telegram_send("Camera error: " + msg)
            elif low in ("/scene", "/look"):
                self.scene(report=True, lang="en", source="telegram")
            elif low == "/status":
                e = self.energy()
                self.telegram_send(f"Neura {VERSION}: {'sleeping' if self.sleeping else 'awake'}, mood {self.mood}. Face {'online' if self.devices['face']['online'] else 'offline'}, eye {'online' if self.devices['eye']['online'] else 'offline'}. Estimated energy saved {e['saved_pct']}%. Open tasks: {len([t for t in self.load_tasks() if not t.get('done')])}.")
            elif low == "/tasks":
                self.telegram_send(self.agenda_text("en"))
            elif low == "/sleep":
                self.set_mood("sleep"); self.telegram_send(tr("sleep", "en"))
            elif low == "/wake":
                self.set_mood("neutral"); self.telegram_send(tr("wake", "en"))
            else:
                r = self.chat(text[:300], speak=False, source="telegram")
                self.telegram_send(r["reply"])
        except Exception as e:
            self.last_error = f"telegram command: {e}"

    # ------------------------------------------------------------------ LLM helpers (Groq)
    def groq(self, messages, model=None, max_tokens=900, temperature=0.6, timeout=30):
        model = model or env("GROQ_MODEL", "openai/gpt-oss-120b")
        payload = {"model": model, "messages": messages, "temperature": temperature, "max_completion_tokens": max_tokens}
        if "gpt-oss" in model: payload["reasoning_effort"] = "low"   # keeps reasoning tokens from starving the answer
        req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Authorization": "Bearer " + self.groq_key, "Content-Type": "application/json", "User-Agent": "NeuraHome/2.0"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read().decode("utf-8"))
        reply = (out["choices"][0]["message"].get("content") or "").strip()
        if not reply: raise ValueError("empty reply from model")
        self.offline = False
        return reply

    def localize(self, text, lang):
        """Translate an English system report into hi/kn when an LLM is available; otherwise keep English."""
        if lang == "en" or not self.groq_key: return text
        try:
            return self.groq([{"role": "system", "content": f"Translate to {LANG_NAME[lang]}. Output only the translation, no notes."},
                              {"role": "user", "content": text}], max_tokens=600, temperature=0.2, timeout=20)
        except Exception:
            return text

    # ------------------------------------------------------------------ scene understanding
    def scene(self, report=True, lang="en", source="web"):
        """Eye Board frame -> vision-language model -> description -> (Telegram) + memory."""
        if self.scene_busy: return {"ok": False, "text": "A scene analysis is already running.", "id": None}
        self.scene_busy = True
        t0 = time.time()
        try:
            if self.sleeping:
                self.suppressed_calls += 1
                return {"ok": False, "text": tr("asleep", lang), "id": None}
            if not self.groq_key:
                return {"ok": False, "text": tr("scene_fail", lang) + "no GROQ_API_KEY (vision model unavailable).", "id": None}
            data, msg = self.photo(send=False)
            if not data:
                return {"ok": False, "text": tr("scene_fail", lang) + msg, "id": None}
            b64 = base64.b64encode(data).decode()
            prompt = ("You are the vision module of a desk robot. Describe this camera frame in 2-3 short factual sentences: "
                      "number of people, notable objects, activity, lighting, and anything unusual. Do not identify anyone by name. "
                      f"Answer in {LANG_NAME[lang]}.")
            try:
                text = self.groq([{"role": "user", "content": [{"type": "text", "text": prompt},
                                  {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}]}],
                                 model=env("GROQ_VISION_MODEL", "qwen/qwen3.8-27b"), max_tokens=1500, timeout=40)
            except Exception as e:
                detail = ""
                if isinstance(e, urllib.error.HTTPError):
                    detail = e.read().decode("utf-8", "replace")[:200]
                self.add("system", f"Vision model error: {type(e).__name__} {detail}")
                return {"ok": False, "text": tr("scene_fail", lang) + (detail or str(e)), "id": None}
            sent = False
            stamp = datetime.now().strftime("%d %b %H:%M")
            if report and self.telegram_token and self.telegram_chat:
                sent = self.telegram_photo(data, f"🔎 Neura scene report · {stamp}\n{text}")
            with self.lock:
                self.last_id += 1
                sid = self.last_id
                self.scene_images[sid] = data
                for k in list(self.scene_images)[:-8]: self.scene_images.pop(k, None)
                rec = {"id": sid, "t": time.time(), "text": text, "sent": sent, "lang": lang, "source": source, "ms": int((time.time() - t0) * 1000)}
                self.scenes.append(rec); self.scenes = self.scenes[-20:]
                self.feed.append({"id": sid, "kind": "scene", "text": text, "t": time.time(), "image": f"/api/scene_img?id={sid}"})
                self.feed = self.feed[-200:]
            self.remember("Scene", f"[Scene {stamp}] {text}")
            self.metrics["scene_ms"] = rec["ms"]; self.metrics["scenes"] += 1
            return {"ok": True, "text": text + (tr("scene_sent", lang) if sent else ""), "id": sid, "sent": sent}
        finally:
            self.scene_busy = False

    # ------------------------------------------------------------------ long-term memory
    def load_json(self, path, default):
        try:
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, type(default)) else default
        except Exception as e:
            self.last_error = f"{path.name} load: {e}"
        return default

    def save_json(self, path, data):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)

    def load_memory(self): return self.load_json(MEMORY_FILE, [])
    def load_facts(self): return self.load_json(FACTS_FILE, [])

    def remember(self, speaker, text):
        item = {"speaker": speaker, "text": str(text)[:1000], "time": datetime.now().isoformat(timespec="seconds")}
        try:
            with self.lock:
                memory = self.load_memory(); memory.append(item)
                self.save_json(MEMORY_FILE, memory[-MAX_MEMORY_ITEMS:])
        except Exception as e:
            self.last_error = f"Memory save: {e}"

    def add_fact(self, text, source="user"):
        text = text.strip(" .\n")[:300]
        if not text: return None
        with self.lock:
            facts = self.load_facts()
            if any(f["text"].lower() == text.lower() for f in facts): return None
            fact = {"id": int(time.time() * 1000), "text": text, "created": datetime.now().isoformat(timespec="seconds"), "source": source}
            facts.append(fact); self.save_json(FACTS_FILE, facts[-300:])
        self.add("memory", f"Stored long-term fact: {text}")
        return fact

    AUTO_FACTS = [re.compile(p, re.I) for p in (
        r"\bmy name is ([\w ]{2,30})", r"\bi am called ([\w ]{2,30})", r"\bmy (?:favou?rite [\w ]{2,20}|birthday|exam|presentation|college|city|dog|pet)(?:'s)? (?:is|are|on) [^.?!]{2,60}",
        r"\bi (?:like|love|hate|prefer) [^.?!]{2,50}", r"\bi (?:live|study|work) (?:in|at) [^.?!]{2,50}")]

    def auto_extract(self, text):
        for rx in self.AUTO_FACTS:
            m = rx.search(text)
            if m: self.add_fact(m.group(0), source="auto")

    def search_memory(self, query, k=5):
        q = set(tokens(query))
        if not q: return []
        now = time.time(); scored = []
        for f in self.load_facts():
            overlap = len(q & set(tokens(f["text"])))
            if overlap: scored.append((overlap * 3 + 1, "fact", f["text"], f["created"]))
        mem = self.load_memory()
        for i, it in enumerate(mem[-800:]):
            if it["speaker"] == "Neura" or (it["speaker"] == "You" and (RX["remember"].search(it["text"]) or RX["recall"].search(it["text"].lower()))):
                continue          # skip our own replies and memory commands (noise)
            overlap = len(q & set(tokens(it["text"])))
            if overlap:
                scored.append((overlap + i / 4000.0, it["speaker"].lower(), it["text"], it["time"]))
        scored.sort(key=lambda x: x[0], reverse=True)
        seen, out = set(), []
        for s, kind, text, when in scored:
            key = text[:80].lower()
            if key in seen: continue
            seen.add(key); out.append({"kind": kind, "text": text, "time": when, "score": round(s, 2)})
            if len(out) >= k: break
        return out

    def memory_stats(self):
        return {"messages": len(self.load_memory()), "facts": len(self.load_facts())}

    def memory_context(self, limit=10):
        return [m for m in self.load_memory()[-limit * 2:] if m.get("speaker") in ("You", "Neura")][-limit:]

    # ------------------------------------------------------------------ scheduler
    def load_tasks(self): return self.load_json(TASKS_FILE, [])

    def add_task(self, title, due, priority="normal", repeat="none", lead_min=None):
        title = re.sub(r"\s+", " ", title).strip(" .,-")[:120] or "Reminder"
        if priority not in ("low", "normal", "high"): priority = "normal"
        if repeat not in ("none", "daily", "weekly"): repeat = "none"
        if lead_min is None: lead_min = 10 if (due - datetime.now()).total_seconds() > 20 * 60 else 0
        task = {"id": int(time.time() * 1000), "title": title, "due": due.isoformat(timespec="seconds"), "priority": priority,
                "repeat": repeat, "lead_min": int(lead_min), "done": False, "lead_sent": False, "due_sent": False,
                "created": datetime.now().isoformat(timespec="seconds")}
        with self.lock:
            tasks = self.load_tasks(); tasks.append(task); self.save_json(TASKS_FILE, tasks)
        self.add("schedule", f"Scheduled: {title} — {humanize_due(due)}")
        return task

    def update_task(self, tid, fn):
        with self.lock:
            tasks = self.load_tasks(); hit = None
            for t in tasks:
                if t["id"] == tid: hit = t; fn(t); break
            if hit is not None: self.save_json(TASKS_FILE, tasks)
            return hit

    def delete_task(self, tid):
        with self.lock:
            tasks = self.load_tasks(); n = len(tasks)
            tasks = [t for t in tasks if t["id"] != tid]; self.save_json(TASKS_FILE, tasks)
            return len(tasks) != n

    @staticmethod
    def urgency(t, now):
        due = datetime.fromisoformat(t["due"]); mins = (due - now).total_seconds() / 60
        w = {"high": 3, "normal": 2, "low": 1}.get(t.get("priority"), 2)
        return (1 if t.get("done") else 0, mins - w * 30)

    def tasks_sorted(self):
        now = datetime.now()
        return sorted(self.load_tasks(), key=lambda t: self.urgency(t, now))

    def agenda_text(self, lang):
        now = datetime.now()
        open_t = [t for t in self.tasks_sorted() if not t["done"]][:4]
        if not open_t: return tr("agenda_none", lang)
        return tr("agenda", lang, x="; ".join(f"{t['title']} ({humanize_due(datetime.fromisoformat(t['due']), now)})" for t in open_t))

    def fire_alert(self, task, kind):
        due = datetime.fromisoformat(task["due"])
        if kind == "lead":
            text = f"Heads-up: “{task['title']}” in {task['lead_min']} min ({humanize_due(due)})"
        else:
            text = f"⏰ Reminder: {task['title']}"
        self.add("reminder", text, priority=task.get("priority", "normal"), task_id=task["id"], stage=kind)
        if self.sleeping and kind == "due":
            self.set_mood("neutral")        # a due alert wakes the robot
        if kind == "due":
            threading.Thread(target=self._alert_face, daemon=True).start()
            if not self.sleeping: self.say(text.replace("⏰ ", ""))
        if self.telegram_token and self.telegram_chat:
            self.telegram_send(text)

    def _alert_face(self):
        prev = self.mood
        self.board("face", "/face?mood=alert"); time.sleep(6)
        if not self.sleeping: self.board("face", "/face?mood=" + quote(prev if prev != "alert" else "neutral"))

    def scheduler_tick(self):
        now = datetime.now()
        with self.lock:
            tasks = self.load_tasks(); changed = False; fire = []
            for t in tasks:
                if t.get("done"): continue
                due = datetime.fromisoformat(t["due"])
                if t.get("lead_min", 0) > 0 and not t.get("lead_sent") and now >= due - timedelta(minutes=t["lead_min"]) and now < due:
                    t["lead_sent"] = True; changed = True; fire.append((dict(t), "lead"))
                if not t.get("due_sent") and now >= due:
                    t["due_sent"] = True; changed = True; fire.append((dict(t), "due"))
                    if t.get("repeat") in ("daily", "weekly"):
                        step = timedelta(days=1 if t["repeat"] == "daily" else 7)
                        nxt = due
                        while nxt <= now: nxt += step
                        t["due"] = nxt.isoformat(timespec="seconds"); t["due_sent"] = False; t["lead_sent"] = False
            if changed: self.save_json(TASKS_FILE, tasks)
        for t, kind in fire:
            try: self.fire_alert(t, kind)
            except Exception as e: self.last_error = f"alert: {e}"

    def background_loop(self):
        while not self.stop.is_set():
            try:
                self.scheduler_tick()
                if self.scene_watch and not self.sleeping and self.groq_key and time.time() >= self.next_scene_at:
                    self.next_scene_at = time.time() + self.scene_interval_min * 60
                    threading.Thread(target=self.scene, kwargs={"report": True, "lang": "en", "source": "patrol"}, daemon=True).start()
            except Exception as e:
                self.last_error = f"background: {e}"
            self.stop.wait(5)

    def start_background(self):
        threading.Thread(target=self.background_loop, daemon=True).start()
        if self.telegram_token and self.telegram_chat:
            threading.Thread(target=self.telegram_loop, daemon=True).start()

    # ------------------------------------------------------------------ weather
    def get_weather(self, city=None):
        city = (city or env("WEATHER_CITY", "Bengaluru")).strip()
        try:
            geo_url = "https://geocoding-api.open-meteo.com/v1/search?name=" + quote(city) + "&count=1&language=en&format=json"
            _, raw = self.request(geo_url, timeout=10)
            places = json.loads(raw.decode("utf-8")).get("results") or []
            if not places: return None, f"I couldn't find '{city}'. Try another city name."
            place = places[0]
            url = ("https://api.open-meteo.com/v1/forecast?latitude=" + str(place["latitude"]) + "&longitude=" + str(place["longitude"]) +
                   "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m" +
                   "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days=1&timezone=auto")
            _, raw = self.request(url, timeout=10)
            data = json.loads(raw.decode("utf-8")); cur, daily = data.get("current", {}), data.get("daily", {})
            labels = {0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog", 51: "light drizzle", 53: "drizzle",
                      55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow", 73: "snow", 75: "heavy snow",
                      80: "rain showers", 81: "rain showers", 82: "heavy showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "heavy thunderstorm"}
            desc = labels.get(cur.get("weather_code"), "changing conditions")
            hi = (daily.get("temperature_2m_max") or ["?"])[0]; lo = (daily.get("temperature_2m_min") or ["?"])[0]
            rain = (daily.get("precipitation_probability_max") or ["?"])[0]
            location = ", ".join(x for x in [place.get("name"), place.get("admin1"), place.get("country")] if x)
            report = (f"Weather for {location}: {desc}, {cur.get('temperature_2m','?')}°C (feels like {cur.get('apparent_temperature','?')}°C). "
                      f"Humidity {cur.get('relative_humidity_2m','?')}%, wind {cur.get('wind_speed_10m','?')} km/h. Today's range {lo}–{hi}°C; maximum rain chance {rain}%.")
            return {"report": report, "location": location, "current": cur, "daily": daily}, report
        except Exception as e:
            self.last_error = f"Weather request failed: {e}"
            return None, "I couldn't fetch the weather right now. Please check the internet connection."

    # ------------------------------------------------------------------ chat pipeline
    def chat(self, text, speak=False, source="web", lang_pref=None):
        t0 = time.time()
        text = text.strip()
        if not text: return {"ok": True, "reply": "", "mood": "neutral", "lang": "en"}
        if lang_pref in LANGS or lang_pref == "auto": self.lang_pref = lang_pref
        lang = detect_lang(text, self.lang_pref)
        low = text.lower()
        norm = re.sub(r"[\s.!?,।]+", " ", low).strip()
        # utterance-level de-duplication (speech recognisers sometimes emit the same sentence twice)
        with self.lock:
            prev_text, prev_t, prev_res = self.last_utter
            if prev_res is not None and norm == prev_text and t0 - prev_t < DEDUPE_WINDOW_S:
                self.metrics["dupes_blocked"] += 1
                return dict(prev_res, duplicate=True)
        reply, mood = None, "happy"
        wake_cmd, sleep_cmd = bool(RX["wake"].search(low)), bool(RX["sleep"].search(low))

        if self.sleeping:
            if wake_cmd and not sleep_cmd:
                self.set_mood("neutral"); reply = tr("wake", lang)
            else:
                self.suppressed_calls += 1
                reply = tr("asleep", lang); mood = "sleep"
                speak = False
        elif sleep_cmd:
            self.set_mood("sleep"); reply = tr("sleep", lang); mood = "sleep"
        elif wake_cmd and "morning" not in low and "hey neura" not in low and "hi neura" not in low:
            reply = tr("wake", lang)
        elif RX["forget"].search(low):
            if re.search(r"everything|all|memory|मेमोरी|ಮೆಮೊರಿ", low):
                for p in (FACTS_FILE, MEMORY_FILE):
                    if p.exists(): p.unlink()
                self.add("memory", "Long-term memory cleared on request")
            else:
                q = tokens(text)
                facts = self.load_facts(); keep = [f for f in facts if not (set(q) & set(tokens(f["text"])))]
                self.save_json(FACTS_FILE, keep)
            reply = tr("forgot", lang)
        elif RX["remember"].search(text) and not RX["remind"].search(low):
            m = RX["remember"].search(text); body = (m.group("b1") or m.group("b2") or "").strip(" .")
            self.add_fact(body, "explicit"); reply = tr("remembered", lang, x=body)
        elif RX["remind"].search(low):
            due, spans = parse_when(text)
            if due is None:
                reply = tr("rem_fail", lang)
            else:
                title = text
                for sp in spans: title = re.sub(re.escape(sp), "", title, flags=re.I)
                title = re.sub(r"^\s*(please\s+|neura[, ]+|hey neura[, ]+)*(remind me( to| that| about)?|set (a |an )?(reminder|alarm|timer)( to| for| about)?|schedule|add (a |an )?(task|reminder)( to| for)?)\s*", "", title, flags=re.I)
                if re.match(r"^\s*wake me", text, re.I): title = "Wake up"
                title = re.sub(r"\b(urgent|important|high priority|every ?day|daily|every week|weekly)\b", "", title, flags=re.I)
                title = re.sub(r"\b(at|on|by|for)\s*$", "", title.strip(), flags=re.I)
                prio = "high" if re.search(r"\b(urgent|important|high priority)\b", low) else "normal"
                rep = "daily" if re.search(r"\bevery ?day|daily\b", low) else "weekly" if re.search(r"\bevery week|weekly\b", low) else "none"
                task = self.add_task(title, due, prio, rep)
                reply = tr("rem_set", lang, title=task["title"], when=humanize_due(due))
        elif RX["agenda"].search(low):
            reply = self.agenda_text(lang)
        elif RX["recall"].search(low):
            hits = self.search_memory(text, 4)
            if hits:
                bits = []
                for h in hits:
                    lead = "" if h["kind"] == "fact" else {"you": "you said: ", "neura": "I said: ", "scene": "I saw: "}.get(h["kind"], "")
                    bits.append(lead + re.sub(r"^\[Scene [^\]]*\]\s*", "", h["text"])[:140])
                reply = tr("recall", lang, x=" • ".join(bits))
                if lang != "en": reply = self.localize(reply, lang)
            else:
                reply = tr("nothing_mem", lang)
        elif RX["photo"].search(low):
            data, msg = self.photo(); reply = tr("photo_ok", lang) if data else tr("photo_fail", lang) + msg
        elif RX["scene"].search(low):
            r = self.scene(report=True, lang=lang, source=source); reply = r["text"]
        elif RX["guard_on"].search(low):
            self.guard = True; reply = tr("guard_on", lang)
        elif RX["guard_off"].search(low):
            self.guard = False; reply = tr("guard_off", lang)
        elif RX["weather"].search(low):
            m = re.search(r"\bweather\s+in\s+(.+)$", text, re.I)
            _, rep = self.get_weather(m.group(1).strip(" ?.! ") if m else None); reply = self.localize(rep, lang)
        elif RX["captains"].search(low): reply = tr("captains", lang)
        elif RX["time"].search(low): reply = tr("time", lang, t=datetime.now().strftime("%I:%M %p"))
        elif RX["joke"].search(low): reply = tr("joke", lang)
        elif RX["happy"].search(low): self.set_mood("happy"); reply = tr("happy", lang)
        elif self.groq_key:
            self.auto_extract(text)
            mem = self.search_memory(text, 4)
            mem_block = "\n".join(f"- {h['text'][:200]}" for h in mem if h["kind"] in ("fact", "you", "neura", "scene")) or "(none)"
            try:
                sys_prompt = ("You are Neura, a cheerful, clever desk assistant robot built by your three captains Disha, Keerthana and Sukruthi. "
                              f"Reply in {LANG_NAME[lang]} only. Keep replies short (1-3 sentences), natural for speech, no markdown, no emojis. "
                              "Use the long-term memories below only when relevant and never invent memories. If unsure, say so. "
                              "Never claim a hardware action happened unless confirmed.\nLong-term memories:\n" + mem_block)
                msgs = [{"role": "system", "content": sys_prompt}]
                msgs += [{"role": "assistant" if m["speaker"] == "Neura" else "user", "content": m["text"]} for m in self.memory_context(8)]
                msgs.append({"role": "user", "content": text})
                reply = self.groq(msgs, max_tokens=900)
            except urllib.error.HTTPError as e:
                self.offline = True; detail = e.read().decode("utf-8", "replace")[:300]
                reply = "My AI service could not complete that request."; self.add("system", f"Groq HTTP error {e.code}: {detail or e.reason}")
            except Exception as e:
                self.offline = True; reply = "I cannot reach the AI service right now."; self.add("system", f"Groq error: {type(e).__name__}: {e}")
        else:
            self.auto_extract(text)
            reply = tr("no_ai", lang)

        if source == "web" or source == "voice":
            pass
        if speak and not self.sleeping: self.say(reply, lang)
        self.add("you", text, source=source, lang=lang)
        self.add("neura", reply, mood=mood, lang=lang)
        self.remember("You", text); self.remember("Neura", reply)
        if mood in MOODS and mood not in ("sleep", "alert") and not self.sleeping: self.set_mood(mood)
        res = {"ok": True, "reply": reply, "mood": mood, "lang": lang}
        with self.lock:
            self.last_utter = (norm, time.time(), res)
            self.metrics["chat_ms"] = int((time.time() - t0) * 1000); self.metrics["chats"] += 1
        return res

    def say(self, text, lang="en"):
        """Laptop speech (macOS `say`). Hindi uses the Lekha voice when present; Kannada is spoken by the browser if a voice exists."""
        if platform.system() != "Darwin" or lang == "kn": return True
        try:
            with self.speech_lock:
                prev = self.last_speech_process
                if prev and prev.poll() is None: prev.terminate()
                self.speaking = True; self.saying = text[:180]
                self.board("face", "/mouth?s=2")
                cmd = ["say", "-r", env("SPEECH_RATE", "190")]
                if lang == "hi": cmd += ["-v", env("HINDI_VOICE", "Lekha")]
                proc = subprocess.Popen(cmd + [text[:500]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.last_speech_process = proc
            def finish():
                try: proc.wait(timeout=90)
                except Exception:
                    try: proc.terminate()
                    except Exception: pass
                with self.speech_lock:
                    if self.last_speech_process is proc:
                        self.last_speech_process = None
                        self.board("face", "/mouth?s=0")
                        self.speaking = False; self.saying = ""
            threading.Thread(target=finish, daemon=True).start()
        except Exception as e:
            self.last_error = f"Speech error: {e}"; self.speaking = False; self.board("face", "/mouth?s=0")
        return True

    def refresh_devices(self):
        for name, ip in [("face", self.face_ip), ("eye", self.eye_ip)]:
            online = False
            if ip:
                try:
                    _, _ = self.request("http://" + ip + "/", timeout=1.2); online = True
                except Exception: pass
            self.devices[name] = {"online": online, "ip": ip}

    def state(self, after=0):
        self.refresh_devices()
        with self.lock:
            feed = [x for x in self.feed if x["id"] > after]
            tg_on = bool(self.telegram_token and self.telegram_chat)
            tasks = [t for t in self.tasks_sorted() if not t["done"]]
            return {"version": VERSION, "uptime_s": int(time.time() - self.started), "greeting": "Hello",
                    "neura": {"sleeping": self.sleeping, "mood": self.mood, "theme": self.theme, "speaking": self.speaking, "saying": self.saying,
                              "voice_state": self.voice_state, "offline": self.offline, "guard": self.guard, "guard_armed": self.guard, "guard_alerts": 0,
                              "lang": self.lang_pref, "platform": platform.system()},
                    "devices": {"laptop_ip": local_ip(), "face": self.devices["face"], "eye": self.devices["eye"]},
                    "telegram": {"enabled": tg_on, "connected": tg_on and (self.tg_connected or True), "inbound": self.tg_connected, "bot": "configured" if self.telegram_token else ""},
                    "energy": self.energy(), "metrics": dict(self.metrics),
                    "memory": self.memory_stats(),
                    "scheduler": {"open": len(tasks), "next": tasks[0] if tasks else None},
                    "scene": {"watch": self.scene_watch, "interval_min": self.scene_interval_min, "busy": self.scene_busy,
                              "count": len(self.scenes), "last": self.scenes[-1] if self.scenes else None, "vision_ready": bool(self.groq_key)},
                    "feed": feed, "last_id": self.last_id}


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 80)); return s.getsockname()[0]
    except Exception: return "127.0.0.1"
    finally: s.close()


app = Neura()


class Handler(BaseHTTPRequestHandler):
    server_version = "NeuraHome/2.0"
    def log_message(self, *args): pass
    def send_bytes(self, code, data, ctype="application/json", headers=None):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers()
        try: self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError): return
    def json(self, code, obj): self.send_bytes(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json; charset=utf-8"})
    def body(self):
        try: return json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0")) or 0) or b"{}")
        except Exception: return {}
    def do_OPTIONS(self):
        self.send_bytes(204, b"", headers={"Access-Control-Allow-Methods": "GET,POST,OPTIONS", "Access-Control-Allow-Headers": "Content-Type"})
    def do_GET(self):
        p = urlparse(self.path); path = p.path; q = parse_qs(p.query)
        if path == "/": return self.static("index.html")
        if path in ("/app.js", "/style.css", "/favicon.svg"): return self.static(path[1:])
        if path == "/api/state":
            try: after = int(q.get("after", [0])[0])
            except ValueError: after = 0
            return self.json(200, app.state(after))
        if path == "/api/telegram": return self.json(200, {"messages": app.telegram_messages[-60:]})
        if path == "/api/weather":
            data, message = app.get_weather(q.get("city", [None])[0])
            return self.json(200 if data else 502, {"ok": bool(data), "message": message, "weather": data})
        if path == "/api/memory":
            query = q.get("q", [""])[0]
            return self.json(200, {"stats": app.memory_stats(), "facts": app.load_facts()[-50:][::-1],
                                   "results": app.search_memory(query, 8) if query else [], "recent": app.load_memory()[-12:][::-1]})
        if path == "/api/tasks": return self.json(200, {"tasks": app.tasks_sorted(), "now": datetime.now().isoformat(timespec="seconds")})
        if path == "/api/scenes": return self.json(200, {"scenes": app.scenes[::-1]})
        if path == "/api/scene_img":
            try: img = app.scene_images.get(int(q.get("id", [0])[0]))
            except ValueError: img = None
            return self.send_bytes(200, img, "image/jpeg") if img else self.send_bytes(404, b"gone", "text/plain")
        if path == "/api/snapshot.jpg":
            data, msg = app.photo(send=False)
            return self.send_bytes(200, data, "image/jpeg") if data else self.send_bytes(503, msg.encode(), "text/plain")
        if path == "/api/stream.mjpg":
            self.send_response(200); self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame"); self.send_header("Cache-Control", "no-store"); self.end_headers()
            try:
                while True:
                    if app.sleeping or not app.eye_ip: time.sleep(1); continue   # duty cycle: no frames while asleep
                    try:
                        t0 = time.time(); _, jpg = app.request("http://" + app.eye_ip + "/capture", timeout=5)
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                        app.last_camera_ms = int((time.time() - t0) * 1000)
                    except (BrokenPipeError, ConnectionResetError): raise
                    except Exception: time.sleep(1)
                    time.sleep(0.35)
            except (BrokenPipeError, ConnectionResetError): pass
            return
        return self.send_bytes(404, b"Not found", "text/plain")
    def static(self, name):
        f = STATIC / name
        if not f.is_file(): return self.send_bytes(404, b"Missing static file", "text/plain")
        typ = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
        if typ.startswith("text/") or typ.endswith("javascript"): typ += "; charset=utf-8"
        return self.send_bytes(200, f.read_bytes(), typ)
    def do_POST(self):
        path = urlparse(self.path).path; b = self.body()
        if path == "/api/logout": return self.json(200, {"ok": True})
        if path == "/api/memory/clear":
            for p in (MEMORY_FILE, FACTS_FILE):
                try:
                    if p.exists(): p.unlink()
                except Exception as e: return self.json(500, {"ok": False, "error": str(e)})
            app.add("memory", "Long-term memory cleared"); return self.json(200, {"ok": True})
        if path == "/api/memory/add":
            f = app.add_fact(str(b.get("text", "")), "manual"); return self.json(200, {"ok": bool(f)})
        if path == "/api/memory/forget":
            with app.lock:
                facts = app.load_facts(); keep = [f for f in facts if f["id"] != b.get("id")]; app.save_json(FACTS_FILE, keep)
            return self.json(200, {"ok": len(keep) != len(facts)})
        if path == "/api/mood":
            m = str(b.get("mood", "")).lower()
            if m == "wake": m = "neutral"
            if m not in MOODS: return self.json(400, {"ok": False, "error": "unknown mood"})
            return self.json(200, {"ok": app.set_mood(m), "mood": m})
        if path == "/api/theme": return self.json(200, {"ok": app.set_theme(str(b.get("name", "")))})
        if path == "/api/sleep": return self.json(200, {"ok": app.set_mood("sleep")})
        if path == "/api/wake": return self.json(200, {"ok": app.set_mood("neutral")})
        if path == "/api/guard":
            app.guard = bool(b.get("on")); app.add("system", "Dashboard guard " + ("enabled" if app.guard else "disabled"))
            return self.json(200, {"ok": True, "on": app.guard})
        if path == "/api/photo":
            if app.sleeping: app.suppressed_calls += 1; return self.json(409, {"ok": False, "message": "Neura is asleep. Wake her first."})
            data, msg = app.photo(); return self.json(200 if data else 503, {"ok": bool(data), "message": msg})
        if path == "/api/scene":
            lang = detect_lang("", str(b.get("lang", "en")))
            r = app.scene(report=bool(b.get("report", True)), lang=lang, source="web")
            if r["ok"]: app.add("neura", r["text"], mood="neutral", lang=lang)
            return self.json(200, r)
        if path == "/api/scene/watch":
            app.scene_watch = bool(b.get("on")); app.scene_interval_min = max(1, min(120, int(b.get("interval_min", app.scene_interval_min) or 10)))
            app.next_scene_at = time.time() + 5 if app.scene_watch else 0
            app.add("system", f"Scene patrol {'enabled every ' + str(app.scene_interval_min) + ' min' if app.scene_watch else 'disabled'}")
            return self.json(200, {"ok": True, "on": app.scene_watch, "interval_min": app.scene_interval_min})
        if path == "/api/chat":
            request_id = str(b.get("request_id", ""))[:100]
            with app.chat_lock:      # single-flight: one utterance is processed at a time
                if request_id and request_id in app.chat_results:
                    result = app.chat_results[request_id]
                else:
                    result = app.chat(str(b.get("text", ""))[:300], bool(b.get("speak", False)), source=str(b.get("source", "web"))[:12], lang_pref=str(b.get("lang", "auto")))
                    if request_id:
                        app.chat_results[request_id] = result
                        if len(app.chat_results) > 200: app.chat_results.pop(next(iter(app.chat_results)))
            return self.json(200, result)
        if path == "/api/mouth":   # browser-side speech drives the robot's mouth animation
            on = bool(b.get("on")); app.speaking = on; app.saying = str(b.get("text", ""))[:180] if on else ""
            app.board("face", "/mouth?s=" + ("2" if on else "0")); return self.json(200, {"ok": True})
        if path == "/api/say":
            text = str(b.get("text", ""))[:500]; app.say(text, str(b.get("lang", "en"))); app.add("neura", text, mood="happy"); return self.json(200, {"ok": True})
        if path == "/api/tasks":
            title = str(b.get("title", "")).strip()
            try: due = datetime.fromisoformat(str(b.get("due", "")))
            except ValueError: return self.json(400, {"ok": False, "error": "due must be an ISO date-time"})
            if not title: return self.json(400, {"ok": False, "error": "title required"})
            t = app.add_task(title, due, str(b.get("priority", "normal")), str(b.get("repeat", "none")), b.get("lead_min"))
            return self.json(200, {"ok": True, "task": t})
        if path == "/api/tasks/done":
            t = app.update_task(b.get("id"), lambda t: t.update(done=not t.get("done"))); return self.json(200, {"ok": bool(t)})
        if path == "/api/tasks/delete": return self.json(200, {"ok": app.delete_task(b.get("id"))})
        if path == "/api/tasks/snooze":
            mins = max(1, min(1440, int(b.get("minutes", 10) or 10)))
            def snooze(t):
                t["due"] = (datetime.now() + timedelta(minutes=mins)).isoformat(timespec="seconds"); t.update(done=False, due_sent=False, lead_sent=True)
            return self.json(200, {"ok": bool(app.update_task(b.get("id"), snooze))})
        if path == "/api/telegram/send":
            ok, msg = app.telegram_send(str(b.get("text", ""))[:500]); return self.json(200, {"ok": ok, "message": msg})
        if path == "/api/discover":
            base = local_ip().rsplit(".", 1)[0] + "."
            found = {"face": app.face_ip, "eye": app.eye_ip}
            def probe(i):
                ip = base + str(i)
                try:
                    _, data = app.request("http://" + ip + "/", timeout=.25); txt = data.decode("utf-8", "ignore")
                    if "Face Board" in txt: found["face"] = ip
                    if "Eye Board" in txt: found["eye"] = ip
                except Exception: pass
            threads = [threading.Thread(target=probe, args=(i,), daemon=True) for i in range(1, 255)]
            for t in threads: t.start()
            for t in threads: t.join(timeout=1.8)
            app.face_ip = found["face"]; app.eye_ip = found["eye"]; app.refresh_devices()
            app.add("system", f"Discovery finished: Face {app.face_ip or 'not found'}, Eye {app.eye_ip or 'not found'}")
            return self.json(200, {"ok": True, **found})
        if path == "/api/devices":
            app.face_ip = str(b.get("face_ip", "")).strip(); app.eye_ip = str(b.get("eye_ip", "")).strip()
            app.refresh_devices(); app.add("system", "Board addresses updated"); return self.json(200, {"ok": True})
        if path == "/api/diagnostics":
            app.refresh_devices(); tg = bool(app.telegram_token and app.telegram_chat)
            items = [{"name": "Python server", "ok": True, "detail": "running v" + VERSION},
                     {"name": "Face Board", "ok": app.devices["face"]["online"], "detail": app.face_ip or "IP not configured"},
                     {"name": "Eye Board", "ok": app.devices["eye"]["online"], "detail": app.eye_ip or "IP not configured"},
                     {"name": "Language / reasoning model", "ok": bool(app.groq_key) and not app.offline,
                      "detail": "connected after a successful request" if app.groq_key and not app.offline else ("key configured; not yet verified" if app.groq_key else "No GROQ_API_KEY; local commands only")},
                     {"name": "Vision model", "ok": bool(app.groq_key), "detail": env("GROQ_VISION_MODEL", "qwen/qwen3.8-27b") if app.groq_key else "needs GROQ_API_KEY"},
                     {"name": "Telegram", "ok": tg, "detail": ("inbound polling " + ("live" if app.tg_connected else "connecting")) if tg else "credentials not configured"},
                     {"name": "Scheduler", "ok": True, "detail": f"{len([t for t in app.load_tasks() if not t['done']])} open tasks"},
                     {"name": "Long-term memory", "ok": True, "detail": "{messages} messages, {facts} facts".format(**app.memory_stats())}]
            return self.json(200, {"all_ok": all(x["ok"] for x in items), "items": items})
        if path == "/api/demo":
            def demo():
                for m in ["happy", "surprised", "sad", "angry", "neutral"]:
                    app.set_mood(m); time.sleep(1)
                app.chat("Tell me a joke", True); time.sleep(2); app.set_mood("sleep"); time.sleep(4); app.set_mood("neutral")
            threading.Thread(target=demo, daemon=True).start()
            return self.json(200, {"ok": True})
        return self.json(404, {"ok": False, "error": "unknown endpoint"})


def main():
    host = env("HOST", "0.0.0.0"); port = int(env("PORT", "8080"))
    srv = ThreadingHTTPServer((host, port), Handler)
    app.start_background()
    print(f"Neura Home {VERSION} running at http://127.0.0.1:{port}")
    print(f"Phone access: http://{local_ip()}:{port} (same Wi-Fi)")
    print("Press Ctrl+C to stop.")
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nStopping Neura Home.")
    finally: app.stop.set(); srv.server_close()


if __name__ == "__main__": main()
