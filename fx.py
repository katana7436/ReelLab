"""Effects and adjustments shared by autocut (first render), the editors (previews) and every re-render.

A timeline clip may carry:
  fx      one of EFFECTS ("" = none)            e.g. "punch"
  flash   bool, white flash on the cut
  speed   0.5 (slow motion) / 1 / 1.5 / 2
  text    a few words drawn big in the middle
The timeline may carry "adjust" (whole reel): grade (use the LUT), brightness, contrast, saturation, warmth,
grain, vignette. Missing keys mean "no change", so old timelines still render exactly as before.
"""
import hashlib, os, sys
from pathlib import Path

EFFECTS = {            # name: label shown in the editors
    "": "None",
    "zoom": "Slow zoom",
    "punch": "Punch in",
    "shake": "Shake",
    "rgb": "RGB split",
    "bw": "Black & white",
    "negative": "Negative",
}
SPEEDS = (0.5, 1.0, 1.5, 2.0)
ADJUST_DEFAULT = dict(grade=True, brightness=0.0, contrast=1.0, saturation=1.0, warmth=0.0, grain=0, vignette=False)

_FONTS = [r"C:\Windows\Fonts\impact.ttf", r"C:\Windows\Fonts\arialbd.ttf",
          "/System/Library/Fonts/Supplemental/Impact.ttf", "/Library/Fonts/Impact.ttf",
          "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"]


def ff_path(p):
    """A file path written inside an ffmpeg filter (escapes the Windows drive colon)."""
    return str(Path(p).resolve()).replace("\\", "/").replace(":", "\\:")


def font():
    return next((f for f in _FONTS if os.path.exists(f)), None)


def speed_of(c):
    try:
        s = float(c.get("speed") or 1.0)
    except (TypeError, ValueError):
        s = 1.0
    return min(4.0, max(0.25, s))


def src_len(c):
    """Seconds of source footage a clip uses (slow motion uses less, fast forward more)."""
    return float(c["dur"]) * speed_of(c)


def adjust_vf(adj):
    a = dict(ADJUST_DEFAULT, **(adj or {}))
    f = []
    b, ct, s = float(a["brightness"]), float(a["contrast"]), float(a["saturation"])
    if abs(b) > 1e-3 or abs(ct - 1) > 1e-3 or abs(s - 1) > 1e-3:
        f.append(f"eq=brightness={b:.3f}:contrast={ct:.3f}:saturation={s:.3f}")
    w = float(a["warmth"])
    if abs(w) > 1e-3:
        k = 0.18 * w
        f.append(f"colorbalance=rs={k:.3f}:bs={-k:.3f}:rm={k / 2:.3f}:bm={-k / 2:.3f}")
    if int(a["grain"]) > 0:
        f.append(f"noise=alls={int(a['grain'])}:allf=t+u")
    if a["vignette"]:
        f.append("vignette=angle=PI/4.5")
    return f


def text_file(text, cache_dir):
    """drawtext reads the words from a file, so quotes, colons and emoji need no escaping."""
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    p = Path(cache_dir) / ("t_" + hashlib.md5(text.encode("utf-8")).hexdigest()[:12] + ".txt")
    if not p.exists():
        p.write_text(text, encoding="utf-8")
    return p


def clip_vf(c, w, h, fps, lut=None, adjust=None, cache_dir=None):
    """Full -vf chain for one clip at w x h: crop/fill, speed, LUT, hero boost, reel adjustments, effect, flash, text."""
    n = max(1, round(float(c["dur"]) * fps))
    sp = speed_of(c)
    f = [f"scale={w}:{h}:force_original_aspect_ratio=increase", f"crop={w}:{h}", "setsar=1"]
    if abs(sp - 1) > 1e-3:
        f.append(f"setpts={1 / sp:.4f}*PTS")
    f.append(f"fps={fps}")
    a = dict(ADJUST_DEFAULT, **(adjust or {}))
    if lut and a["grade"] and Path(lut).exists():
        f.append(f"lut3d='{ff_path(lut)}'")
    if c.get("hero"):
        f.append("eq=saturation=1.08:contrast=1.04")
    f += adjust_vf(a)
    fx = c.get("fx") or ""
    big_w, big_h = (int(w * 1.1) // 2) * 2, (int(h * 1.1) // 2) * 2
    zp = f":d=1:x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s={w}x{h}:fps={fps}"
    if fx == "zoom":
        f.append(f"zoompan=z='1+0.12*on/{n}'" + zp)
    elif fx == "punch":
        f.append(f"zoompan=z='max(1.0,1.22-0.05*on)'" + zp)
    elif fx == "shake":
        dx, dy = (big_w - w) // 2, (big_h - h) // 2
        f += [f"scale={big_w}:{big_h}", f"crop={w}:{h}:x='{dx}+{dx * 0.85:.0f}*sin(n*2.3)':y='{dy}+{dy * 0.85:.0f}*cos(n*1.9)'"]
    elif fx == "rgb":
        s = max(2, round(w / 60))
        f.append(f"rgbashift=rh=-{s}:bh={s}:rv={s // 3}:bv=-{s // 3}:edge=smear")
    elif fx == "bw":
        f += ["hue=s=0", "eq=contrast=1.15"]
    elif fx == "negative":
        f += ["negate", "eq=contrast=1.3"]
    if c.get("flash"):
        f.append("fade=in:st=0:d=0.12:color=white")
    text = (c.get("text") or "").strip()[:40]
    ft = font()
    if text and ft and cache_dir:
        size = int(h * (0.15 if len(text) <= 5 else 0.10 if len(text) <= 11 else 0.065))
        f.append(f"drawtext=fontfile='{ff_path(ft)}':textfile='{ff_path(text_file(text, cache_dir))}'"
                 f":fontsize={size}:fontcolor=white:borderw={max(2, size // 22)}:bordercolor=black@0.7"
                 f":x=(w-text_w)/2:y=(h-text_h)/2")
    return ",".join(f)


def auto_fx(clips, style=None, beats=None):
    """Gives a fresh cut effects in the spirit of the reference: more and harder effects for a fast,
    flashy reference; a calm reference gets slow zooms only. Changes the clips in place."""
    st = (style or {}).get("fx") or {}
    cps = float(((style or {}).get("pacing") or {}).get("cuts_per_sec") or 0.6)
    energy = st.get("energy") or ("high" if cps >= 1.3 else "mid" if cps >= 0.7 else "low")
    flashes = float(st.get("flash_per_sec") or 0)
    bw = float(st.get("bw_ratio") or 0)
    cycle = {"high": ["punch", "shake", "rgb", "punch", "zoom", "shake"],
             "mid": ["zoom", "punch", "", "zoom", "shake", ""],
             "low": ["zoom", "", "zoom", ""]}[energy]
    flash_every = 0 if energy == "low" and flashes < 0.1 else (2 if energy == "high" or flashes >= 0.4 else 4)
    for i, c in enumerate(clips):
        c.setdefault("speed", 1.0)
        if c.get("hero"):
            c["fx"], c["flash"] = ("punch" if energy != "low" else "zoom"), energy != "low"
            continue
        c["fx"] = cycle[i % len(cycle)]
        c["flash"] = bool(flash_every and i and i % flash_every == 0)
        if bw >= 0.5:
            c["fx"] = "bw" if c["fx"] in ("", "zoom") else c["fx"]
    return clips


def default_adjust(style=None):
    a = dict(ADJUST_DEFAULT)
    st = (style or {}).get("fx") or {}
    if st.get("grain"):
        a["grain"] = int(st["grain"])
    if st.get("vignette"):
        a["vignette"] = True
    return a
