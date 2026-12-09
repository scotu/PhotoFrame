# WIP: creating a photo frame for the Pimoroni Inky Frame display with a self-hosted webapp to allow photo upload directly from a device on the same Wi-Fi network.

This is my first project involving any hardware, so as a backend developer I had to put a webserver on that thing. That makes it usable offline and without juggling sd cards. Moreover, in the future, we can offload work on the user's browser by serving a javascript app, letting us do things a microcontroller might not be suitable for (e.g. image processing).

I love eink, and while the colors on the Inky frame are pretty limited, they can still make for a nice photo frame, plus it can be made so that it doesn't need constant energy, something that always turned me off (ehm) of digital frames.

The ultimate goal is to have a prototype for a DIY eink photo frame, that is offline operable (no saas or external services, although it will need a local network) and that uses energy only when changing picture (either on a schedule or on command) so it can be cordless with a long battery life.

## Setup

Make sure you have/add a secrets.py file with the following variables:

```
WIFI_SSID = 'your_wifi_ssid'
WIFI_PASSWORD = 'your_wifi_password'
```

Change the value of COUNTRY to your 2 letter country code in WIFI_CONFIG.py (TODO: configure all of this with a file on the sd card?)

Running main.py will start the webapp.

## Current status

- webserver initiates serving an index showing the current photo
- upload endpoint lets you upload a photo, and it displays the photo on the inkyframe after upload. 
- the upload page scales and center-crops the photo to the display's 800x480 in the browser, and previews it as the panel will show it, using the panel's measured colours. Photo adjustments (brightness, contrast, saturation, auto levels, with Natural and Vivid presets) are applied before sending. Uploads without JavaScript skip all of this.
- two ways to dither the photo to the panel's 7 colours:
    - **Smooth** (default): the browser dithers with Floyd–Steinberg against the panel's measured colours, after mapping colours the panel can't reproduce into its gamut, and sends a 4-bit indexed PNG. The frame draws it as is with pngdec (`PNG_POSTERISE`). Needs firmware with pngdec; the page checks `/info` and falls back otherwise.
    - **Frame's built-in**: the browser sends a baseline JPEG (jpegdec can't decode progressive ones, cfr: https://github.com/pimoroni/pimoroni-pico/blob/main/micropython/modules/picographics/README.md#jpeg-files) and PicoGraphics dithers it with a 4x4 ordered pattern. PicoGraphics first reduces every colour to 3 bits per channel, which causes visible bands in gradients.
- `html/eink.js` holds the image pipeline, including an exact port of PicoGraphics' Inky 7 dithering used for the preview.

## Next

- update the display in the background, so we can respond from the webserver, even though the screen refresh takes a while
- check the measured panel colours against this frame (photo of a test chart) and tune `PANEL_PALETTE`
- let the user choose the crop instead of always centering
- support multiple photos