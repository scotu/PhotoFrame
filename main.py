import gc
import machine
import sdcard
import os
import uos
from microdot import Microdot, send_file, Request, redirect
from network import WLAN
from inky_helper import network_connect
from WIFI_CONFIG import SSID, PSK

app = Microdot()
Request.max_content_length = 1024 * 1024  # 1MB (change as needed)

print('s')

@app.route('/')
async def index(request):
    path = f'/html/index.html'
    return send_file(path)

# @app.route('/photo.jpg')
# async def photo(request):
#     path = f'/sd/pics/photo.jpg'
#     return send_file(path)


@app.route('/static/<path:path>')
async def static(request, path):
   if '..' in path:
       # directory traversal is not allowed
       return 'Not found', 404
   return send_file('/sd/pics/' + path)
    
@app.post('/upload')
async def upload(request):
    # obtain the filename and size from request headers
    # filename = request.headers['Content-Disposition'].split('filename=')[1].strip('"')
    size = int(request.headers['Content-Length'])

    # sanitize the filename
    # filename = filename.replace('/', '_')
    # ext = filename.split('.')[-1]

    # write the file to the files directory in 1K chunks
    try:
        os.mkdir('/sd/pics')
        print('created pics dir')
    except OSError:
        print('pics dir exists')
        os.remove('/sd/pics/photo.jpg')
        print('removed photo.jpg')
    with open('/sd/pics/photo.jpg', 'wb') as f:
        while size > 0:
            chunk = await request.stream.read(min(size, 1024))
            # if not chunk:
            #     break
            f.write(chunk)
            size -= len(chunk)

        # f.flush()

    print('Successfully saved file: ' )#+ filename)
    return redirect('/')


#a, b, c, d, e, f, g, h, i, l = uos.statvfs('/')
#tot_space = a*c
#free_space = b*d
#used_space = tot_space-free_space
#print("TOT (kbytes): "+str(tot_space/1024))
#print("FREE (kbytes): "+str(free_space/1024))
#print("USED (kbytes): "+str(used_space/1024))


network_connect(SSID, PSK)

print(WLAN().ifconfig())


# prep to save to sdcard
sd_spi = machine.SPI(0, sck=machine.Pin(18, machine.Pin.OUT), mosi=machine.Pin(19, machine.Pin.OUT), miso=machine.Pin(16, machine.Pin.OUT))
sd = sdcard.SDCard(sd_spi, machine.Pin(22))
uos.mount(sd, "/sd")
gc.collect()


app.run(debug=True)
