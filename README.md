WIP project: creating a photo frame with the Inky frame display with a self hosted webapp to upload photos.

Setup:
Make sure you have/add a secrets.py file with the following variables:
```
WIFI_SSID = 'your_wifi_ssid'
WIFI_PASSWORD = 'your_wifi_password'
```

Run main.py to start the webapp.

Current status:
- index works, let you upload a photo but it's unclear if it's corrupted or is it's served corrupted as the static endpoint is successful but the photo seems to be corrupted at that point.
- read the sdcard directly to ensure the photo is not corrupted?
- verify the sd mounting code (spi) is correct?