import asyncio, datetime, json, queue, secrets, os, subprocess, threading, urllib.parse, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import psutil
import re
import time
import updater
import jarvis as j

TOKEN = secrets.token_urlsafe(24)
commands, answers = queue.Queue(), queue.Queue()
S = {"status": "idle", "log": [], "pending": None, "pid": 0}


def log(*parts, who="sys"):
    S["log"].append({"who": who, "text": " ".join(str(p) for p in parts).strip()})


_speak, _listen = j.speak, j.listen


def during(status, fn, *args):
    old, S["status"] = S["status"], status
    try:
        return fn(*args)
    finally:
        S["status"] = old


j.print = log
j.speak = lambda text: during("speaking", _speak, text)
j.listen = lambda: during("listening", _listen)


def confirm(text):
    while not answers.empty():
        answers.get()
    S["pid"] += 1
    S["pending"] = text
    j.speak(j.tr("تأیید می‌کنی؟", "Do you approve?"))
    try:
        while True:
            try:
                a = answers.get(timeout=600)
            except queue.Empty:
                raise ValueError("no answer from the user within 10 minutes; the action was not done") from None
            if a.get("id") != S["pid"]:
                continue
            answer = a.get("answer", "")
            if answer == "voice":
                try:
                    answer = j.listen()
                except Exception as ex:
                    log(j.tr("میکروفون در دسترس نیست: ", "Microphone is not available: ") + str(ex)[:100])
                    continue
                if not answer:
                    continue
                log(answer, who="me")
            break
    finally:
        S["pending"] = None
    if j.clean(answer) in j.YES:
        return True
    if answer == "cancel":
        raise ValueError("کاربر کار را لغو کرد. دوباره تلاش نکن.")
    change = a.get("change", "").strip()
    raise ValueError("کاربر تأیید نکرد. " + (f"خواسته‌ی او: {change}" if change else "یک پیشنهاد جایگزین بده")
                     + " سپس دوباره ابزار را صدا بزن.")


j.confirm = confirm


def worker():
    asyncio.set_event_loop(j.LOOP)
    history = []
    while True:
        try:
            text = commands.get(timeout=0.5)
        except queue.Empty:
            now = time.time()
            if j._whisper is not None and now - j.WHISPER_USED > 300:      # مدل گفتار بعد از ۵ دقیقه بیکاری از رم خارج می‌شود
                j._whisper = None
            limit = {"balanced": 180, "cool": 60}.get(j.CFG["perf"])
            if limit and j.LAST_LLM and now - j.LAST_LLM > limit:          # مدل زبانی هم بعد از چند دقیقه بیکاری
                j.LAST_LLM = 0.0
                threading.Thread(target=j.unload_ollama, daemon=True).start()
            for reminder in j.due_reminders():
                log("⏰ " + reminder, who="jarvis")
                j.speak(j.tr("یادآوری: ", "Reminder: ") + reminder)
            if not j.CFG["wake_word"]:
                continue
            text = ""
        start = len(history)
        try:
            if not text:
                text = j.listen()
                if j.CFG["wake_word"] and not re.search("جارویس|jarvis", text, re.I):
                    continue
            if not text:
                if j.CFG["conversation"]:
                    j.CFG["conversation"] = False
                    log(j.tr("گفتگوی زنده تمام شد.", "Live chat ended."))
                continue
            if j.CFG["conversation"] and re.search("خداحافظ|تمام شد|bye|stop", text, re.I):
                j.CFG["conversation"] = False
                log(j.tr("گفتگوی زنده تمام شد.", "Live chat ended."))
                continue
            log(text, who="me")
            S["status"] = "thinking"
            began = time.time()
            answer = j.ask(history, text)
            if j.CFG["active"] == "ollama" and time.time() - began > 90 and not TIP["shown"]:
                TIP["shown"] = True
                log(j.tr("این مدل روی این سیستم کند است و فن را بالا می‌برد. در «تنظیمات» حالت «خنک و آرام»، مدل کوچک‌تر (qwen3:1.7b) یا یک API آنلاین ارزان را امتحان کن.",
                         "This model is slow on this PC and makes the fan loud. In Settings try Cool mode, a smaller model (qwen3:1.7b) or a cheap online API."))
            log(answer, who="jarvis")
            j.speak(answer)
            if j.QUIT:
                quit_now()
            if j.CFG["conversation"]:
                commands.put("")
            users = [i for i, m in enumerate(history) if m["role"] == "user"]
            if len(users) > 6:
                del history[:users[-6]]
        except Exception as ex:
            del history[start:]
            j.log_error(ex)
            if j.CFG["active"] == "ollama" and re.search(r"model .*not found", str(ex), re.I):
                name = j.CFG["providers"]["ollama"]["model"]
                try:
                    if j.confirm(j.tr(f"مدل {name} روی این سیستم نیست. الان دانلود شود؟ (چند گیگابایت)", f"Model {name} is not on this PC. Download it now? (a few GB)")):
                        threading.Thread(target=pull_model, args=(name,), daemon=True).start()
                except ValueError:
                    log(j.tr("دانلود مدل لغو شد.", "Model download cancelled."))
                continue
            log(j.tr("خطا: ", "Error: ") + f"{ex}. " + j.tr("مدل، اینترنت و میکروفون را بررسی کن.", "Check model, internet and microphone."))
            if j.CFG["wake_word"]:
                j.CFG["wake_word"] = False
                log(j.tr("کلمه‌ی بیدارباش خاموش شد (از تنظیمات دوباره روشنش کن).", "Wake word turned off (switch it on again in Settings)."))
        finally:
            S["status"] = "idle"


ALLOWED = {
    "lang": {"fa", "en"}, "theme": {"saleh", "jarvis", "black", "light"}, "welcome_done": {True}, "sfx": {True, False},
    "perf": {"fast", "balanced", "cool"}, "gpu": {"auto", "cpu"}, "tts": {"offline", "online"}, "conversation": {True, False},
    "voice_fa": {"fa_IR-amir-medium", "fa_IR-gyro-medium", "fa_IR-ganji-medium", "fa_IR-ganji_adabi-medium", "fa_IR-reza_ibrahim-medium"},
}
UPD = {"checked": False, "available": False, "version": "", "notes": "", "busy": "", "error": "", "info": None}


def quit_now(relaunch=False):
    """مدل را از حافظه خارج می‌کند (کمتر داغ شدن) و برنامه را می‌بندد."""
    j.unload_ollama()
    if relaunch:
        updater.relaunch(j.BASE)
    os._exit(0)


def pull_model(model):
    """مدل Ollama را دانلود می‌کند (در صورت نیاز از ModelScope) و پیشرفتش را در گفتگو می‌نویسد."""
    ensure_ollama()
    names = [model]
    if model == "qwen3:4b":
        names += json.loads((j.BASE / "mirrors.json").read_text(encoding="utf-8")).get("model", [])
    for name in names:
        log(j.tr("در حال دانلود مدل: ", "Downloading model: ") + name)
        try:
            p = subprocess.Popen([j.ollama_exe(), "pull", name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace", creationflags=j.NOWIN)
        except OSError:
            log(j.tr("Ollama پیدا نشد؛ install.bat را اجرا کن.", "Ollama not found; run install.bat."))
            return False
        last, pct = 0.0, ""
        for line in p.stdout:
            m = re.search(r"(\d+)%", line)
            pct = m.group(1) + "%" if m else pct
            if pct and time.time() - last > 20:
                log(pct)
                last = time.time()
        if p.wait() == 0:
            if name != model:
                subprocess.run([j.ollama_exe(), "cp", name, model], capture_output=True, creationflags=j.NOWIN)
            log(j.tr("مدل آماده شد. دوباره دستورت را بگو.", "The model is ready. Ask again."), who="jarvis")
            return True
    log(j.tr("دانلود مدل نشد. اینترنت را بررسی کن یا در تنظیمات یک API آنلاین انتخاب کن.",
             "The model could not be downloaded. Check the internet or choose an online API in Settings."))
    return False


DIAG = {"busy": False, "lines": []}
TIP = {"shown": False}


def run_diag():
    if DIAG["busy"]:
        return
    DIAG.update(busy=True, lines=[])
    try:
        import diagnose
        DIAG["lines"] = diagnose.run(lambda s: DIAG["lines"].append(s)).splitlines()
    except Exception as ex:
        DIAG["lines"].append(f"diagnostics failed: {ex}")
    DIAG["busy"] = False


def list_models(name):
    prov = j.CFG["providers"].get(name)
    if not prov:
        return {"error": "unknown provider"}
    req = urllib.request.Request(prov["base_url"].rstrip("/") + "/models", headers={"Authorization": "Bearer " + prov["api_key"], "User-Agent": "Jarvis"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return sorted(m["id"] for m in json.load(r).get("data", []))[:600]
    except Exception as ex:
        return {"error": str(ex)[:200]}


def prepare_voice(name):
    try:
        j.voice_path(name)
        log(j.tr("صدا آماده شد: ", "Voice ready: ") + name.split("-")[1])
    except Exception as ex:
        log(j.tr("دانلود این صدا نشد (اینترنت یا میرور). صدای قبلی استفاده می‌شود: ", "This voice could not be downloaded; the previous voice stays: ") + str(ex)[:120])
        j.CFG["voice_fa"] = "fa_IR-amir-medium"


def do_check(silent=False):
    UPD.update(busy="check", error="")
    try:
        info = updater.check(j.CFG["update_api"], j.BASE)
        UPD.update(checked=True, available=info["available"], version=info["version"], notes=info["notes"], info=info,
                   error=info.get("error", ""))
    except Exception as ex:
        UPD["error"] = "" if silent else str(ex)[:200]
    UPD["busy"] = ""


def do_install():
    info = UPD["info"]
    if not info or not info["available"] or UPD["busy"]:
        return
    UPD.update(busy="0", error="")
    try:
        updater.install(info, j.CFG["update_api"], j.BASE, lambda p: UPD.update(busy=str(p)))
        UPD["busy"] = "restart"
        time.sleep(1.5)
        quit_now(relaunch=True)
    except Exception as ex:
        UPD.update(busy="", error=str(ex)[:200])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        # توکن مخفی: سایت‌های دیگر نمی‌توانند به جارویس دستور بدهند
        ok = self.headers.get("X-Token") == TOKEN
        if not ok:
            self.send_error(403)
        return ok

    def _safe(self, fn):
        try:
            fn()
        except Exception as ex:
            if not isinstance(ex, OSError):          # قطع شدن اتصال مرورگر خطا حساب نمی‌شود
                j.log_error(ex)
            try:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(ex)[:200]}).encode())
            except Exception:
                pass

    def do_GET(self):
        self._safe(self._get)

    def do_POST(self):
        self._safe(self._post)

    def _get(self):
        path, _, q = self.path.partition("?")
        if path == "/":
            return self.reply((j.BASE / "ui.html").read_bytes(), "text/html")
        if path == "/logo.png":
            return self.reply((j.BASE / "logo.png").read_bytes(), "image/png")
        if not self.allowed():
            return
        if path == "/diag":
            return self.reply({"text": "\n".join(DIAG["lines"])})
        if path == "/models":
            return self.reply(list_models(urllib.parse.parse_qs(q).get("p", [""])[0]))
        since = int(q or 0)
        today = datetime.date.today()
        notes = sorted((n for n in j.DATA["notes"] if n["date"] >= today.isoformat()), key=lambda n: n["date"])[:6] + j.DATA.get("timers", [])[:4]
        providers = {k: {"base_url": v["base_url"], "model": v["model"]} for k, v in j.CFG["providers"].items()}
        self.reply({"status": S["status"], "log": S["log"][since:], "pending": S["pending"], "pid": S["pid"],
                    "notes": notes, "cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent, "active": j.CFG["active"], "providers": providers,
                    "speak": j.CFG["speak"], "lang": j.CFG["lang"], "theme": j.CFG["theme"], "proxy": j.CFG["proxy"], "welcome_done": j.CFG["welcome_done"], "sfx": j.CFG["sfx"], "approve_all": j.CFG["approve_all"], "level": j.LEVEL, "wake_word": j.CFG["wake_word"],
                    "perf": j.CFG["perf"], "gpu": j.CFG["gpu"], "tts": j.CFG["tts"], "voice_fa": j.CFG["voice_fa"],
                    "conversation": j.CFG["conversation"], "version": j.VERSION,
                    "update": {k: UPD[k] for k in ("checked", "available", "version", "notes", "busy", "error")},
                    "keys": {k: v.get("api_key") not in (None, "", "YOUR_KEY", "ollama") for k, v in j.CFG["providers"].items()},
                    "tg_set": bool(j.CFG["telegram_api_id"] and j.CFG["telegram_api_hash"]),
                    "diag_n": len(DIAG["lines"]), "diag_busy": DIAG["busy"]})

    def _post(self):
        if not self.allowed():
            return
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        if self.path == "/send":
            commands.put(d.get("text", ""))
        elif self.path == "/confirm":
            answers.put(d)
        elif self.path == "/diagnose":
            threading.Thread(target=run_diag, daemon=True).start()
        elif self.path == "/quit":
            threading.Thread(target=quit_now, daemon=True).start()
        elif self.path == "/update/check":
            if not UPD["busy"]:
                threading.Thread(target=do_check, daemon=True).start()
        elif self.path == "/update/install":
            threading.Thread(target=do_install, daemon=True).start()
        elif self.path == "/stop":
            j.STOP.set()
        elif self.path == "/delete":
            for key in ("notes", "timers"):
                j.DATA[key] = [n for n in j.DATA.get(key, []) if n != d]
            j.write_json(j.DATA_FILE, j.DATA)
        elif self.path == "/prefs":
            before = dict(j.CFG)
            for k, v in d.items():
                if k in ALLOWED and isinstance(v, (str, bool)) and v in ALLOWED[k]:
                    j.CFG[k] = v
            if j.CFG["perf"] != before["perf"]:
                j._whisper = None
            if j.CFG["voice_fa"] != before["voice_fa"]:
                threading.Thread(target=prepare_voice, args=(j.CFG["voice_fa"],), daemon=True).start()
            j.write_json(j.BASE / "config.json", j.CFG)
        elif self.path == "/settings":
            if d.get("active") not in j.CFG["providers"]:
                raise ValueError("unknown provider")
            proxy_before = j.CFG["proxy"]
            j.CFG["proxy"] = str(d.get("proxy", "")).strip()
            p = j.CFG["providers"][d["active"]]
            for k in ("base_url", "model", "api_key"):
                if d.get(k):
                    p[k] = str(d[k]).strip()
            j.CFG.update(active=d["active"], speak=bool(d.get("speak", True)), approve_all=bool(d.get("approve_all", True)),
                         wake_word=bool(d.get("wake_word", False)))
            tg_before = (j.CFG["telegram_api_id"], j.CFG["telegram_api_hash"])
            if str(d.get("tg_id", "")).isdigit():
                j.CFG["telegram_api_id"] = int(d["tg_id"])
            if d.get("tg_hash"):
                j.CFG["telegram_api_hash"] = str(d["tg_hash"]).strip()
            j.apply_proxy()
            if (j.CFG["telegram_api_id"], j.CFG["telegram_api_hash"]) != tg_before or j.CFG["proxy"] != proxy_before:
                j.reset_telegram()
            j.write_json(j.BASE / "config.json", j.CFG)
        self.reply({})


def ensure_ollama(wait=15):
    """اگر Ollama روشن نیست روشنش می‌کند و تا آماده شدن صبر می‌کند."""
    if j.CFG["active"] != "ollama":
        return

    def up():
        try:
            urllib.request.urlopen("http://localhost:11434", timeout=2)
            return True
        except OSError:
            return False
    if up():
        return
    try:
        subprocess.Popen([j.ollama_exe(), "serve"], creationflags=j.NOWIN)
    except OSError:
        log(j.tr("Ollama پیدا نشد؛ install.bat را اجرا کن.", "Ollama not found; run install.bat."))
        return
    for _ in range(wait):
        time.sleep(1)
        if up():
            return


def open_window(url):
    """پنجره‌ی برنامه را با Edge (یا Chrome) باز می‌کند؛ اگر نبود مرورگر پیش‌فرض."""
    roots = [os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", "")]
    for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for root in roots:
            exe = os.path.join(root, rel)
            if root and os.path.exists(exe):
                subprocess.Popen([exe, f"--app={url}", "--start-maximized"])
                return True
    return webbrowser.open(url)


def main():
    j.CFG["conversation"] = False
    threading.Thread(target=ensure_ollama, daemon=True).start()
    today = datetime.date.today()
    soon = j.get_notes(today.isoformat(), (today + datetime.timedelta(1)).isoformat())
    if isinstance(soon, list):
        log(j.tr("یادآوری: ", "Reminder: ") + ", ".join(n["text"] for n in soon), who="jarvis")
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{server.server_port}/#{TOKEN}"
    threading.Thread(target=worker, daemon=True).start()
    if j.CFG["auto_update_check"]:
        threading.Thread(target=do_check, args=(True,), daemon=True).start()
    log(j.tr("سلام، آماده‌ام. بنویس یا روی هسته بزن و صحبت کن.", "Hello. Type, or click the core and speak."), who="jarvis")
    if not open_window(url):
        print("Open this address in your browser:\n" + url)
    print("Jarvis is running. Use the Quit button in the app, or close this window.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        quit_now()


if __name__ == "__main__":
    main()
