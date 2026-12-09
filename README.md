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
- the upload page re-encodes the photo in the browser before sending it: it is scaled and center-cropped to the display's 800x480 and saved as a baseline (non-progressive) JPEG. jpegdec can't decode progressive JPEGs (cfr: https://github.com/pimoroni/pimoroni-pico/blob/main/micropython/modules/picographics/README.md#jpeg-files), and full-size phone photos exceed the 1MB upload limit. Uploads without JavaScript skip this step.

## Next

- update the display in the background, so we can respond from the webserver, even though the screen refresh takes a while
- add png support? maybe later, most usages would be for jpg
- optimize the image for eink in js before upload (dithering to the 7-color palette...)
- support multiple photos