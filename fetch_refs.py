"""Downloads the reference reels listed in reference/<trip>/links.txt and analyses their style.

  python fetch_refs.py                      every trip that has a links.txt (asks for a link if there is none)
  python fetch_refs.py --trip gym           one trip
  python fetch_refs.py --trip gym --link https://www.instagram.com/reel/...   add a link and fetch it

Instagram often refuses downloads from computers that are not logged in. When that happens this tries again
with the Instagram login of a browser on this computer (Firefox, Edge, Chrome). Nothing is sent anywhere else.
If every try fails: save the reel on your phone and put the video file in reference/<trip>/ yourself.
"""
import argparse, re, subprocess, sys, time
from pathlib import Path
from reellab_paths import ROOT, DATA

REF = DATA / "reference"
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
BROWSERS = ["firefox", "edge", "chrome", "brave"] if sys.platform == "win32" else ["firefox", "chrome", "safari", "brave"]


def update_ytdlp(max_age_days=3):
    """Instagram changes often and an old yt-dlp then fails, so keep it fresh (at most every few days)."""
    stamp = ROOT / "tools" / "yt_dlp_updated"
    if stamp.exists() and time.time() - stamp.stat().st_mtime < max_age_days * 86400:
        return
    print("updating the downloader (yt-dlp)...", flush=True)
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "--quiet", "yt-dlp"],
                       capture_output=True, text=True)
    if r.returncode == 0:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
    else:
        print("  could not update yt-dlp (offline?) - trying with the installed version")


def reason(out):
    line = next((l for l in reversed(out.splitlines()) if "ERROR" in l), "")
    return re.sub(r"^ERROR:\s*(\[\w+\]\s*)?(\S+:\s*)?", "", line).split(". ")[0][:160] or "unknown error"


def download(link, folder, quiet=False):
    """Returns (ok, message). Tries without a login first, then with each browser's login."""
    folder.mkdir(parents=True, exist_ok=True)
    tries = [[]] + ([["--cookies-from-browser", b] for b in BROWSERS] if "instagram.com" in link else [])
    first = None
    for extra in tries:
        if extra and not quiet:
            print(f"  retrying with your {extra[1].title()} login...", flush=True)
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "-P", str(folder),
                            "-o", "ref_%(id)s.%(ext)s", "-f", "bv*[height<=1920]+ba/b", "--merge-output-format", "mp4",
                            "--no-progress", "--download-archive", str(folder / "_downloaded.txt"), *extra, link],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            return True, "downloaded" if "has already been recorded" not in r.stdout else "already downloaded"
        first = first or reason(r.stdout + r.stderr)
    return False, first


def ask_for_link():
    print("No reference links yet.")
    print("Paste the link of the reel whose style you want to copy (Instagram / YouTube / TikTok), or press Enter to stop:")
    link = input("> ").strip()
    if not link:
        return None
    trip = input("Name for this project (e.g. gym, goa_trip) [myreel]: ").strip() or "myreel"
    trip = re.sub(r"[^a-z0-9]+", "_", trip.lower()).strip("_") or "myreel"
    return trip, link


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trip")
    ap.add_argument("--link", help="add this link to the trip's links.txt first")
    ap.add_argument("--no-analyse", action="store_true")
    a = ap.parse_args()

    if a.link:
        if not a.trip:
            sys.exit("--link needs --trip")
        f = REF / a.trip / "links.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        old = f.read_text(encoding="utf-8").split() if f.exists() else []
        if a.link not in old:
            f.write_text("\n".join(old + [a.link]) + "\n", encoding="utf-8")

    trips = [REF / a.trip] if a.trip else sorted(p for p in REF.glob("*") if (p / "links.txt").exists())
    if not trips and sys.stdin.isatty():
        try:
            got = ask_for_link()
        except (EOFError, KeyboardInterrupt):
            got = None
        if got:
            (REF / got[0]).mkdir(parents=True, exist_ok=True)
            (REF / got[0] / "links.txt").write_text(got[1] + "\n", encoding="utf-8")
            trips = [REF / got[0]]
    if not trips:
        print(f"Nothing to fetch. Put reel links (one per line) in {REF / '<project>' / 'links.txt'}")
        return 1

    update_ytdlp()
    failed = 0
    for t in trips:
        links = [l.strip() for l in (t / "links.txt").read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.strip().startswith("#")] if (t / "links.txt").exists() else []
        print(f"\n===== {t.name}: {len(links)} link(s) =====")
        for link in links:
            print(f"- {link}", flush=True)
            ok, msg = download(link, t)
            print(f"  {'OK' if ok else 'FAILED'}: {msg}")
            failed += not ok
        if not any(p.suffix.lower() in VIDEO_EXT for p in t.iterdir()):
            print(f"  no reference video in {t} - nothing to analyse")
            continue
        if not a.no_analyse:
            subprocess.run([sys.executable, str(ROOT / "analyze_style.py"), "--trip", t.name])
    if failed:
        print(f"\n{failed} link(s) failed. Usual fixes:\n"
              "  - log in to Instagram in Firefox/Edge/Chrome on this computer and run this again\n"
              "  - or save the reel on your phone and copy the video into the project's reference folder")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
