from hardware import graphics, jpeg, png, pngdec  # first: it needs the most memory
import asyncio
import gc
import machine
import os
import time
from microdot import Microdot, send_file, Request, redirect
import inky_frame
import qrcode
from gallery import Gallery
import mdns
import wifi


app = Microdot()
Request.max_content_length = 1024 * 1024  # 1MB (change as needed)

HOSTNAME = "photoframe"  # http://photoframe.local
PORT = 80

PICS_DIR = "/sd/pics"
# where the only photo was before there was a gallery
OLD_PHOTO_PATHS = (PICS_DIR + "/photo.png", PICS_DIR + "/photo.jpg")


# ----------------------------------------------------------------------
# Screen


class Screen:
    """Decides what to draw, and draws it in the background.

    A redraw takes about 40 seconds, and nothing else runs meanwhile: the web server
    doesn't answer and buttons aren't read. So requests only note what they want on
    screen, and the latest one wins.
    """

    def __init__(self):
        self.showing_qr = False
        self.changed_at = time.time()
        self._wanted = asyncio.Event()

    def show(self, name):
        self.showing_qr = False
        self._select(name)
        self._wanted.set()

    def step(self, offset):
        if photos.names:
            self.show(photos.step(offset))

    def toggle_qr(self):
        self.showing_qr = not self.showing_qr
        self._wanted.set()

    def _select(self, name):
        if name != photos.current:
            photos.current = name
            photos.save()

    async def run(self):
        while True:
            await self._wanted.wait()
            await asyncio.sleep(1)  # let pending web responses go out first
            self._wanted.clear()
            try:
                if not self.showing_qr:
                    draw_photo(photos.current)
                elif wifi.setup_mode:
                    draw_setup()
                else:
                    draw_qr()
                wifi.note_setup_on_screen(self.showing_qr and wifi.setup_mode)
            except Exception as e:
                print("Could not draw:", e)
            for button, _ in BUTTONS:
                button.led_off()
            self.changed_at = time.time()
            gc.collect()


def draw_photo(name):
    graphics.set_pen(inky_frame.WHITE)
    graphics.clear()

    if name is None:
        pass  # no photos left: a blank screen
    elif name.endswith(".png"):
        # Already dithered to the panel palette by the upload page:
        # map each pixel to its palette colour without dithering again.
        png.open_file(photos.path(name))
        png.decode(0, 0, mode=pngdec.PNG_POSTERISE)
    else:
        jpeg.open_file(photos.path(name))
        jpeg.decode()

    graphics.update()


def draw_code(text, center, top, size):
    code = qrcode.QRCode()
    code.set_text(text)
    modules = code.get_size()[0]
    module = size // modules
    left = center - modules * module // 2
    for x in range(modules):
        for y in range(modules):
            if code.get_module(x, y):
                graphics.rectangle(left + x * module, top + y * module, module, module)


def draw_centered(text, y, scale, center=None):
    if center is None:
        center = graphics.get_bounds()[0] // 2
    width = graphics.measure_text(text, scale)
    graphics.text(text, center - width // 2, y, scale=scale)


def blank_page():
    graphics.set_pen(inky_frame.WHITE)
    graphics.clear()
    graphics.set_pen(inky_frame.BLACK)
    graphics.set_font("bitmap8")


def draw_qr():
    blank_page()
    # The QR code has the IP address, which works on every phone and network;
    # the name is for people to type and remember.
    draw_code(web_address(wifi.ip()), graphics.get_bounds()[0] // 2, 40, 300)
    draw_centered("Scan to add photos", 366, 4)
    draw_centered(web_address(HOSTNAME + ".local"), 412, 3)
    draw_centered("Buttons: C hides this, D changes Wi-Fi", 450, 2)
    graphics.update()


def draw_setup():
    blank_page()
    draw_centered("Connect me to your Wi-Fi", 28, 4)
    left, right = 210, 590
    draw_code(wifi.join_code(), left, 130, 220)
    draw_centered("1. Join the frame's own Wi-Fi", 92, 2, left)
    draw_centered("Network: " + wifi.SETUP_SSID, 372, 2, left)
    draw_centered("Password: " + wifi.setup_password(), 398, 2, left)
    draw_code(web_address(wifi.SETUP_IP), right, 130, 220)
    draw_centered("2. If no page opens, scan this", 92, 2, right)
    draw_centered(web_address(wifi.SETUP_IP), 372, 2, right)
    draw_centered("Buttons: C shows or hides this, D tries to get back online", 446, 2)
    graphics.update()


def web_address(host):
    return "http://" + host + ("" if PORT == 80 else ":" + str(PORT))


def on_usb_power():
    return machine.Pin("WL_GPIO2", machine.Pin.IN).value() == 1


async def cycle_photos():
    while True:
        await asyncio.sleep(5)
        if (
            photos.interval
            and len(photos.names) > 1
            and not screen.showing_qr
            and time.time() - screen.changed_at >= photos.interval * 60
            and on_usb_power()
        ):
            screen.step(1)
            screen.changed_at = time.time()


# ----------------------------------------------------------------------
# Buttons


async def watch_buttons():
    was_pressed = [False] * len(BUTTONS)
    while True:
        for i, (button, action) in enumerate(BUTTONS):
            # also true, once, for the button that woke the frame up
            pressed = button.raw()
            if pressed and not was_pressed[i]:
                button.led_on()  # until the screen is redrawn
                action()
            was_pressed[i] = pressed
        await asyncio.sleep_ms(50)


def toggle_wifi_setup():
    if not wifi.setup_mode:
        wifi.force_setup()
    asyncio.create_task(wifi.restart())


# ----------------------------------------------------------------------
# Web server


@app.route("/")
async def index(request):
    return send_file("/html/wifi.html" if wifi.setup_mode else "/html/index.html")


@app.route("/eink.js")
async def eink_js(request):
    return send_file("/html/eink.js")


@app.route("/info")
async def info(request):
    return {"png": pngdec is not None}


@app.errorhandler(404)
async def not_found(request):
    if wifi.setup_mode:
        # phones check for a page like this when joining a network, and open it
        return redirect(web_address(wifi.SETUP_IP) + "/")
    return "Not found", 404


@app.route("/wifi")
async def wifi_state(request):
    if "scan" in request.args:
        wifi.scan()
    return wifi.describe()


@app.post("/wifi")
async def choose_wifi(request):
    body = request.json or {}
    name, password = body.get("name"), body.get("password")
    if not isinstance(name, str) or not 1 <= len(name.encode()) <= 32:
        return "The network name must be 1 to 32 characters long", 400
    if not isinstance(password, str) or not (password == "" or 8 <= len(password.encode()) <= 63):
        return "The password must be 8 to 63 characters long, or empty for an open network", 400
    wifi.choose(name, password)
    asyncio.create_task(wifi.restart())
    return {"ok": True}


@app.delete("/wifi")
async def forget_wifi(request):
    wifi.forget_all()
    asyncio.create_task(wifi.restart())
    return {"ok": True}


@app.route("/wifi-setup")
async def wifi_page(request):
    return send_file("/html/wifi.html")


def gallery_state():
    return {
        "photos": photos.names,
        "current": photos.current,
        "interval": photos.interval,
        "usb": on_usb_power(),
    }


@app.route("/photos")
async def list_photos(request):
    return gallery_state()


@app.route("/photos/<name>")
async def photo(request, name):
    if name not in photos.names:
        return "No such photo", 404
    return send_file(photos.path(name), max_age=31536000)


@app.post("/photos/<name>/show")
async def show_photo(request, name):
    if name not in photos.names:
        return "No such photo", 404
    screen.show(name)
    return gallery_state()


@app.delete("/photos/<name>")
async def delete_photo(request, name):
    if name not in photos.names:
        return "No such photo", 404
    was_current = name == photos.current
    photos.remove(name)
    if was_current:
        screen.show(photos.current)
    return gallery_state()


@app.post("/settings")
async def settings(request):
    interval = (request.json or {}).get("interval")
    if not isinstance(interval, int) or not 0 <= interval <= 7 * 24 * 60:
        return "The interval must be a whole number of minutes, up to a week", 400
    photos.interval = interval
    photos.save()
    return gallery_state()


async def receive_file(stream, boundary, path):
    """Save the first file of a multipart body to `path`."""
    # Skip the first boundary and the file's headers, up to a blank line
    while True:
        line = await stream.readline()
        if not line:
            raise ValueError("no file in the request")
        if not line.strip():
            break

    end = b"\r\n--" + boundary
    buffer = b""
    with open(path, "wb") as f:
        while True:
            chunk = await stream.read(1024)
            if not chunk:
                raise ValueError("the connection dropped before the end of the file")
            buffer += chunk
            position = buffer.find(end)
            if position != -1:
                f.write(buffer[:position])
                return
            # The boundary may be split across chunks: hold back what could be its start
            safe = len(buffer) - len(end)
            if safe > 0:
                f.write(buffer[:safe])
                buffer = buffer[safe:]


@app.post("/upload")
async def upload(request):
    """Add a photo. With ?show=0, leave the screen as it is."""
    content_type = request.headers.get("Content-Type", "")
    if not content_type.startswith("multipart/form-data"):
        return "Invalid content type", 400
    if "boundary=" not in content_type:
        return "Could not find form boundary", 400
    boundary = content_type.split("boundary=")[1].encode()

    temp_path = PICS_DIR + "/upload.tmp"
    async with upload_lock:
        gc.collect()
        try:
            await receive_file(request.stream, boundary, temp_path)

            with open(temp_path, "rb") as f:
                start = f.read(8)
            if start == b"\x89PNG\r\n\x1a\n":
                if pngdec is None:
                    raise ValueError("this firmware has no pngdec, upload a JPEG")
                extension = "png"
            elif start[:3] == b"\xff\xd8\xff":
                extension = "jpg"
            else:
                raise ValueError("not a PNG or JPEG")

            name = photos.add(temp_path, extension)
        except Exception as e:
            print("Upload failed:", e)
            try:
                os.remove(temp_path)
            except OSError:
                pass
            return "Upload failed: " + str(e), 500
        finally:
            gc.collect()

    if request.args.get("show") != "0":
        screen.show(name)
    if "json" in request.args:
        return gallery_state()
    return redirect("/")


# ----------------------------------------------------------------------
# Startup


def adopt_old_photo():
    for path in OLD_PHOTO_PATHS:
        try:
            os.stat(path)
        except OSError:
            continue
        photos.add(path, path.split(".")[-1])


async def answer_mdns():
    try:
        await mdns.Responder(HOSTNAME, wifi.ip()).run()
    except Exception as e:  # the web server works without it
        print("No mDNS:", e)


async def main():
    asyncio.create_task(screen.run())
    asyncio.create_task(watch_buttons())
    asyncio.create_task(cycle_photos())
    if wifi.setup_mode:
        asyncio.create_task(wifi.answer_dns())
        asyncio.create_task(wifi.leave_setup())
    else:
        asyncio.create_task(answer_mdns())
    # Offline, photos are shown as usual, and button C shows how to set up Wi-Fi
    show_setup = wifi.setup_mode and (wifi.setup_wanted or not photos.names)
    if show_setup and wifi.setup_on_screen():
        screen.showing_qr = True  # from before a restart: no need to redraw it
    elif show_setup:
        screen.toggle_qr()
    elif wifi.setup_on_screen():
        screen.show(photos.current)
    await app.start_server(port=PORT)


wifi.start(HOSTNAME)
print("Wi-Fi setup" if wifi.setup_mode else "Online", wifi.ip())


try:
    os.mkdir(PICS_DIR)
except OSError:
    pass  # already there
photos = Gallery(PICS_DIR + "/gallery")
adopt_old_photo()
screen = Screen()
upload_lock = asyncio.Lock()
BUTTONS = (
    (inky_frame.button_a, lambda: screen.step(-1)),
    (inky_frame.button_e, lambda: screen.step(1)),
    (inky_frame.button_c, screen.toggle_qr),
    (inky_frame.button_d, toggle_wifi_setup),
)

asyncio.run(main())
