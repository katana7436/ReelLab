# ReelLab

[![install + self-test](https://github.com/katana7436/ReelLab/actions/workflows/test.yml/badge.svg)](https://github.com/katana7436/ReelLab/actions/workflows/test.yml)

Turns your travel footage into fast-cut, beat-synced 9:16 Instagram reels that copy the pacing and colour of reels you like.
It also includes a timeline editor in your browser and optional posting to Instagram.
Everything runs on your own computer: free, no subscription, no paid AI, and your footage never leaves your computer.

**Works on Windows 10/11 and macOS (Apple Silicon and Intel).** Linux works too if ffmpeg is installed.
Every change is tested automatically on clean Windows, Mac and Linux machines (badge above).

**Video guide (95 s):** [watch / download](https://github.com/katana7436/ReelLab/releases/latest/download/ReelLab_guide.mp4)

## Download
Easiest: from the [latest release](https://github.com/katana7436/ReelLab/releases/latest) download
**[ReelLab-windows.zip](https://github.com/katana7436/ReelLab/releases/latest/download/ReelLab-windows.zip)** or
**[ReelLab-mac.zip](https://github.com/katana7436/ReelLab/releases/latest/download/ReelLab-mac.zip)**.
(Or click the green **Code** button > **Download ZIP** for both in one.)
- **Windows:** right-click the zip > *Extract All*. A short path such as `D:\ReelLab` or `C:\ReelLab` is safest.
- **Mac:** double-click the zip, then move the `ReelLab` folder somewhere easy, e.g. your home folder.

You need about **3 GB free disk** and internet for the first install. No admin password is needed, and nothing is installed outside the ReelLab folder.

## Install - Windows
1. Open the folder and double-click **`INSTALL.bat`** (5-15 min).
   If a blue *Windows protected your PC* box appears, click **More info > Run anyway**.
2. It downloads Python and FFmpeg into the folder's `tools\`, installs the libraries, then runs a self-test.
   Every line should say `PASS`, ending with **ALL CHECKS PASSED**.

## Install - Mac
1. Open **Terminal** (Cmd+Space, type *Terminal*, Enter).
2. Type `bash ` (with a space), drag the file **`install_mac.sh`** from the folder into the Terminal window, then press **Enter** (5-15 min).
3. It downloads Python and FFmpeg into the folder's `tools/`, installs the libraries, then runs a self-test ending with **ALL CHECKS PASSED**.

You only do this once. After that the `.command` files (MAKE_REEL, START_EDITOR, FETCH_REFS) open with a double-click.
(Double-clicking `INSTALL.command` also works, but macOS blocks downloaded scripts the first time; the Terminal way avoids that.)

**Uninstall:** delete the folder. Moved the folder? Run the installer again; it repairs itself.

## Quick start
In the steps below, Windows files end in `.bat` and Mac files end in `.command`.
1. Copy your clips into `raw/<trip>/` (e.g. `raw/goa/`). Splitting them into `horizontal/` / `vertical/` subfolders is optional.
2. Put one song in `music/` (or `music/<trip>/` for a song per trip).
3. Optional: double-click **FETCH_REFS** and paste the link of a reel whose style you want to copy (or put several links in `reference/<trip>/links.txt`, one per line). It downloads and analyses them.
4. Double-click **MAKE_REEL** and type the trip name. Your reel appears in `output/<trip>/reel_preview.mp4`.
5. Double-click **START_EDITOR** to watch, fix and re-render the reel in your browser, then post it.

Use your own footage and music you're allowed to use. Reference reels are only analysed for style: never repost other people's videos or audio.

**Reference won't download?** Instagram often blocks downloads from computers that aren't logged in. FETCH_REFS then
retries with the Instagram login of Firefox, Edge or Chrome on this computer, so log in to Instagram in one of them and
run it again. If it still fails, save the reel on your phone and copy the video file into `reference/<trip>/` yourself.

**Something wrong?** Run the self-test: `.venv\Scripts\python.exe selftest.py` (Windows) or `.venv/bin/python selftest.py` (Mac), and open an issue with its output.

## Folders
| Folder | What |
|---|---|
| `raw\<trip>\horizontal\`, `raw\<trip>\vertical\` | your clips (never modified) |
| `music\` | one song, the first audio file found is used |
| `reference\<trip>\links.txt` | links to reels whose style you want to copy |
| `output\<trip>\` | everything generated |

Trip names must match between `raw\` and `reference\` (e.g. `himachal`, `kerala`).

## Phone app (Android)
Make reels from your phone; the editing runs on your computer over your home Wi-Fi.
1. On the computer: double-click **START_PHONE** (`.bat` / `.command`). It shows a 6-digit PIN. Keep the window open.
   The first time, Windows asks whether Python may use the network: choose **Private networks**.
2. On the phone: install **[ReelLab.apk](https://github.com/katana7436/ReelLab/releases/latest/download/ReelLab.apk)**
   (Android 8+; allow "install unknown apps" for your browser when asked). Open it, tap your computer, type the PIN.
3. Paste a reel link (or share it from Instagram straight to ReelLab), choose your clips and a song, tap **Make my reel**.
4. When it's done the timeline opens: move, swap, trim or delete shots, change each shot's effect (slow zoom, punch in,
   shake, RGB split, black & white, negative), add a flash on the cut, slow motion or text, and adjust the whole reel's look
   (grade, brightness, contrast, saturation, warmth, grain, vignette). Then **Save & render** and **Save to phone**
   (it lands in Gallery > Movies > ReelLab).

**Reference music:** with a reference link the reel is cut to that reel's own soundtrack (switch it off to use your song).
That version is for checking the edit. To post, use **Save without sound**, then in Instagram open the reference reel,
tap its audio > **Use audio** and add your video. Uploading someone else's song can get the reel muted or removed.

Phone and computer must be on the same Wi-Fi. Not found? Type the address the START_PHONE window shows
(e.g. `192.168.1.20:8770`). Office / hotel Wi-Fi often blocks devices from seeing each other: use your phone's hotspot instead.
The app source is in `android/`; GitHub Actions builds it and tests it on an emulator (`.github/workflows/android.yml`).

## iPhone
There's no App Store app (that needs a Mac and a paid Apple developer account); the same app runs in Safari instead:
1. Start **START_PHONE** on the computer. In Safari on the iPhone open the address it shows (e.g. `http://192.168.1.2:8770`).
2. Tap **Share > Add to Home Screen**. ReelLab now opens full-screen from its own icon. Type the PIN once there.
3. **Save to phone**: tap Save, wait a moment, tap Save again and choose **Save Video** (goes to Photos). Over plain
   `http://` Safari puts it in the Files app instead: open it there, Share > Save Video.

## Use it from anywhere (phone not at home)
The computer still does the editing, so it must be on with START_PHONE running. Recommended: **Tailscale** (free; a private
network between *your* devices, nothing is opened to the internet):
1. Install Tailscale on the computer and on the phone (tailscale.com/download), log in to the same account on both.
2. On the computer, once, in a terminal: `tailscale serve --bg 8770`. It prints an address like
   `https://desktop-xyz.tail1234.ts.net` (if it asks, click its link to turn on HTTPS for your tailnet).
3. On the phone (Tailscale switched on) open that address in Safari / type it in the Android app, PIN once, Add to Home Screen.
   With this `https://` address the iPhone saves straight to Photos.

Don't forward port 8770 on your router: the PIN is the only lock, and the whole internet could try it.
Uploading clips over mobile data is slow (a 1-minute 4K clip is ~400 MB): pick fewer or shorter clips when away.

## Make a reel
The commands below are for Windows. On a Mac use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`.

1. Put a song in `music\`.
2. `FETCH_REFS.bat`: downloads the reference reels and writes `reference\<trip>\_analysis\style.json`.
3. `MAKE_REEL.bat` (asks for the trip), or:
   ```powershell
   .\.venv\Scripts\python.exe autocut.py --trip kerala --style --no-preview
   ```
   Writes `output\<trip>\reel_timeline.fcpxml` (DaVinci Resolve: File > Import > Timeline),
   `timeline.json` (for the editor), `shots.json`, and, without `--no-preview`, `reel_preview.mp4`.

   A clip shows up sideways? The phone was turned while portrait-locked, so the file itself is sideways.
   Leave it out with `--exclude <file name>` (several names allowed).

## Edit the timeline
```powershell
.\.venv\Scripts\python.exe editor.py
```
Then open http://127.0.0.1:8765. Each block on the bottom track is one cut, and the ticks on the ruler are music beats.
- Click a clip, then pick a different shot on the right, or drag on the filmstrip to choose which part of the shot plays.
- Move earlier/later, split on a beat, merge, delete, or toggle hero. Undo with Ctrl+Z.
- **Save** rewrites `timeline.json` (the old one becomes `timeline.prev.json`) and `reel_timeline.fcpxml`.
- **Render preview** makes the full-quality `reel_preview.mp4`. Rendering is slow on laptops without a graphics card.

The editor plays low-res preview clips stored in `output\<trip>\_editor_cache\`. Your 4K HEVC footage won't play in a browser directly. The cache is safe to delete.
Clip lengths stay on the beat grid, so swapping or moving changes which shot fills a slot, not how long the slot is.

**Editing a video that's already rendered** (e.g. `output\himachal\Himachal_ref2_v2.mp4`): an MP4 has no timeline inside it, so import it first.
```powershell
.\.venv\Scripts\python.exe import_video.py output\himachal\Himachal_ref2_v2.mp4
```
This detects the cuts (one clip per cut, use `--threshold 20` for more cuts) into `output\himachal_ref2_v2\`, using the video's own soundtrack.
You can reorder, trim, change length, split, delete and render. Titles burned into the picture stay, and the clips can't be swapped for raw shots. The original MP4 is never changed.

Shortcut: double-click `START_EDITOR.bat` (Windows) or `START_EDITOR.command` (Mac). Opening `editor\index.html` directly does not work, because it needs the server.

## Other tools
- `make_captions.py video [--burn] [--lang hi]`: subtitles (faster-whisper)
- `npx hyperframes ...`: titles and overlays rendered as video
- `selftest.py`: checks the whole pipeline on generated test clips (the installers run it).
- `setup.ps1`: Windows developer setup (adds Node.js, HyperFrames, Claude Code). Not needed to use ReelLab.

## Post to Instagram
`insta_post.py` publishes a rendered reel using Instagram's official API. The file is uploaded straight from this laptop, so no public link is needed.
```powershell
.\.venv\Scripts\python.exe insta_post.py --check
.\.venv\Scripts\python.exe insta_post.py output\kerala\reel_preview.mp4 --caption "Kerala" --dry-run
.\.venv\Scripts\python.exe insta_post.py output\kerala\reel_preview.mp4 --caption-file caption.txt
```
It always asks "Type yes" before posting (skip that with `--yes`). In the editor, **Post to Instagram** does the same for the last render.

One-time setup, about 20 minutes (Meta renames its menus often, so look for these words):
1. **Instagram app**: Settings > Account type and tools > *Switch to professional account* (Creator is fine, and it's free).
2. **Link it to a Facebook Page.** Create a Page if you don't have one, then in the Page's settings go to *Linked accounts > Instagram*.
3. Go to **developers.facebook.com** > My Apps > *Create app*. Choose the Business type / the use case that manages Instagram content, then add the Instagram product with *Facebook Login for Business*. In Development mode it can post to your own account without Meta's app review.
4. In the **Graph API Explorer**, pick your app and add the permissions `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement` and `business_management`. Then click *Generate Access Token*.
5. **Get your Instagram account ID.** In the Explorer, run `me/accounts?fields=instagram_business_account`. The number inside `instagram_business_account` is `IG_USER_ID`.
6. **Make the token last ~60 days.** Open the *Access Token Debugger* and click *Extend Access Token*.
7. Copy `.env.example` to `.env`, paste the two values in, and run `insta_post.py --check`.
   `.env` is in `.gitignore`, so never paste the token anywhere else.

Limits: MP4/MOV, 3 s to 15 min, 300 MB max. Vertical 1080x1920 looks best.
A song baked into the video isn't Instagram's licensed music, and copyrighted tracks can get a reel muted. Instagram's own music can only be added in the Instagram app.
