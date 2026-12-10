"""The SD card, the screen and the image decoders.

main.py imports this before anything else, because the order matters:
- The PNG decoder needs a single ~48KB block of memory, which can't be found once the
  heap has filled up and fragmented. So it's created first, and only once.
- The SD card and the screen share SPI0. With the screen set up before the card,
  decoding is ~4x slower.
"""

import gc
import machine
import os
import sdcard
import jpegdec
from picographics import PicoGraphics, DISPLAY_INKY_FRAME_7 as DISPLAY  # 7.3"

try:
    import pngdec  # in Pimoroni firmware since mid-2023; lets the browser do the dithering
except ImportError:
    pngdec = None

sd_spi = machine.SPI(
    0,
    sck=machine.Pin(18, machine.Pin.OUT),
    mosi=machine.Pin(19, machine.Pin.OUT),
    miso=machine.Pin(16, machine.Pin.OUT),
)
os.mount(sdcard.SDCard(sd_spi, machine.Pin(22)), "/sd")

graphics = PicoGraphics(DISPLAY)
jpeg = jpegdec.JPEG(graphics)
png = pngdec.PNG(graphics) if pngdec else None
gc.collect()
