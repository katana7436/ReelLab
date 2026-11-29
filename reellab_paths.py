"""Shared paths for every ReelLab script (Windows, macOS, Linux).

- ROOT: the ReelLab folder (where the scripts are).
- DATA: where raw\\, music\\, reference\\ and output\\ live. Same as ROOT unless the
  REELLAB_HOME environment variable points somewhere else (the self-test uses this).
- Puts the ffmpeg that INSTALL downloaded (tools/ffmpeg/bin or tools/bin) first on PATH,
  so nothing has to be added to the system PATH.
"""
import os, sys
from pathlib import Path

# Windows consoles can't print emoji (common in downloaded reel names): never crash on them
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("REELLAB_HOME") or ROOT).resolve()

_exe = ".exe" if os.name == "nt" else ""
for _d in (ROOT / "tools" / "ffmpeg" / "bin", ROOT / "tools" / "bin"):
    if (_d / f"ffmpeg{_exe}").exists():
        os.environ["PATH"] = str(_d) + os.pathsep + os.environ.get("PATH", "")
        break

INSTALL_HINT = "run INSTALL first (INSTALL.bat on Windows, INSTALL.command on Mac)"


def load_audio_16k(path):
    """Audio of any video/audio file as 16 kHz mono float32 (what faster-whisper wants).
    Decoded with ffmpeg so faster-whisper never has to open files itself: its own decoder
    breaks with newer PyAV releases (av 19 removed an argument it passes)."""
    import subprocess
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()
