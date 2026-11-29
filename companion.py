r"""
companion.py - lets the ReelLab Android app (or any phone browser) use this computer as its editor.

  python companion.py            # START_PHONE.bat / START_PHONE.command do this
  python companion.py --new-pin  # new PIN, every paired phone has to pair again

The phone sends: a reference reel link (or the reference video itself), your clips and a song.
This computer downloads the reference, copies its style, cuts the reel, then the phone edits the
timeline and saves the final video. Nothing leaves your home network.

Security: listens on your Wi-Fi (port 8770). Every request needs the pairing cookie the phone gets
by entering the 6-digit PIN printed below; wrong PINs are rate-limited. Stop it with Ctrl+C.
Files land in raw\<reel>\, music\<reel>\, reference\<reel>\ and output\<reel>\ as usual.
"""
import argparse, json, re, secrets, socket, subprocess, sys, threading, time, traceback
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import editor
from reellab_paths import ROOT, DATA, INSTALL_HINT

VERSION = "1.2.0"
PORT, DISCOVERY_PORT = 8770, 8771
MOBILE_UI = ROOT / "editor" / "mobile.html"
CONF = DATA / "tools" / "companion.json"   # PIN + paired phones (per data folder, so tests never touch yours)
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".3gp", ".webm"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
JOB_LOCK = threading.Lock()                     # one reel is made at a time (CPU bound)
FAILS = []                                      # times of wrong PINs, for rate limiting


# ---------- pairing ----------
def load_conf(new_pin=False):
    c = json.loads(CONF.read_text()) if CONF.exists() else {}
    if new_pin or "pin" not in c:
        c = dict(pin=f"{secrets.randbelow(10**6):06d}", tokens=[])
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(json.dumps(c))
    return c


def check_pin(pin):
    now = time.time()
    FAILS[:] = [t for t in FAILS if now - t < 60]
    if len(FAILS) >= 5:
        raise PermissionError("too many wrong PINs - wait a minute")
    c = load_conf()
    if not secrets.compare_digest(str(pin).strip(), c["pin"]):
        FAILS.append(now)
        raise PermissionError("wrong PIN")
    tok = secrets.token_urlsafe(24)
    c["tokens"] = (c["tokens"] + [tok])[-20:]
    CONF.write_text(json.dumps(c))
    return tok


def authorised(handler):
    m = re.search(r"(?:^|;\s*)rl=([A-Za-z0-9_\-]+)", handler.headers.get("Cookie", ""))
    tok = m and m.group(1)
    return bool(tok) and any(secrets.compare_digest(tok, t) for t in load_conf()["tokens"])


# ---------- reels ("trips") ----------
def slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")[:40]
    if not s:
        raise ValueError("give the reel a name")
    return s


def safe_name(name):
    p = Path(str(name).replace("\\", "/")).name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(p).stem)[:80] or "file"
    return stem + Path(p).suffix.lower()


def job_file(trip):
    return DATA / "output" / trip / "job.json"


def read_job(trip):
    f = job_file(trip)
    return json.loads(f.read_text()) if f.exists() else None


def write_job(trip, **kw):
    f = job_file(trip)
    f.parent.mkdir(parents=True, exist_ok=True)
    j = read_job(trip) or {}
    j.update(kw, updated=time.time())
    f.write_text(json.dumps(j))
    return j


def reels():
    out = []
    names = {p.name for p in (DATA / "raw").iterdir() if p.is_dir()} if (DATA / "raw").exists() else set()
    names |= {p.parent.name for p in (DATA / "output").glob("*/timeline.json")}
    names |= {p.parent.name for p in (DATA / "output").glob("*/job.json")}
    for t in names:
        d = DATA / "output" / t
        j = read_job(t) or {}
        clips = [p for p in (DATA / "raw" / t).rglob("*") if p.suffix.lower() in VIDEO_EXT] if (DATA / "raw" / t).exists() else []
        out.append(dict(trip=t, title=j.get("title", t), state=j.get("state", "ready" if (d / "timeline.json").exists() else "new"),
                        msg=j.get("msg", ""), clips=len(clips), has_timeline=(d / "timeline.json").exists(),
                        has_video=(d / "reel_preview.mp4").exists(),
                        updated=max([p.stat().st_mtime for p in [d / "timeline.json", d / "job.json"] if p.exists()] or [0])))
    return sorted(out, key=lambda r: -r["updated"])


def default_song():
    m = DATA / "music"
    return next((p.name for p in sorted(m.iterdir()) if p.is_file() and p.suffix.lower() in AUDIO_EXT), None) if m.exists() else None


# ---------- the job: reference -> style -> cut -> render ----------
def run(cmd, trip, step, parse=None):
    """Run a ReelLab script, streaming its lines into job.json. Returns the whole output."""
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", env={**__import__("os").environ, "REELLAB_HOME": str(DATA)})
    lines = []
    buf = ""
    while True:
        ch = p.stdout.read(1)
        if not ch:
            break
        if ch in "\r\n":
            if buf.strip():
                lines.append(buf.strip())
                msg = parse(buf.strip()) if parse else None
                if msg:
                    write_job(trip, step=step, msg=msg)
            buf = ""
        else:
            buf += ch
    p.wait()
    if p.returncode:
        tail = "\n".join(l for l in lines[-6:] if "Warning" not in l)
        raise RuntimeError(tail or f"{Path(cmd[1]).name} failed")
    return "\n".join(lines)


def update_ytdlp(max_age_days=3):
    """Instagram changes often and an old yt-dlp then fails: keep it fresh (quietly, at most every few days)."""
    stamp = ROOT / "tools" / "yt_dlp_updated"
    if stamp.exists() and time.time() - stamp.stat().st_mtime < max_age_days * 86400:
        return
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "yt-dlp"], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode == 0:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()


def make_reel(trip, link, length, ref_music=False):
    py = sys.executable
    ref = DATA / "reference" / trip
    try:
        with JOB_LOCK:
            write_job(trip, state="running", step="reference", msg="Getting the reference reel...", error=None)
            has_ref_video = ref.exists() and any(p.suffix.lower() in VIDEO_EXT for p in ref.iterdir())
            if link and not has_ref_video:
                ref.mkdir(parents=True, exist_ok=True)
                (ref / "links.txt").write_text(link.strip() + "\n", encoding="utf-8")
                update_ytdlp()
                first_err = None
                # Instagram often refuses anonymous downloads: then retry with the login of a browser on this PC
                for extra in ([], ["--cookies-from-browser", "firefox"], ["--cookies-from-browser", "edge"],
                              ["--cookies-from-browser", "chrome"]):
                    try:
                        if extra:
                            write_job(trip, step="reference", msg=f"Trying with your {extra[1].title()} login...")
                        run([py, "-m", "yt_dlp", "--no-playlist", "-P", str(ref), "-o", "ref_%(id)s.%(ext)s",
                             "-f", "bv*[height<=1920]+ba/b", "--merge-output-format", "mp4", "--no-progress",
                             *extra, link.strip()],
                            trip, "reference", lambda l: "Downloading the reference reel..." if "Destination" in l else None)
                        break
                    except RuntimeError as e:
                        first_err = first_err or str(e)
                        if "instagram.com" not in link:
                            break
                if not any(p.suffix.lower() in VIDEO_EXT for p in ref.iterdir()):
                    why = next((l for l in (first_err or "").splitlines() if "ERROR" in l), "")
                    why = re.sub(r"^ERROR:\s*(\[\w+\]\s*)?(\S+:\s*)?", "", why).split(". ")[0][:160]
                    raise RuntimeError("Couldn't download that link. Instagram often blocks downloads unless you're "
                                       "logged in to it in Firefox, Edge or Chrome on this computer. Or save the reel "
                                       "on your phone and add it with 'Upload the reference video'."
                                       + (f"\n\n({why})" if why else ""))
                has_ref_video = True
            style = []
            if has_ref_video:
                write_job(trip, step="style", msg="Learning the reference's pacing, beat and colour...")
                run([py, "analyze_style.py", "--trip", trip, "--no-whisper"], trip, "style",
                    lambda l: "Measuring cuts and colour..." if l.startswith("==") else None)
                style = ["--style"]
            write_job(trip, step="shots", msg="Looking through your clips...")
            total = len([p for p in (DATA / "raw" / trip).rglob("*") if p.suffix.lower() in VIDEO_EXT])

            def progress(l):
                if l.startswith("scanning"):
                    progress.n += 1
                    return f"Looking through your clips... {progress.n}/{total}"
                if l.startswith("2/4"):
                    write_job(trip, step="beat")
                    return "Cutting to the beat..."
                if l.startswith("4/4"):
                    write_job(trip, step="render")
                    return "Rendering your reel..."
                m = re.findall(r"rendered (\d+)/(\d+)", l)
                if m:
                    return f"Rendering your reel... {m[-1][0]}/{m[-1][1]}"
                return None
            progress.n = 0
            cmd = [py, "autocut.py", "--trip", trip] + style
            song = reference_music(trip) if ref_music else None
            if ref_music and not song:
                if not default_song() and not any(p.suffix.lower() in AUDIO_EXT for p in (DATA / "music" / trip).glob("*")):
                    raise RuntimeError("The reference has no music to use - add a song instead.")
            if song:
                cmd += ["--music", str(song)]
            if length:
                cmd += ["--length", str(float(length))]
            run(cmd, trip, "shots", progress)
            tlf = DATA / "output" / trip / "timeline.json"
            if tlf.exists():                      # remember where the music came from (the app shows a warning)
                tl = json.loads(tlf.read_text(encoding="utf-8"))
                tl["music_source"] = "reference" if song else "own"
                tlf.write_text(json.dumps(tl, indent=1), encoding="utf-8")
            write_job(trip, state="done", step="done", msg="Your reel is ready")
    except Exception as e:
        traceback.print_exc()
        write_job(trip, state="error", msg=str(e).strip()[-900:], error=True)


def reference_music(trip):
    """The reference reel's soundtrack as a wav, so the edit is cut on its real beats. None if it has no audio."""
    ref = DATA / "reference" / trip
    vids = sorted(p for p in ref.glob("*") if p.suffix.lower() in VIDEO_EXT) if ref.exists() else []
    if not vids:
        return None
    out = DATA / "output" / trip / "reference_music.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vids[0]), "-vn", "-ac", "2", "-ar", "44100",
                        str(out)], capture_output=True)
    return out if r.returncode == 0 and out.exists() and out.stat().st_size > 44100 else None


def silent_copy(d):
    """The reel without sound, for posting with Instagram's 'Use audio'."""
    src, out = d / "reel_preview.mp4", d / "reel_silent.mp4"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-an", "-c", "copy",
                        "-movflags", "+faststart", str(out)], check=True)
    return out


# ---------- HTTP ----------
class H(editor.H):
    def end_headers(self):
        self.send_header("X-ReelLab", VERSION)
        super().end_headers()

    def do_HEAD(self):
        self.send_response(200 if urlparse(self.path).path in ("/", "/m") else 404)
        self.end_headers()

    def _q(self):
        u = urlparse(self.path)
        return u, {k: v[0] for k, v in parse_qs(u.query).items()}

    def do_GET(self):
        u, q = self._q()
        try:
            if u.path in ("/", "/m", "/index.html"):
                return self.send_file(MOBILE_UI, "text/html; charset=utf-8", cache=False)
            # "Add to Home Screen" on iPhone / "Install app" in Chrome: name, icon, full-screen
            if u.path == "/manifest.webmanifest":
                return self.send_json(dict(name="ReelLab", short_name="ReelLab", start_url="/", scope="/",
                                           display="standalone", background_color="#0b0b0d", theme_color="#0b0b0d",
                                           icons=[dict(src=f"/icons/icon-{s}.png", sizes=f"{s}x{s}", type="image/png")
                                                  for s in (192, 512)]))
            if u.path.startswith("/icons/") and re.fullmatch(r"/icons/icon-\d+\.png", u.path):
                f = ROOT / "editor" / u.path.lstrip("/")
                if f.exists():
                    return self.send_file(f, "image/png")
            if u.path == "/apple-touch-icon.png":
                return self.send_file(ROOT / "editor" / "icons" / "icon-180.png", "image/png")
            if u.path == "/api/hello":
                return self.send_json(dict(app="ReelLab", version=VERSION, name=socket.gethostname(),
                                           paired=authorised(self)))
            if not authorised(self):
                return self.send_json(dict(error="not paired", pair=True), 401)
            if u.path == "/api/reels":
                return self.send_json(dict(reels=reels(), default_song=default_song(), busy=JOB_LOCK.locked()))
            if u.path == "/api/has":      # the app asks before sending a big file it may have sent already
                kind = q.get("kind", "clip")
                base = {"clip": "raw", "song": "music", "reference": "reference"}.get(kind)
                if not base:
                    raise ValueError(f"unknown upload kind {kind!r}")
                f = DATA / base / slug(q.get("trip", "")) / safe_name(q.get("name", ""))
                return self.send_json(dict(exists=f.exists() and f.stat().st_size == int(q.get("size", -1))))
            if u.path == "/api/job":
                return self.send_json(read_job(slug(q.get("trip", ""))) or dict(state="new"))
            if u.path == "/download":
                d = editor.trip_dir(slug(q.get("trip", "")))
                f = d / "reel_preview.mp4"
                if not f.exists():
                    raise FileNotFoundError("no video yet")
                silent = q.get("silent") == "1"
                if silent:
                    f = silent_copy(d)
                name = f'ReelLab_{slug(q.get("trip", ""))}{"_no_sound" if silent else ""}.mp4'
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.end_headers()
                with open(f, "rb") as fh:
                    while chunk := fh.read(1 << 20):
                        self.wfile.write(chunk)
                return
            return super().do_GET()
        except (ValueError, KeyError, FileNotFoundError) as e:
            self.send_json(dict(error=str(e)), 400)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass

    def do_POST(self):
        u, q = self._q()
        try:
            if u.path == "/api/pair":
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
                tok = check_pin(body.get("pin", ""))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Set-Cookie", f"rl={tok}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Lax")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
                return
            if not authorised(self):
                return self.send_json(dict(error="not paired", pair=True), 401)
            if u.path == "/api/upload":
                self._left = None
                try:
                    return self.upload(q)
                finally:
                    self.drain()       # answering before the body is read makes the phone see a dropped connection
            if u.path == "/api/make":
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
                trip = slug(q.get("trip", ""))
                if JOB_LOCK.locked():
                    raise ValueError("another reel is being made - wait for it to finish")
                if not any(p.suffix.lower() in VIDEO_EXT for p in (DATA / "raw" / trip).rglob("*")):
                    raise ValueError("add some clips first")
                mt, m = DATA / "music" / trip, DATA / "music"
                link = str(body.get("link") or "").strip()
                ref_music = bool(body.get("ref_music"))
                rd = DATA / "reference" / trip
                has_ref = bool(link) or (rd.exists() and any(p.suffix.lower() in VIDEO_EXT for p in rd.iterdir()))
                own_song = mt.exists() and any(p.suffix.lower() in AUDIO_EXT for p in mt.iterdir())
                if not (ref_music and has_ref) and not own_song and not default_song():
                    raise ValueError("add a song first")
                if link and not re.match(r"^https?://\S+$", link):
                    raise ValueError("that doesn't look like a link")
                write_job(trip, state="queued", step="reference", msg="Starting...", title=body.get("title") or trip, error=None)
                threading.Thread(target=make_reel, args=(trip, link, body.get("length"), ref_music), daemon=True).start()
                return self.send_json(dict(ok=True, trip=trip))
            if u.path == "/api/delete":
                trip = slug(q.get("trip", ""))
                # only what ReelLab generated is removed; your clips in raw\ are left alone
                d = DATA / "output" / trip
                if (d / "job.json").exists():
                    (d / "job.json").unlink()
                return self.send_json(dict(ok=True))
            return super().do_POST()
        except PermissionError as e:
            self.send_json(dict(error=str(e)), 403)
        except (ValueError, KeyError) as e:
            self.send_json(dict(error=str(e)), 400)
        except Exception as e:
            traceback.print_exc()
            self.send_json(dict(error=str(e)), 500)

    def drain(self):
        """Reads whatever is left of the request body, so an early answer still reaches the phone."""
        left = getattr(self, "_left", None)
        if left is None:
            left = int(self.headers.get("Content-Length", 0) or 0)
        while left > 0:
            chunk = self.rfile.read(min(1 << 20, left))
            if not chunk:
                break
            left -= len(chunk)
        self._left = 0

    def upload(self, q):
        """Streams a file straight to disk (phone videos are often several GB)."""
        trip, kind = slug(q.get("trip", "")), q.get("kind", "clip")
        name = safe_name(q["name"])
        ext = Path(name).suffix.lower()
        folder = {"clip": DATA / "raw" / trip, "song": DATA / "music" / trip, "reference": DATA / "reference" / trip}.get(kind)
        if folder is None:
            raise ValueError(f"unknown upload kind {kind!r}")
        if kind in ("clip", "reference") and ext not in VIDEO_EXT:
            raise ValueError(f"{name}: not a video")
        if kind == "song" and ext not in AUDIO_EXT:
            raise ValueError(f"{name}: not an audio file")
        size = int(self.headers.get("Content-Length", 0))
        self._left = size
        if size <= 0:
            raise ValueError("empty upload")
        folder.mkdir(parents=True, exist_ok=True)
        if kind == "song":                       # one song per reel: the new one replaces the old
            for old in folder.iterdir():
                if old.suffix.lower() in AUDIO_EXT:
                    old.unlink()
        dest = folder / name
        if dest.exists() and dest.stat().st_size == size:
            return self.send_json(dict(ok=True, name=name, skipped=True))
        tmp = dest.with_name(dest.name + ".part")
        left = size
        with open(tmp, "wb") as f:
            while left > 0:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
                self._left = left
        if left:
            tmp.unlink(missing_ok=True)
            raise ValueError("upload was cut off - try again")
        tmp.replace(dest)
        if kind == "clip" and (job := read_job(trip)) and job.get("state") in ("done", "error"):
            write_job(trip, state="new")
        return self.send_json(dict(ok=True, name=name))


def discovery():
    """Answers the app's 'is ReelLab here?' broadcast so it finds this computer by itself."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("", DISCOVERY_PORT))
    except OSError:
        return
    while True:
        try:
            data, addr = s.recvfrom(256)
            if data.strip() == b"REELLAB?":
                s.sendto(json.dumps(dict(app="ReelLab", port=PORT, name=socket.gethostname())).encode(), addr)
        except OSError:
            time.sleep(1)


def is_tailscale(ip):
    """Tailscale gives every device an address in 100.64.0.0/10 that works from anywhere, privately."""
    p = [int(x) for x in ip.split(".")]
    return p[0] == 100 and 64 <= p[1] <= 127


def lan_ips():
    ips = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))       # no packet is sent; picks the Wi-Fi interface
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
        ips.add(info[4][0])
    return sorted(i for i in ips if not i.startswith("127."))


def main():
    global PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--new-pin", action="store_true", help="make a new PIN; paired phones must pair again")
    ap.add_argument("--local", action="store_true", help="only this computer (127.0.0.1), for testing")
    a = ap.parse_args()
    PORT = a.port
    import shutil
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found - " + INSTALL_HINT)
    editor.OUT = DATA / "output"
    editor.OUT.mkdir(parents=True, exist_ok=True)
    try:
        sys.stdout.reconfigure(line_buffering=True)      # show the PIN at once, also when logged
    except (AttributeError, ValueError):
        pass
    conf = load_conf(a.new_pin)
    host = "127.0.0.1" if a.local else "0.0.0.0"
    try:
        srv = ThreadingHTTPServer((host, PORT), H)
    except OSError:
        sys.exit(f"port {PORT} is busy - is ReelLab for phone already running?")
    if not a.local:
        threading.Thread(target=discovery, daemon=True).start()
    print("=" * 52)
    print("  ReelLab for phone is running")
    print(f"  PIN:  {conf['pin'][:3]} {conf['pin'][3:]}")
    ips = [] if a.local else lan_ips()
    remote = [i for i in ips if is_tailscale(i)]
    for ip in ips:
        if not is_tailscale(ip) and not ip.startswith("172."):      # 172.x = Hyper-V / WSL, not your Wi-Fi
            print(f"  address:  {ip}:{PORT}")
    for ip in remote:
        print(f"  from anywhere (Tailscale):  http://{ip}:{PORT}")
    print("  Open the ReelLab app on your phone (same Wi-Fi), or on iPhone the address in Safari.")
    print("  Windows asks once to allow network access: choose Private networks.")
    print("  Keep this window open. Ctrl+C to stop.")
    print("=" * 52)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
