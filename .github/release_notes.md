**New: ReelLab on your phone (Android).** Paste a reel link (or share it from Instagram), pick your clips, and your PC makes the edit in that reel's style. The timeline then opens on the phone: move, swap, trim, render, save to Gallery.

**Install**
- **Computer** (does the editing): download `ReelLab-windows.zip` or `ReelLab-mac.zip`, extract, double-click `INSTALL`. Then double-click `START_PHONE` and keep it open; it shows a PIN.
- **Phone**: download `ReelLab.apk` on the phone and open it (Android 8+; allow "install unknown apps" when asked). Same Wi-Fi as the computer, tap your computer, type the PIN.

**Fixed**
- Reference reels failed to download on a fresh install: `FETCH_REFS` now asks for a link, keeps the downloader up to date, and retries Instagram with your browser's login. Clear message when a reel can't be fetched.
- The Windows installer could crawl for 20+ minutes on the FFmpeg download: it now uses a fast mirror, retries, and never reuses a half-finished download.

Copy style only: never repost other people's videos or audio.
