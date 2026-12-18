"""به‌روزرسانی از GitHub Releases با بررسی SHA-256 (فقط فایل‌های برنامه را عوض می‌کند)."""
import hashlib, json, os, re, shutil, subprocess, tempfile, urllib.parse, urllib.request, zipfile
from pathlib import Path

BASE = Path(__file__).parent
ASSET = "jarvis-windows.zip"
KEEP_NAMES = {"config.json", "data.json", "Jarvis.exe"}      # فایل‌های کاربر هرگز عوض نمی‌شوند
KEEP_DIRS = {".venv", "voices", "update-backup", "screenshots", "__pycache__"}
TRUSTED = ("github.com", "githubusercontent.com")
MAX_UNPACKED = 200 * 1024 * 1024


def version(base=BASE):
    try:
        return (Path(base) / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0"


def parse(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4]) or (0,)


def _open(url, api, timeout=30):
    host = urllib.parse.urlparse(url).hostname or ""
    same_api = urllib.parse.urlparse(url).netloc == urllib.parse.urlparse(api).netloc
    if not (url.startswith("https://") and host.endswith(TRUSTED)) and not same_api:
        raise ValueError("untrusted download address")
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Jarvis-Updater"}), timeout=timeout)


def check(api, base=BASE):
    with _open(api, api) as r:
        rel = json.load(r)
    tag = rel.get("tag_name", "")
    info = {"version": tag.lstrip("vV"), "notes": (rel.get("body") or "")[:1500], "url": "", "sha256": "",
            "available": parse(tag) > parse(version(base))}
    sha_url = ""
    for a in rel.get("assets", []):
        if a.get("name") == ASSET:
            info["url"] = a["browser_download_url"]
            if str(a.get("digest", "")).startswith("sha256:"):
                info["sha256"] = a["digest"][7:]
        elif a.get("name") == ASSET + ".sha256":
            sha_url = a["browser_download_url"]
    if info["url"] and not info["sha256"] and sha_url:
        with _open(sha_url, api) as r:
            info["sha256"] = r.read().decode("utf-8", "ignore").split()[0]
    if info["available"] and not (info["url"] and info["sha256"]):
        info.update(available=False, error="release has no zip or checksum")
    return info


def extract(zpath, out):
    out.mkdir(parents=True)
    root = out.resolve()
    with zipfile.ZipFile(zpath) as z:
        if sum(m.file_size for m in z.infolist()) > MAX_UNPACKED:
            raise ValueError("update is too large")
        for m in z.infolist():
            if not (out / m.filename).resolve().is_relative_to(root) or (m.external_attr >> 28) == 0xA:
                raise ValueError("unsafe file in update")
        z.extractall(out)


def install(info, api, base=BASE, progress=lambda p: None):
    base = Path(base)
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-update-"))
    try:
        zpath, digest = tmp / ASSET, hashlib.sha256()
        with _open(info["url"], api, 60) as r, open(zpath, "wb") as f:
            total, got = int(r.headers.get("Content-Length") or 0), 0
            while chunk := r.read(1 << 16):
                f.write(chunk)
                digest.update(chunk)
                got += len(chunk)
                if total:
                    progress(min(99, got * 100 // total))
        if digest.hexdigest().lower() != info["sha256"].lower():
            raise ValueError("checksum mismatch - update cancelled")
        out = tmp / "x"
        extract(zpath, out)
        root = out
        top = list(out.iterdir())
        if len(top) == 1 and top[0].is_dir():
            root = top[0]
        backup = base / "update-backup"
        shutil.rmtree(backup, ignore_errors=True)
        backup.mkdir()
        applied = []
        try:
            for p in (x for x in root.rglob("*") if x.is_file()):
                rel = p.relative_to(root)
                if rel.parts[0] in KEEP_DIRS or rel.name in KEEP_NAMES or ".session" in rel.name:
                    continue
                dest = base / rel
                had = dest.exists()
                if had:
                    (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dest, backup / rel)
                dest.parent.mkdir(parents=True, exist_ok=True)
                part = dest.with_name(dest.name + ".new")
                shutil.copy2(p, part)
                os.replace(part, dest)
                applied.append((rel, dest, had))
        except Exception:
            for rel, dest, had in applied:        # برگرداندن نسخه‌ی قبلی اگر وسط کار خطا شد
                if had:
                    shutil.copy2(backup / rel, dest)
                else:
                    dest.unlink(missing_ok=True)
            raise
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def relaunch(base=BASE):
    """بعد از بسته شدن برنامه، install.bat (که فقط موارد لازم را کامل می‌کند) و بعد جارویس را باز می‌کند."""
    script = Path(tempfile.gettempdir()) / "jarvis-update.cmd"
    script.write_text(f'@echo off\r\nchcp 65001 >nul\r\ntimeout /t 3 /nobreak >nul\r\ncd /d "{base}"\r\ncall install.bat\r\n', encoding="utf-8")
    subprocess.Popen(["cmd", "/c", "start", "Jarvis update", str(script)])
