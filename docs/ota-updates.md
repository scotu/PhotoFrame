# Updating the frame over Wi-Fi

Status: **a proposal to think about, not scheduled.** Nothing here is built yet. Read
"Open questions" before deciding to build it.

## Goal

When a new version of the frame's code is published, the frame notices, tells the user
on its web page, and installs it when asked. Nobody needs to plug it into a computer.

## Scope

| Layer | Over Wi-Fi? | Why |
|---|---|---|
| App code: `*.py`, `lib/*.mpy`, `html/` | Yes | They're files on the board's filesystem. Download them and switch over to them. |
| Pimoroni MicroPython firmware (picographics, jpegdec, pngdec) | No | MicroPython has no OTA firmware update for the RP2040. Doing it means a custom bootloader, and a mistake bricks the board. Firmware updates stay "plug in USB". |

Because firmware is out of scope, every update must say which firmware it needs, and
the frame must refuse one its firmware can't run (see "Compatibility").

Existing libraries (Senko, ugit, micropython-ota-updater) mirror a GitHub repo onto
the board. None of them survives losing power mid-update or rolls back a version that
crashes, so the plan is our own module of about 150 lines, with no new dependency.

## How it would work

### 1. Publishing a version

Each release has a `manifest.json`, published as a GitHub release asset or as a file
in the repo (to be decided):

```json
{
  "version": 8,
  "mpy": 6,
  "firmware": "v1.23.0",
  "files": [
    {"path": "main.py", "size": 12909, "sha256": "…"},
    {"path": "lib/microdot.mpy", "size": 31337, "sha256": "…"},
    {"path": "html/index.html", "size": 20480, "sha256": "…"}
  ]
}
```

The files are served next to it. A small script in the repo builds the manifest, so
that the checksums are never written by hand.

### 2. Noticing an update

- The frame fetches the manifest about once a day, only on USB power, so the battery
  isn't spent on it. On battery it never checks.
- If `version` is newer than the installed one and the frame can run it, `/info`
  reports it and the web page shows "Version 8 available – Install".
- Installing is the user's choice, not automatic: the frame stops answering for a
  minute or two while it installs, and someone might be using it.

### 3. Downloading, in a clean boot

Clicking Install saves a flag and restarts the frame. At the next start, before
anything else is imported, the updater:

1. mounts the SD card and joins Wi-Fi,
2. downloads each file in chunks to `/sd/update/<version>/`,
3. checks every file's size and SHA-256 against the manifest,
4. installs (step 4) and restarts.

A fresh boot means the download has all the memory it needs. Today `main.py`
imports `hardware` first, because the PNG decoder needs a single ~48KB block, and
TLS needs a lot of memory as well. The SD card means the download doesn't need room
on flash.

If anything fails (no Wi-Fi, a bad checksum, a full card), the updater deletes the
partial download, notes the error for the web page to show, and starts the current
version as usual.

Changes this needs: `hardware.py` currently mounts the card itself, and the card
must be set up before the screen. Mounting would move to a small module that both the
updater and `hardware.py` use, and that mounts only once.

### 4. Installing, so a power cut can't break it

- The app lives in versioned folders on flash: `/app/7/`, `/app/8/`.
- A small `main.py`, which never changes, reads `/app/current` (e.g. `7`), puts that
  folder first in `sys.path`, and imports the app from there.
- Installing copies the checked files into `/app/8/`, then rewrites `/app/current`
  the same way `wifi.py` saves `wifi.json`: write to a temporary file, then rename it.
  Wherever power is lost, either 7 or 8 is complete and `current` names one of them.
- The previous folder is kept for rollback, and older ones are deleted. The app is
  about 100KB, so two copies fit easily on flash.
- `html/` moves into the version folder too, so pages and code always match.

The small `main.py` must stay simple enough that it never needs updating: if it
does, that's a USB update.

### 5. Rolling back

- A newly installed version starts "on trial". The small `main.py` counts its boots
  in a file.
- Once the web server is running, the app marks itself good, which clears the trial.
- After 2–3 boots on trial without that, `main.py` switches `current` back to the
  previous version, and the web page explains that the update was undone.
- Limit: a version that freezes without crashing doesn't restart by itself, so it is
  only rolled back after a power cycle. The watchdog can't help: on the RP2040 it
  waits at most ~8 seconds, and a redraw blocks for ~40.

### 6. Compatibility

- `.mpy` files only load if their format matches the firmware's
  (`sys.implementation._mpy`). The manifest says which format it needs, and the
  frame ignores an update it can't load, rather than installing it and failing to
  start.
- The manifest also names the minimum firmware. If the frame's firmware is older, the
  web page says a USB firmware update is needed first, instead of offering Install.
- Files in `wifi.json`, `/sd/pics` and the photo settings are data, not code: an
  update never touches them. A version that changes their format must read the old one.

### 7. Trust

This is the weakest part on this hardware.

- MicroPython can compute SHA-256 but can't check public-key signatures. The
  checksums only catch damaged downloads, so whoever serves the manifest decides what
  runs on the frame.
- That makes properly checked HTTPS essential:
  - Only `ssl.CERT_REQUIRED` checks the server's certificate on this port; the
    default is not to check.
  - The root certificate for GitHub's servers ships with the code (`cadata`), and has
    to be replaced before it expires, by an update.
  - The clock must be right first: set it with `ntptime` before connecting.
- People report errors getting `CERT_REQUIRED` to work on the Pico W, so this is the
  first thing to test (see "Open questions").

## Considered and set aside

**The browser downloads the update and uploads it to the frame**, like photos. It
fits "no external services" better, and the frame never does HTTPS. But anyone on the
home network could then send the frame code, as they can send it photos today, and
without signatures there's nothing to stop that. It could still be a manual "upload an
update file" option on the web page, for frames that can't reach GitHub.

**Automatic installs.** Simpler for the user, but the frame goes unresponsive at a
time they didn't choose, and a broken release reaches every frame at once.

**Running the app from the SD card.** Swapping versions would be easier, but removing
or swapping the card would stop the frame from starting.

## Open questions

1. Does HTTPS with `CERT_REQUIRED` and a bundled root certificate reach GitHub with
   our firmware? How much memory does it take? This decides whether the plan works.
2. GitHub Releases or a file in the repo? Releases give a clean "latest" and explicit
   publishing. Release downloads go through a redirect to another host, and that host
   needs its certificate checked too.
3. Do we want signatures anyway? A pure-Python Ed25519 check might take too long on
   the RP2040, and that needs measuring. Signatures would make the browser-upload
   option safe and let us host updates anywhere.
4. How are files that were deleted in a new version handled? With version folders it
   comes free: the new folder simply doesn't contain them.
5. Migrating existing frames: the first switch to the versioned layout (small
   `main.py` + `/app/`) has to be installed over USB.
