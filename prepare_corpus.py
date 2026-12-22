"""Fetch only the public original media and derive raw audio/video fixtures."""
import hashlib
import subprocess
import urllib.request
from pathlib import Path

MEDIA=Path(__file__).parent/'media'
SOURCES={
    'Shorebirds.ogg':'https://upload.wikimedia.org/wikipedia/commons/9/91/Shorebirds.ogg',
    'Coyote_Timelapse.webm':'https://upload.wikimedia.org/wikipedia/commons/d/d8/Coyote_Timelapse.webm',
    'NLUS-Francis-v2.pdf':'https://zenodo.org/records/25516620/files/NLUS-Francis-v2.pdf?download=1',
}

def ffmpeg(*args):
    subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y',*map(str,args)],check=True)

def main():
    MEDIA.mkdir(exist_ok=True)
    for name,url in SOURCES.items():
        dest=MEDIA/name
        if not dest.exists():
            req=urllib.request.Request(url,headers={'User-Agent':'Nodus compression research benchmark'})
            with urllib.request.urlopen(req,timeout=60) as response:
                dest.write_bytes(response.read())
        print(name,dest.stat().st_size,hashlib.sha256(dest.read_bytes()).hexdigest())
    ffmpeg('-i',MEDIA/'Shorebirds.ogg','-ac',1,'-ar',16000,'-c:a','pcm_s16le',MEDIA/'Shorebirds-16k.wav')
    ffmpeg('-i',MEDIA/'Coyote_Timelapse.webm','-vf','scale=160:106','-r',8,'-t',3,'-pix_fmt','yuv420p','-f','rawvideo',MEDIA/'Coyote-160x106.yuv')

if __name__=='__main__':main()
