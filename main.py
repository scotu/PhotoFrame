import gc
import machine
import sdcard
import os
import time
import uos
import network
from microdot import Microdot, send_file, Request, redirect
from network import WLAN
from inky_helper import network_connect, led_warn
from WIFI_CONFIG import SSID, PSK, COUNTRY
import jpegdec
from picographics import PicoGraphics, DISPLAY_INKY_FRAME_7 as DISPLAY  # 7.3"

try:
    import pngdec  # in Pimoroni firmware since mid-2023; lets the browser do the dithering
except ImportError:
    pngdec = None


app = Microdot()
Request.max_content_length = 1024 * 1024  # 1MB (change as needed)


PICS_DIR = "/sd/pics"
PHOTO_PATHS = (PICS_DIR + "/photo.png", PICS_DIR + "/photo.jpg")


def display_image(filename):
    graphics.set_pen(1)
    graphics.clear()

    if filename.endswith(".png"):
        # Already dithered to the panel palette by the upload page:
        # map each pixel to its palette colour without dithering again.
        png.open_file(filename)
        png.decode(0, 0, mode=pngdec.PNG_POSTERISE)
    else:
        jpeg.open_file(filename)
        jpeg.decode()

    graphics.update()
    gc.collect()


def current_photo():
    for path in PHOTO_PATHS:
        try:
            os.stat(path)
            return path
        except OSError:
            pass
    return None


@app.route("/")
async def index(request):
    path = f"/html/index.html"
    return send_file(path)


@app.route("/eink.js")
async def eink_js(request):
    return send_file("/html/eink.js")


@app.route("/info")
async def info(request):
    return {"png": pngdec is not None}


@app.route("/photo")
async def photo(request):
    path = current_photo()
    if path is None:
        return "No photo yet", 404
    return send_file(path, max_age=0)


@app.route("/static/<path:path>")
async def static(request, path):
    if ".." in path:
        # directory traversal is not allowed
        return "Not found", 404
    return send_file("/sd/pics/" + path)


@app.post("/upload")
async def upload(request):
    print("=== Starting file upload ===")

    # Get the Content-Type header to extract boundary
    content_type = request.headers.get("Content-Type", "")
    if not content_type.startswith("multipart/form-data"):
        return "Invalid content type", 400

    # Extract boundary from Content-Type header
    try:
        boundary = content_type.split("boundary=")[1].encode()
    except:
        return "Could not find form boundary", 400

    print(f"Form boundary: {boundary}")

    # ensure the pics directory exists
    try:
        os.mkdir(PICS_DIR)
        print("Created pics directory")
    except OSError:
        print("Pics directory already exists")

    temp_path = PICS_DIR + "/upload.tmp"

    try:
        # Write to a temporary file first
        print(f"Writing to temporary file: {temp_path}")
        total_written = 0
        with open(temp_path, "wb") as f:
            # Skip until we find the file part boundary
            while True:
                line = await request.stream.readline()
                if not line:
                    return "Could not find file data", 400
                if boundary in line:
                    break
            gc.collect()

            # Skip headers until we find blank line
            while True:
                line = await request.stream.readline()
                if not line or line.strip() == b"":
                    break
            gc.collect()

            # Now we're at the file content
            buffer = b""  # Buffer to handle boundary split across chunks
            while True:
                chunk = await request.stream.read(1024)  # Read 1KB at a time
                if not chunk:
                    break

                # Add chunk to our buffer
                buffer += chunk

                # Look for boundary in combined buffer
                boundary_pos = buffer.find(boundary)
                if boundary_pos != -1:
                    # Write only up to the boundary, excluding \r\n--
                    if (
                        boundary_pos >= 4
                    ):  # Make sure we have enough bytes before boundary
                        bytes_written = f.write(buffer[: boundary_pos - 4])
                        total_written += bytes_written
                    break
                else:
                    # Write everything except the last boundary-length bytes
                    # (in case the boundary is split across chunks)
                    safe_length = max(
                        0, len(buffer) - len(boundary) - 4
                    )  # -4 for potential \r\n--
                    if safe_length > 0:
                        bytes_written = f.write(buffer[:safe_length])
                        total_written += bytes_written
                        # Keep the remainder in our buffer
                        buffer = buffer[safe_length:]

                if total_written % 10240 == 0:  # Log every 10KB
                    print(f"Progress: {total_written} bytes written")

            f.flush()

            gc.collect()
            
            print(f"Completed writing {total_written} bytes")

        with open(temp_path, "rb") as f:
            is_png = f.read(8) == b"\x89PNG\r\n\x1a\n"
        if is_png and pngdec is None:
            raise ValueError("this firmware has no pngdec, upload a JPEG")
        final_path = PHOTO_PATHS[0] if is_png else PHOTO_PATHS[1]

        # If we got here without errors, the upload was successful
        print("Upload successful, replacing old file")
        # Now we can safely remove the old files and rename the new one
        for old_path in PHOTO_PATHS:
            try:
                os.remove(old_path)
                print("Removed old file", old_path)
            except OSError:
                pass

        os.rename(temp_path, final_path)
        print("Renamed temporary file to final file")

        # Verify the final file
        final_size = os.stat(final_path)[6]  # Get file size
        print(f"Final file size: {final_size} bytes")

        gc.collect()  # Clean up memory
        print("=== Upload completed successfully ===")
        
        display_image(final_path)

        return redirect("/")

    except Exception as e:
        print(f"Error during upload: {str(e)}")
        # Clean up the temporary file if something went wrong
        try:
            os.remove(temp_path)
            print("Cleaned up temporary file after error")
        except OSError:
            print("No temporary file to clean up")
        gc.collect()
        return "Upload failed: " + str(e), 500


def connect_wifi(attempts=5):
    network.country(COUNTRY)  # unlocks the right Wi-Fi channels, e.g. 12-13 in Europe
    wlan = WLAN(network.STA_IF)
    for attempt in range(1, attempts + 1):
        # gives up after 10 seconds, or as soon as the link fails
        network_connect(SSID, PSK)
        for _ in range(10):
            if wlan.isconnected() or wlan.status() < 0:
                break
            time.sleep(1)
        if wlan.isconnected():
            led_warn.off()  # a failed attempt switched it on
            return
        print("Wi-Fi attempt", attempt, "failed, status", wlan.status())
        wlan.disconnect()
        time.sleep(2)


connect_wifi()

print(WLAN().ifconfig())


# prep to save to sdcard
sd_spi = machine.SPI(
    0,
    sck=machine.Pin(18, machine.Pin.OUT),
    mosi=machine.Pin(19, machine.Pin.OUT),
    miso=machine.Pin(16, machine.Pin.OUT),
)
sd = sdcard.SDCard(sd_spi, machine.Pin(22))
uos.mount(sd, "/sd")
gc.collect()

# Created once and reused for every upload: the PNG decoder alone needs a single
# ~48KB block, which a fragmented heap can't provide later (recreating it per
# upload ran out of memory on the second upload). Created after the SD card is
# mounted because they share SPI0: the other way round, decoding is ~4x slower.
graphics = PicoGraphics(DISPLAY)
jpeg = jpegdec.JPEG(graphics)
png = pngdec.PNG(graphics) if pngdec else None
gc.collect()

# Diagnostic information for SD card
# print("=== SD Card Diagnostic Info ===")
# try:
#     stats = os.statvfs("/sd")
#     block_size = stats[0]
#     total_blocks = stats[2]
#     free_blocks = stats[3]

#     total_size = block_size * total_blocks
#     free_size = block_size * free_blocks

#     print(f"Total SD card space: {total_size / 1024 / 1024:.2f} MB")
#     print(f"Free SD card space: {free_size / 1024 / 1024:.2f} MB")

#     # Check if we can list the root directory
#     print("\nSD Card root directory contents:")
#     print(os.listdir("/sd"))

#     # Check if pics directory exists and is accessible
#     try:
#         print("\nPics directory contents:")
#         print(os.listdir("/sd/pics"))
#     except OSError as e:
#         print("Pics directory not found or not accessible:", str(e))

# except OSError as e:
#     print("Error accessing SD card:", str(e))
# print("============================")

app.run()
