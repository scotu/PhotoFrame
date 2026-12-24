# WIP: creating a photo frame for the Pimoroni Inky Frame display with a self-hosted webapp to allow photo upload directly from a device on the same Wi-Fi network.

This is my first project involving any hardware, so as a backend developer I had to put a webserver on that thing. That makes it usable offline and without juggling sd cards. Moreover, in the future, we can offload work on the user's browser by serving a javascript app, letting us do things a microcontroller might not be suitable for (e.g. image processing).

I love eink, and while the colors on the Inky frame are pretty limited, they can still make for a nice photo frame, plus it can be made so that it doesn't need constant energy, something that always turned me off (ehm) of digital frames.

The ultimate goal is to have a prototype for a DIY eink photo frame, that is offline operable (no saas or external services, although it will need a local network) and that uses energy only when changing picture (either on a schedule or on command) so it can be cordless with a long battery life.

## Setup

Change the value of COUNTRY to your 2 letter country code in WIFI_CONFIG.py.

Copy `*.py`, `html` and `lib` to the board. `lib/microdot.mpy` is `lib-src/microdot.py` precompiled, as compiling it on the board at boot takes nearly all its memory. To rebuild it: `uvx --from mpy-cross mpy-cross -O2 -o lib/microdot.mpy lib-src/microdot.py`. Delete `lib/microdot.py` from the board if it's there, or it's used instead.

Running main.py will start the webapp, at http://photoframe.local (or scan the QR code that button C shows).

### Wi-Fi

When the frame knows no Wi-Fi network, or can't join any it knows, it works offline: it shows and cycles its photos, and the buttons work. Press **C** to see how to set up Wi-Fi (shown right away if there are no photos, or if a network just chosen didn't work): scan a QR code to join the frame's own "PhotoFrame" network, and a page opens to choose a network and type its password. If it does know one, it keeps trying in the background, every 10 minutes.

To change network later, use "Wi-Fi settings" on the web page, or press **D** on the frame (again to leave). The page can also forget every network, e.g. before giving the frame away. The frame remembers up to 5.

Networks are kept in `wifi.json` on the board. Optionally, a `secrets.py` provides the first one:

```
WIFI_SSID = 'your_wifi_ssid'
WIFI_PASSWORD = 'your_wifi_password'
```

It's only read while there's no `wifi.json`, and deleted from the board when forgetting all networks.

## Current status

- the web page lets you upload several photos at once, and show or delete the ones on the frame. They're kept on the SD card in `pics/gallery`.
- on USB power the frame moves to the next photo at regular intervals, which the page lets you choose. On battery it stays on one.
- buttons: **A** previous photo, **E** next photo, **C** shows or hides a QR code that opens the web page. The frame can't read buttons or answer web requests while it redraws (about 40 seconds).
- `mdns.py` answers for `photoframe.local`, as the responder in MicroPython's Pico W firmware doesn't work. Routers that resolve DHCP hostnames may know the frame by e.g. `photoframe.home` too.
- the upload page scales and center-crops the photo to the display's 800x480 in the browser, and previews it as the panel will show it, using the panel's measured colours. Photo adjustments (brightness, contrast, saturation, auto levels, with Natural and Vivid presets) are applied before sending. Uploads without JavaScript skip all of this.
- two ways to dither the photo to the panel's 7 colours:
    - **Smooth** (default): the browser dithers with Floyd–Steinberg against the panel's measured colours, after mapping colours the panel can't reproduce into its gamut, and sends a 4-bit indexed PNG. The frame draws it as is with pngdec (`PNG_POSTERISE`). Needs firmware with pngdec; the page checks `/info` and falls back otherwise.
    - **Frame's built-in**: the browser sends a baseline JPEG (jpegdec can't decode progressive ones, cfr: https://github.com/pimoroni/pimoroni-pico/blob/main/micropython/modules/picographics/README.md#jpeg-files) and PicoGraphics dithers it with a 4x4 ordered pattern. PicoGraphics first reduces every colour to 3 bits per channel, which causes visible bands in gradients.
- `html/eink.js` holds the image pipeline, including an exact port of PicoGraphics' Inky 7 dithering used for the preview.

## Next

- answer web requests and buttons during a redraw. `update()` blocks for 40 seconds even after `set_blocking(False)`
- sleep between photos on battery
- check the measured panel colours against this frame (photo of a test chart) and tune `PANEL_PALETTE`
- let the user choose the crop instead of always centering
- maybe: update the frame's code over Wi-Fi, see [docs/ota-updates.md](docs/ota-updates.md) (a proposal, not scheduled)
## Offline PR checks

Run `sh scripts/check.sh` from the root with Python 3.12.10 and Node 24.14.0 (the CI pins). No packages, board, credentials or network are needed. Keep scripts and host tools off the Pico. The Python check parses device sources with the project's Python 3.10 syntax floor and exercises gallery recovery using a temporary card. The Node fixture checks palette order and odd-width row packing in an indexed PNG without relying on compressed byte identity.

Host parsing cannot establish MicroPython compatibility. Before adding a blocking mpy-cross check, identify the installed Pimoroni firmware revision, match its bytecode version and architecture, and reproduce the vendored Microdot build. Verify the display and power cycle on hardware before release.

Install pre-commit 4.2.0 and Gitleaks 8.30.1 (`uv tool install pre-commit==4.2.0`, `brew install gitleaks`). Run `pre-commit install` after adopting this configuration across active branches. Commit and merge hooks scan staged changes with redaction and run the offline suite. GitHub Actions repeats the suite for PRs on a standard Linux runner. This status is advisory until configured as a required check.
