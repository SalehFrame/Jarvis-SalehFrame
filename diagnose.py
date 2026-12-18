"""Jarvis diagnostics. Run diagnose.bat (or Settings > Diagnostics). Writes diagnostics.txt.
The report never contains API keys, hashes or your user name."""
import importlib.metadata as md, json, os, platform, re, shutil, subprocess, sys, time
import urllib.error, urllib.request
from pathlib import Path

BASE = Path(__file__).parent
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # local Ollama: never through a proxy
WEB = urllib.request.build_opener()


def scrub(t):
    t = str(t)
    user = Path.home().name
    if user:
        t = t.replace(user, "<user>")
    return re.sub(r"[A-Za-z0-9_\-]{36,}", "<redacted>", t)


def sh(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NOWIN, encoding="utf-8", errors="replace")
        return (r.stdout + r.stderr).strip() or "(no output)"
    except Exception as ex:
        return f"(failed: {type(ex).__name__}: {ex})"


def call(url, payload=None, headers=None, timeout=30, opener=LOCAL):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data, {"Content-Type": "application/json", "User-Agent": "Jarvis-Diagnostics", **(headers or {})})
    t = time.time()
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:500], time.time() - t
    except Exception as ex:
        return None, f"{type(ex).__name__}: {ex}", time.time() - t


def tail(path, n):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
    except OSError:
        return ["(not found)"]


TOOL = [{"type": "function", "function": {"name": "weather", "description": "Get the weather of a city", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]


def run(emit=print):
    lines, found = [], []
    def out(s=""):
        s = scrub(s)
        lines.append(s)
        emit(s)
    def sec(t):
        out()
        out(f"== {t} ==")
    def finding(en, fa):
        found.append(f"- {en}\n  {fa}")

    try:
        cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
    except Exception as ex:
        cfg = {}
        finding(f"config.json cannot be read ({ex}).", "فایل config.json خراب است یا وجود ندارد؛ آن را پاک کن و install.bat را بزن.")
    ver = (BASE / "VERSION").read_text().strip() if (BASE / "VERSION").exists() else "?"

    sec("System")
    out(f"Jarvis {ver} | Python {sys.version.split()[0]} | {platform.platform()}")
    try:
        import psutil
        vm = psutil.virtual_memory()
        out(f"RAM {vm.total / 2**30:.1f} GB total, {vm.available / 2**30:.1f} GB free | CPU {psutil.cpu_count(False)} cores / {psutil.cpu_count()} threads")
        out(f"Disk free where Jarvis lives: {shutil.disk_usage(BASE).free / 2**30:.1f} GB")
        if vm.available < 2.5 * 2**30:
            finding("Less than 2.5 GB RAM is free.", "رم آزاد کم است؛ برنامه‌های دیگر را ببند یا مدل کوچک‌تر (qwen3:1.7b) بگذار.")
    except Exception as ex:
        out(f"(psutil: {ex})")
    if os.name == "nt":
        out("GPU: " + sh(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + ' | driver ' + $_.DriverVersion }"]))
    if shutil.which("nvidia-smi"):
        out("nvidia-smi: " + sh(["nvidia-smi", "--query-gpu=name,driver_version,memory.total,compute_cap", "--format=csv,noheader"]))

    sec("Settings (secrets hidden)")
    prov = cfg.get("providers", {})
    out(f"active={cfg.get('active')} perf={cfg.get('perf')} gpu={cfg.get('gpu')} lang={cfg.get('lang')} tts={cfg.get('tts')} whisper={cfg.get('whisper_model')} proxy={'set' if cfg.get('proxy') else 'no'}")
    for k, v in prov.items():
        out(f"provider {k}: {v.get('base_url')} model={v.get('model')} key={'set' if v.get('api_key') not in (None, '', 'YOUR_KEY', 'ollama') else 'not set'}")

    sec("Ollama")
    exe = shutil.which("ollama") or os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
    exists = Path(exe).exists()
    out(f"program: {exe} (exists: {exists})")
    base_url = prov.get("ollama", {}).get("base_url", "http://localhost:11434/v1")
    root = base_url.rstrip("/").removesuffix("/v1")
    base_model = prov.get("ollama", {}).get("model", "qwen3:4b")
    if exists:
        out("version: " + sh([exe, "--version"], 15))
    status, body, dt = call(root + "/api/version", timeout=5)
    up = status == 200
    if not exists and not up and cfg.get("active") == "ollama":
        finding("Ollama is not installed.", "Ollama نصب نیست؛ از ollama.com/download نصبش کن و install.bat را بزن.")
    out(f"server {root}: " + (f"running, version {body.get('version')}" if up else f"NOT reachable ({body})"))
    tags = []
    if up:
        s2, b2, _ = call(root + "/api/tags", timeout=10)
        tags = [m.get("name", "") for m in (b2.get("models", []) if isinstance(b2, dict) else [])]
        out("installed models: " + (", ".join(tags) or "none"))
        out("loaded now (ollama ps): " + sh([exe, "ps"], 15))
    elif exists:
        finding("The Ollama server is not running.", "سرور Ollama روشن نیست؛ برنامه‌ی Ollama را از منوی Start باز کن.")
    out("env: " + (", ".join(f"{k}={v}" for k, v in os.environ.items() if k.startswith("OLLAMA_") or k == "CUDA_VISIBLE_DEVICES") or "no OLLAMA_* variables"))
    logdir = os.path.expandvars(r"%LOCALAPPDATA%\Ollama")
    out("-- server.log (last 40 lines) --")
    for line in tail(Path(logdir) / "server.log", 40):
        out(line[:300])

    def has(name):
        return any(t == name or t == name + ":latest" for t in tags)

    if up:
        sec("Model tests (the same calls Jarvis makes)")
        if not has(base_model):
            finding(f"Model {base_model} is not downloaded.", f"مدل {base_model} دانلود نشده؛ در CMD بزن: ollama pull {base_model}")
            out(f"model {base_model} missing, skipped")
        else:
            body_a = {"model": base_model, "messages": [{"role": "user", "content": "Say hi in one word. /no_think"}], "stream": False,
                      "options": {"num_predict": 24}, "keep_alive": "2m"}
            out(f"A) plain chat with {base_model} (first load can take a minute)...")
            s, b, dt = call(root + "/api/chat", body_a, timeout=240)
            ok_a = s == 200
            out(f"   -> {'OK' if ok_a else 'FAILED'} in {dt:.1f}s: " + (str(b.get('message', {}).get('content', ''))[:80] if ok_a else f"{s} {b}"))
            if not ok_a:
                if re.search(r"CUDA|terminated|runner|0xc0000409", str(b), re.I):
                    finding("The GPU runtime of Ollama crashes on this PC.", "ران‌تایم کارت گرافیک Ollama کرش می‌کند؛ در تنظیمات «فقط CPU» را بزن و درایور NVIDIA را به‌روز کن.")
                    body_a["options"] = {"num_predict": 24, "num_gpu": 0}
                    out("A2) same test forced to CPU...")
                    s, b, dt = call(root + "/api/chat", body_a, timeout=240)
                    ok_a = s == 200
                    out(f"   -> {'OK' if ok_a else 'FAILED'} in {dt:.1f}s: " + (str(b.get('message', {}).get('content', ''))[:80] if ok_a else f"{s} {b}"))
                    if ok_a:
                        finding("CPU mode works.", "حالت CPU کار می‌کند؛ مشکل فقط از کارت گرافیک است.")
                elif s is None and "timed out" in str(b):
                    finding("The model did not answer within 4 minutes.", "مدل در ۴ دقیقه جواب نداد؛ سیستم برای این مدل کند است. qwen3:1.7b یا API آنلاین را امتحان کن.")
                else:
                    finding(f"The model call failed: {str(b)[:120]}", "فراخوانی مدل خطا داد؛ متن بالا را برای پشتیبانی بفرست.")
            if ok_a:
                if dt > 60:
                    finding(f"First answer took {dt:.0f}s.", "پاسخ اول خیلی کند بود؛ مدل سبک‌تر یا حالت «سریع» را امتحان کن.")
                m = f"{base_model.replace(':', '-')}-jarvis-{cfg.get('perf', 'balanced')}-{cfg.get('gpu', 'auto')}"
                use = m if has(m) else base_model
                out(f"B) tool-calling test with {use} (exactly how Jarvis talks to it)...")
                s, b, dt = call(root + "/v1/chat/completions", {"model": use, "tools": TOOL, "max_tokens": 200, "messages": [
                    {"role": "system", "content": "You are Jarvis. /no_think"}, {"role": "user", "content": "What is the weather in Tehran?"}]}, timeout=240)
                calls = b["choices"][0]["message"].get("tool_calls") if s == 200 and isinstance(b, dict) else None
                out(f"   -> {'OK, tool was called' if calls else 'NO TOOL CALL'} in {dt:.1f}s: " + (json.dumps(calls)[:150] if calls else str(b)[:300]))
                if s != 200:
                    finding(f"Jarvis-style call failed: {str(b)[:120]}", "فراخوانی به سبک جارویس خطا داد؛ متن بالا را بفرست.")
                elif not calls:
                    finding("The model did not call the tool.", "مدل ابزار را صدا نزد؛ مدل کوچک برای کار با ابزار ضعیف است. qwen3:8b یا API آنلاین بهتر است.")
                if dt > 90:
                    finding(f"Tool call took {dt:.0f}s.", "هر جواب بیش از ۹۰ ثانیه طول می‌کشد؛ برای استفاده‌ی روزمره بیش از حد کند است.")

    active = cfg.get("active")
    p = prov.get(active, {})
    if active and active != "ollama" and p:
        sec(f"Online provider: {active}")
        key = p.get("api_key", "")
        if key in ("", "YOUR_KEY"):
            finding(f"No API key for {active}.", f"برای {active} کلید API وارد نشده است.")
            out("no key")
        else:
            s, b, dt = call(p["base_url"].rstrip("/") + "/chat/completions", {"model": p.get("model"), "max_tokens": 16, "messages": [
                {"role": "user", "content": "Say hi in one word."}]}, {"Authorization": "Bearer " + key}, 60, WEB)
            out(f"chat call with model {p.get('model')}: {s} in {dt:.1f}s " + ("OK" if s == 200 else str(b)[:300]))
            if s in (401, 403):
                finding("The API key was rejected.", "کلید API رد شد؛ کلید را دوباره بسازید و در تنظیمات وارد کنید.")
            elif s == 404 or (s == 400 and "model" in str(b).lower()):
                finding(f"Model name {p.get('model')} is not valid for this provider.", "نام مدل برای این سرویس معتبر نیست؛ در تنظیمات «دریافت فهرست مدل‌ها» را بزن.")
            elif s is None:
                finding("Cannot reach the provider.", "به سرویس دسترسی نیست؛ اینترنت یا پراکسی را بررسی کن.")
            elif s != 200:
                finding(f"Provider answered {s}.", "سرویس خطا داد؛ متن بالا را بفرست.")

    sec("Internet")
    for name, url in [("ollama.com", "https://ollama.com"), ("registry.ollama.ai", "https://registry.ollama.ai/v2/"), ("github.com", "https://github.com"),
                      ("huggingface.co", "https://huggingface.co"), ("hf-mirror.com", "https://hf-mirror.com"), ("pypi.org", "https://pypi.org/simple/"),
                      ("api.avalai.ir", "https://api.avalai.ir/v1/models"), ("telegram", "https://api.telegram.org")]:
        s, b, dt = call(url, timeout=8, opener=WEB)
        out(f"{name:20} " + (f"reachable ({s}) {dt:.1f}s" if s else f"UNREACHABLE: {b}"))

    sec("Libraries and files")
    for pkg in ("openai", "faster-whisper", "piper-tts", "sounddevice", "edge-tts", "telethon", "pygame-ce", "ddgs", "psutil", "pillow", "huggingface-hub"):
        try:
            out(f"{pkg} {md.version(pkg)}")
        except md.PackageNotFoundError:
            out(f"{pkg} MISSING")
            finding(f"Python package {pkg} is missing.", f"کتابخانه‌ی {pkg} نصب نیست؛ install.bat را اجرا کن.")
    for what in ("voices", "speech"):
        r = sh([sys.executable, str(BASE / "fetch_models.py"), what, "check"], 60)
        out(f"{what} files: " + ("present" if r == "(no output)" else "MISSING " + r[:100]))
    try:
        import sounddevice as sd
        out("microphone: " + str(sd.query_devices(kind="input")["name"]))
    except Exception as ex:
        out(f"microphone: not available ({str(ex)[:100]})")
    out("-- jarvis-errors.log (last 25 lines) --")
    for line in tail(BASE / "jarvis-errors.log", 25):
        out(line[:300])

    head = ["JARVIS DIAGNOSTICS " + time.strftime("%Y-%m-%d %H:%M"), "", "FINDINGS (automatic guess)"] + (found or ["- nothing obviously wrong found; send this whole report"])
    text = "\n".join(head + lines)
    (BASE / "diagnostics.txt").write_text(text, encoding="utf-8-sig")
    return text


if __name__ == "__main__":
    run()
    print("\nSaved to diagnostics.txt. Send that file (or its text) to get help.")
