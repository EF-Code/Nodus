"""Format-specific controls; see result notes on raw media vs container fidelity."""
import json
from prepare_corpus import ffmpeg,MEDIA

def run():
    p=MEDIA
    ffmpeg('-i',p/'Shorebirds-16k.wav','-c:a','flac',p/'Shorebirds.flac')
    ffmpeg('-i',p/'Shorebirds.flac','-f','s16le',p/'flac-decoded.pcm')
    ffmpeg('-i',p/'Shorebirds-16k.wav','-f','s16le',p/'wav-decoded.pcm')
    ffmpeg('-f','rawvideo','-pixel_format','yuv420p','-video_size','160x106','-framerate',8,'-i',p/'Coyote-160x106.yuv','-c:v','ffv1',p/'Coyote-ffv1.mkv')
    ffmpeg('-i',p/'Coyote-ffv1.mkv','-pix_fmt','yuv420p','-f','rawvideo',p/'ffv1-decoded.yuv')
    r={'flac':{'bytes':(p/'Shorebirds.flac').stat().st_size,'samples_match':(p/'flac-decoded.pcm').read_bytes()==(p/'wav-decoded.pcm').read_bytes(),'source_pcm_bytes':(p/'wav-decoded.pcm').stat().st_size,'note':'PCM equality, not bit-identical RIFF/WAV container'},'ffv1':{'bytes':(p/'Coyote-ffv1.mkv').stat().st_size,'raw_video_match':(p/'ffv1-decoded.yuv').read_bytes()==(p/'Coyote-160x106.yuv').read_bytes(),'source_raw_bytes':(p/'Coyote-160x106.yuv').stat().st_size,'note':'Exact raw YUV bytes; geometry and frame rate supplied externally to encoder'}}
    assert r['flac']['samples_match'] and r['ffv1']['raw_video_match']
    (p.parent/'media_codec_results.json').write_text(json.dumps(r,indent=2)+'\n')
if __name__=='__main__':run()
