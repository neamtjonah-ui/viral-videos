import os, math, wave, subprocess, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import imageio_ffmpeg
from piper_tts import PiperVoice

SR = 22050
FPS = 24
W, H = 720, 1280
FF = imageio_ffmpeg.get_ffmpeg_exe()
FONT_DIR = "/home/appuser/.local/lib/python3.12/site-packages/matplotlib/mpl-data/fonts/ttf"
random.seed(7)
np.random.seed(7)

IMG = "/workspace/viral/images"
OUT = "/workspace/viral/out"
os.makedirs(OUT, exist_ok=True)

# ---------------- SFX synthesis ----------------
def _t(n): return np.arange(n) / SR

def whoosh(dur=0.55):
    n = int(dur * SR); noise = np.random.randn(n)
    e = np.sin(np.pi * _t(n) / dur) ** 2
    x = np.cumsum(noise); x -= np.linspace(0, x[-1], n)
    x = x / (np.abs(x).max() + 1e-9)
    return 0.8 * e * x

def pop():
    n = int(0.12 * SR); t = _t(n)
    f = 900 * np.exp(-t * 25)
    e = np.exp(-t * 35)
    return 0.9 * e * np.sin(2 * np.pi * f * t)

def ding(f0=1046.0):
    n = int(0.9 * SR); t = _t(n)
    e = np.exp(-t * 5)
    return 0.6 * e * (np.sin(2*np.pi*f0*t) + 0.5*np.sin(2*np.pi*f0*1.5*t))

def boom():
    n = int(0.9 * SR); t = _t(n)
    f = 90 * np.exp(-t * 6) + 35
    e = np.exp(-t * 5)
    th = np.random.randn(n) * np.exp(-t * 30) * 0.4
    return 0.95 * e * np.sin(2*np.pi*f*t) + th

def cash():
    a = ding(1318)[:int(0.15*SR)]
    b = ding(1760)
    out = np.zeros(len(b) + int(0.12*SR))
    out[:len(a)] += a * 0.7; out[int(0.1*SR):int(0.1*SR)+len(b)] += b
    return out * 0.8

def scratch():
    n = int(0.45 * SR); noise = np.random.randn(n)
    mod = (np.sin(2*np.pi*18*_t(n)) > 0.3).astype(float)
    e = np.exp(-_t(n)*4)
    x = noise * mod * e
    return 0.7 * x / (np.abs(x).max()+1e-9)

def applause(dur=1.6):
    n = int(dur*SR); out = np.zeros(n)
    for _ in range(120):
        s = random.randint(0, n-2000)
        clap = np.random.randn(1800) * np.exp(-_t(1800)*40)
        out[s:s+1800] += clap
    e = np.minimum(1, _t(n)*4) * np.minimum(1, (dur - _t(n))*2)
    return 0.55 * out / (np.abs(out).max()+1e-9) * e

def riser(dur=0.8):
    n = int(dur*SR); t = _t(n)
    f = 200 + 1200 * (t/dur)**2
    e = (t/dur)**1.5
    return 0.55 * e * np.sin(2*np.pi*np.cumsum(f)/SR)

def tada():
    notes = [523, 659, 784, 1046]; out = np.zeros(int(1.2*SR))
    for i, f in enumerate(notes):
        d = ding(f); s = int(i*0.12*SR)
        e = min(len(out), s+len(d))
        out[s:e] += d[:e-s] * (0.9 if i == 3 else 0.6)
    return out * 0.7

def buzzer():
    n = int(0.5*SR); t = _t(n)
    x = np.sign(np.sin(2*np.pi*140*t)) * np.exp(-t*3)
    return 0.5 * x

def switch():
    n = int(0.07*SR); t = _t(n)
    return 0.7 * np.random.randn(n) * np.exp(-t*120)

SFX = {k: v for k, v in list(globals().items()) if callable(v) and not k.startswith('_')}

# ---------------- Music synthesis ----------------
def note(f, dur, wave='tri', vol=1.0, att=0.01, dec=None):
    n = int(dur*SR); t = _t(n)
    if wave == 'tri':
        x = 2*np.abs(2*((f*t) % 1) - 1) - 1
    elif wave == 'saw':
        x = 2*((f*t) % 1) - 1
    elif wave == 'sq':
        x = np.sign(np.sin(2*np.pi*f*t))
    else:
        x = np.sin(2*np.pi*f*t)
    e = np.minimum(1, t/max(att, 1e-4))
    if dec: e *= np.exp(-t*dec)
    else: e *= np.minimum(1, (dur-t)/max(dur*0.3, 1e-4))
    return vol * e * x

def kick(vol=1.0):
    n = int(0.3*SR); t = _t(n)
    f = 130*np.exp(-t*18) + 40
    return vol * np.exp(-t*10) * np.sin(2*np.pi*np.cumsum(f)/SR)

def hat(vol=0.5):
    n = int(0.05*SR)
    return vol * np.random.randn(n) * np.exp(-_t(n)*90)

def snare(vol=0.6):
    n = int(0.16*SR); t = _t(n)
    x = np.random.randn(n)*np.exp(-t*22) + 0.4*np.sin(2*np.pi*190*t)*np.exp(-t*25)
    return vol * x

NAMES = {'C':0,'C#':1,'D':2,'D#':3,'E':4,'F':5,'F#':6,'G':7,'G#':8,'A':9,'A#':10,'B':11}
def nf(name):  # A4 = 440
    octv = int(name[-1]); semi = NAMES[name[:-1]]
    return 440 * 2 ** ((semi - 9) / 12 + (octv - 4))

def add(buf, start, sig):
    s = int(start*SR)
    e = min(len(buf), s+len(sig))
    if s < len(buf): buf[s:e] += sig[:e-s]

def make_music(style, dur):
    buf = np.zeros(int(dur*SR) + SR)
    rng = random.Random(hash(style) % 999)
    if style == 'wonder':
        prog = [['A2','C4','E4','A4'], ['F2','A3','C4','F4'], ['C3','E4','G4','C5'], ['G2','B3','D4','G4']]
        bt = 60/100
        bar = 0
        t = 0.0
        while t < dur:
            ch = prog[bar % 4]
            for nn in ch: add(buf, t, note(nf(nn), bt*4, 'sine', 0.05, 0.5))
            for k in range(8):
                nn = ch[1 + k % 3] + ('4' if k % 2 else '5')
                nn = ch[1 + k % 3][:-1] + ('5' if k % 2 else '4')
                add(buf, t + k*bt/2, note(nf(nn), 0.22, 'tri', 0.05, 0.005, dec=8))
            if bar % 2 == 0: add(buf, t, kick(0.25))
            t += bt*4; bar += 1
    elif style == 'jazz':
        bpm = 118; bt = 60/bpm
        prog = [['D2','F3','A3','C4'], ['G2','B3','D4','F4'], ['C2','E3','G3','B3'], ['A2','C4','E4','G4']]
        t = 0.0; bar = 0
        while t < dur:
            ch = prog[bar % 4]
            walk = [ch[0], ch[1], ch[2], ch[1]]
            for i in range(4):
                add(buf, t + i*bt, note(nf(walk[i]), bt*0.9, 'saw', 0.10, 0.005))
                add(buf, t + (i + 0.66)*bt, hat(0.10))
                if i % 2 == 1: add(buf, t + i*bt, snare(0.06))
            t += bt*4; bar += 1
    elif style == 'trap':
        bpm = 140; bt = 60/bpm
        root = 55.0
        t = 0.0; bar = 0
        patt = [1, 0, 0, 0.6, 0, 0, 1, 0]
        while t < dur:
            for i, p in enumerate(patt):
                if p: add(buf, t + i*bt/2, kick(0.5*p))
            for i in range(16):
                add(buf, t + i*bt/4, hat(0.09 if i % 4 else 0.13))
            f = root * (2 if bar % 4 == 3 else 1)
            add(buf, t, note(f, bt*2, 'sine', 0.16, 0.005, dec=2))
            add(buf, t + bt*2, note(f*1.0, bt*2, 'sine', 0.14, 0.005, dec=2))
            t += bt*4; bar += 1
    elif style == 'meme':
        bpm = 128; bt = 60/bpm
        arp = ['C4','E4','G4','C5','G4','E4']
        t = 0.0; bar = 0
        while t < dur:
            for i in range(4): add(buf, t + i*bt, kick(0.4))
            for i in range(12):
                nn = arp[i % len(arp)]
                if bar % 2: nn = {'C4':'A3','E4':'C4','G4':'E4','C5':'G4'}[nn]
                add(buf, t + i*bt/3, note(nf(nn), 0.16, 'sq', 0.05, 0.004, dec=9))
            for i in range(4): add(buf, t + (i+0.5)*bt, hat(0.09))
            t += bt*4; bar += 1
    elif style == 'epic':
        t = 0.0; bt = 2.0
        while t < dur:
            add(buf, t, note(nf('A2'), bt*2, 'sine', 0.10, 0.4))
            add(buf, t, note(nf('E3'), bt*2, 'sine', 0.07, 0.4))
            add(buf, t, note(nf('A3'), bt*1.9, 'sine', 0.045, 0.6))
            add(buf, t, boom() * 0.5)
            t += bt
    elif style == 'chase':
        bpm = 160; bt = 60/bpm
        arp = ['A3','C4','E4','A4','E4','C4']
        t = 0.0; bar = 0
        while t < dur:
            for i in range(16):
                nn = arp[i % len(arp)]
                add(buf, t + i*bt/4, note(nf(nn), 0.12, 'saw', 0.055, 0.003, dec=12))
            for i in range(4): add(buf, t + i*bt, kick(0.35))
            for i in range(8): add(buf, t + i*bt/2, hat(0.08))
            t += bt*4; bar += 1
    elif style == 'asmr':
        prog = [['C3','E4','G4'], ['A2','C4','E4'], ['F2','A3','C4'], ['G2','B3','D4']]
        t = 0.0; bar = 0
        while t < dur:
            for nn in prog[bar % 4]:
                add(buf, t, note(nf(nn), 3.6, 'sine', 0.05, 1.2))
            t += 3.5; bar += 1
    elif style == 'lofi':
        bpm = 82; bt = 60/bpm
        prog = [['F2','A3','C4','E4'], ['D2','F3','A3','D4']]
        t = 0.0; bar = 0
        while t < dur:
            ch = prog[bar % 2]
            for nn in ch: add(buf, t, note(nf(nn), bt*3.6, 'sine', 0.055, 0.3))
            add(buf, t, kick(0.3)); add(buf, t + bt*2, snare(0.14))
            add(buf, t + bt*1.5, kick(0.22))
            for i in range(8): add(buf, t + i*bt/2, hat(0.05))
            t += bt*4; bar += 1
    return buf[:int(dur*SR)]

def load_music(path, dur, voice_events):
    raw = subprocess.run([FF, '-v', 'error', '-i', path, '-f', 's16le', '-acodec', 'pcm_s16le',
                          '-ac', '1', '-ar', str(SR), '-'], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    need = int((dur + 1) * SR)
    if len(x) < need: x = np.tile(x, need // len(x) + 1)
    off = SR * 4  # skip intro silence
    seg = x[off:off + int(dur * SR)].copy()
    fade = int(1.2 * SR)
    seg[-fade:] *= np.linspace(1, 0, fade)
    # duck under voice
    mask = np.zeros(len(seg))
    for s, v in voice_events:
        a, b = int(s * SR), min(len(seg), int((s + len(v) / SR) * SR))
        if a < len(seg): mask[a:b] = 1.0
    k = np.ones(2205) / 2205  # 100ms smoothing
    mask = np.convolve(mask, k, 'same')
    return seg * (0.62 - 0.42 * mask)

def find_beats(mix):
    n = 1024
    env = np.abs(mix[:len(mix)//n*n].reshape(-1, n)).mean(1)
    d = np.diff(env, prepend=env[0])
    thr = np.maximum(0.02, 2.0 * d.std())
    peaks = []
    last = -1.0
    for i in range(1, len(d) - 1):
        if d[i] > thr and d[i] >= d[i-1] and d[i] >= d[i+1]:
            t = i * n / SR
            if t - last > 0.30: peaks.append(t); last = t
    return peaks


# ---------------- living-photo FX ----------------
FXMAP = {
 'v01_s1':'bubbles','v01_s2':'dust','v01_s3':'dust','v01_s4':'dust',
 'v02_s1':'sparkle','v02_s2':'sparkle','v02_s3':'rain',
 'v03_s1':'dust','v03_s2':'confetti','v03_s3':'confetti',
 'v04_s1':'dust','v04_s2':'confetti','v04_s3':'dust',
 'v05_s1':'bubbles','v05_s2':'dust','v05_s3':'steam',
 'v06_s1':'bubbles','v06_s2':'sparkle','v06_s3':'rain',
 'v07_s1':'dust','v07_s2':'dust','v07_s3':'dust',
 'v08_s1':'sparkle','v08_s2':'sparkle','v08_s3':'bubbles',
 'v09_s1':'sparkle','v09_s2':'sparkle','v09_s3':'confetti',
 'v10_s1':'dust','v10_s2':'sparkle','v10_s3':'confetti',
}
CONF_COLS = [(255,90,90),(90,200,255),(255,220,90),(120,255,140),(255,140,240)]

def particle_overlay(fx, t, seed):
    ov = Image.new('RGBA', (W, H), (0,0,0,0))
    dr = ImageDraw.Draw(ov)
    rng = random.Random(seed)
    n = {'bubbles':45,'dust':35,'rain':80,'steam':12,'confetti':55,'sparkle':40}.get(fx, 30)
    for k in range(n):
        rx, ry = rng.random(), rng.random()
        sz = 3 + rng.random()*5; spd = 0.35 + rng.random()*0.75
        ph = rng.random()*6.28
        if fx == 'bubbles':
            y = (ry*H - t*60*spd) % (H+40) - 20
            x = rx*W + 14*math.sin(2*math.pi*(t*0.5*spd + ph))
            a = int(90 + 60*math.sin(3*t + ph))
            if a > 8:
                dr.ellipse([x-sz, y-sz, x+sz, y+sz], outline=(205,232,255,a), width=2)
                dr.ellipse([x-sz*0.4-2, y-sz*0.4-2, x-sz*0.4+2, y-sz*0.4+2], fill=(255,255,255,a))
        elif fx == 'dust':
            y = (ry*H + t*12*spd) % H
            x = (rx*W + t*8*spd) % W
            a = int(40 + 35*math.sin(2.5*t + ph))
            if a > 8: dr.ellipse([x-1, y-1, x+1+sz*0.3, y+1+sz*0.3], fill=(255,245,220,a))
        elif fx == 'rain':
            ln = 18 + 18*spd
            y = (ry*H + t*900*spd) % (H+60) - 30
            x = (rx*W + t*180*spd) % W
            dr.line([x, y, x-6, y+ln], fill=(190,215,255,110), width=2)
        elif fx == 'steam':
            y = (ry*H - t*40*spd) % (H+80) - 40
            x = rx*W + 22*math.sin(2*math.pi*(t*0.25*spd + ph))
            r = sz*4 + 6*math.sin(t + ph)
            a = int(26 + 14*math.sin(1.5*t + ph))
            if a > 8: dr.ellipse([x-r, y-r, x+r, y+r], fill=(255,255,255,a))
        elif fx == 'confetti':
            y = (ry*H + t*130*spd) % (H+30) - 15
            x = rx*W + 26*math.sin(2*math.pi*(t*0.6*spd + ph))
            c = CONF_COLS[int(ph*5/6.28) % 5]
            dr.rectangle([x-sz/2, y-sz/2, x+sz/2, y+sz/2], fill=c+(235,))
        elif fx == 'sparkle':
            y, x = ry*H, rx*W
            a = int(max(0, 200*math.sin(3*t + ph)))
            if a > 10:
                r2 = sz*0.9
                dr.line([x-r2, y, x+r2, y], fill=(255,255,230,a), width=2)
                dr.line([x, y-r2, x, y+r2], fill=(255,255,230,a), width=2)
    return ov

def warp_frame(arr, dx, dy):
    Hh, Ww = arr.shape[:2]
    yy, xx = np.mgrid[0:Hh, 0:Ww].astype(np.float32)
    sy = np.clip(yy + dy, 0, Hh - 1.001); sx = np.clip(xx + dx, 0, Ww - 1.001)
    y0 = sy.astype(np.int32); x0 = sx.astype(np.int32)
    y1 = y0 + 1; x1 = x0 + 1
    y1[y1 >= Hh] = Hh - 1; x1[x1 >= Ww] = Ww - 1
    fy = (sy - y0)[..., None]; fx = (sx - x0)[..., None]
    p00 = arr[y0, x0]; p01 = arr[y0, x1]; p10 = arr[y1, x0]; p11 = arr[y1, x1]
    out = p00*(1-fy)*(1-fx) + p01*(1-fy)*fx + p10*fy*(1-fx) + p11*fy*fx
    return out.astype(np.uint8)

class WarpField:
    def __init__(self, seed, amp_lo=2.0, amp_hi=5.0):
        rng = random.Random(seed)
        self.gw, self.gh = 7, 13
        self.phx = np.array([[rng.random()*6.28 for _ in range(self.gw)] for _ in range(self.gh)], np.float32)
        self.spx = np.array([[0.35 + rng.random()*0.5 for _ in range(self.gw)] for _ in range(self.gh)], np.float32)
        self.amp = amp_lo + rng.random()*(amp_hi-amp_lo)
    def disp(self, t):
        gx = self.amp * np.sin(2*np.pi*(t*self.spx + self.phx))
        gy = self.amp * 0.8 * np.cos(2*np.pi*(t*self.spx*0.9 + self.phx*1.3))
        gx = np.asarray(Image.fromarray(((gx+8)/16*255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32)/255*16 - 8
        gy = np.asarray(Image.fromarray(((gy+8)/16*255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32)/255*16 - 8
        return gx, gy

# ---------------- TTS ----------------
VOICES = {
    'amy': PiperVoice.load('/workspace/viral/voices/en_US-amy-medium.onnx'),
    'alan': PiperVoice.load('/workspace/viral/voices/en_GB-alan-medium.onnx'),
}

def tts(text, voice='amy', speed=1.0):
    from piper_tts.config import SynthesisConfig
    v = VOICES[voice]
    chunks = list(v.synthesize(text, SynthesisConfig(length_scale=1.0/speed)))
    audio = np.concatenate([np.frombuffer(c.audio_int16_bytes, dtype=np.int16).astype(np.float32)/32768 for c in chunks])
    return audio

# ---------------- Specs ----------------
V = lambda img, cap, line, sfx: dict(img=img, cap=cap, line=line, sfx=sfx)
SPECS = [
 dict(id='01_evolution_office', title='EVOLUTION OF THE OFFICE WORKER', voice='alan', music='wonder', accent=(255,214,64),
  scenes=[
   V('v01_s1.jpg', '530 MILLION YEARS AGO', "530 million years ago, this fish had one dream.", [('riser',0)]),
   V('v01_s2.jpg', '200 MILLION YEARS AGO', "To crawl onto land, discover fire, and invent... meetings.", [('pop',0)]),
   V('v01_s3.jpg', 'TODAY', "He made it. Same blank stare. Still no promotion.", [('switch',0)]),
   V('v01_s4.jpg', 'YOU, NEXT MONDAY', "Evolution isn't over. It's just... on mute.", [('buzzer',0),('tada',0.8)]),
  ]),
 dict(id='02_porch_cats', title='THE PORCH CATS', voice='alan', music='jazz', accent=(255,170,60),
  scenes=[
   V('v02_s1.jpg', 'LIVE EVERY FRIDAY', "The Porch Cats played every Friday night. Sax. Bass. Drums. Purr-fection.", [('applause',0.4)]),
   V('v02_s2.jpg', 'THEN KEVIN SHOWED UP', "Then Kevin showed up. One kazoo. Zero talent. Sold out show.", [('pop',0),('applause',1.4)]),
   V('v02_s3.jpg', 'THE TOUR IS CANCELLED', "Now they play weddings. Dog weddings.", [('scratch',0)]),
  ]),
 dict(id='03_aura_grandma', title='AURA FARMING CHAMPIONSHIP', voice='amy', music='trap', accent=(160,90,255),
  scenes=[
   V('v03_s1.jpg', 'THE CHALLENGER', "The kid mastered the pose. The crowd went wild. Aura level: legendary.", [('boom',0)]),
   V('v03_s2.jpg', 'THEN GRANDMA BOARDED', "Then his grandma stepped onto the boat. Aura level: multiverse.", [('boom',0)]),
   V('v03_s3.jpg', 'FINAL SCORE', "Grandma wins. She has been farming aura since 1962.", [('cash',0)]),
  ]),
 dict(id='04_group7', title='YOU ARE IN GROUP 7', voice='amy', music='meme', accent=(80,220,120),
  scenes=[
   V('v04_s1.jpg', 'WAIT FOR YOUR GROUP', "If you're watching this... congratulations. You are in Group 7.", [('riser',0)]),
   V('v04_s2.jpg', 'GROUP 7 BENEFITS', "Group 7 gets cake, vibes, and unlimited validation.", [('pop',0),('tada',0.6)]),
   V('v04_s3.jpg', 'GROUP 8, MEANWHILE', "Group 8 pays taxes. Nobody knows what the other groups do. Nobody asks.", [('buzzer',0),('scratch',1.2)]),
  ]),
 dict(id='05_evolution_pizza', title='EVOLUTION OF PIZZA', voice='alan', music='wonder', accent=(255,120,80),
  scenes=[
   V('v05_s1.jpg', '530 MILLION BC', "Pizza began as a single cell. With pepperoni. Trust the science.", [('whoosh',0)]),
   V('v05_s2.jpg', '1280 AD', "Medieval peasants added sauce. The Dark Ages ended instantly.", [('pop',0)]),
   V('v05_s3.jpg', 'TODAY', "And now... perfection. Until someone says pineapple.", [('ding',0),('buzzer',1.1),('applause',1.7)]),
  ]),
 dict(id='06_duckling_movie', title='PUDDLE: THE MOVIE', voice='alan', music='epic', accent=(120,200,255),
  scenes=[
   V('v06_s1.jpg', 'THIS SUMMER', "In a city of puddles... one duckling dared to ride.", [('boom',0)]),
   V('v06_s2.jpg', 'A LEGEND RIDES AT DAWN', "No helmet. No fear. Barely three inches tall.", [('riser',0)]),
   V('v06_s3.jpg', 'MEET THE VILLAIN', "But the goose... has been waiting. Ranked number two. For eternity.", [('boom',0),('boom',1.0)]),
  ]),
 dict(id='07_white_rabbit', title='THE RABBIT HR INCIDENT', voice='amy', music='chase', accent=(255,90,90),
  scenes=[
   V('v07_s1.jpg', 'MONDAY, 8:59 AM', "The White Rabbit was late. Again. HR was notified. Again.", [('whoosh',0)]),
   V('v07_s2.jpg', 'THE QUARTERLY REVIEW', "His excuses: traffic, alarm clock, and, quote, the dormouse ate my timesheet.", [('buzzer',0)]),
   V('v07_s3.jpg', 'NEW ASSIGNMENT', "Now he works in a clock factory. He is still late. Nobody knows how.", [('switch',0),('buzzer',1.2)]),
  ]),
 dict(id='08_raccoon_asmr', title='RACCOON ASMR (GONE WRONG)', voice='amy', music='asmr', accent=(255,150,200),
  scenes=[
   V('v08_s1.jpg', 'SO SATISFYING', "Tonight's episode: a raccoon gently prepares soap. So satisfying.", [('pop',0)]),
   V('v08_s2.jpg', 'WAIT FOR IT', "The gradient. The cuts. The little hands. Wait for it...", [('ding',0)]),
   V('v08_s3.jpg', 'THE HEIST', "He stole the soap. He regrets nothing. ASMR has been cancelled.", [('whoosh',0),('scratch',0.9)]),
  ]),
 dict(id='09_pet_rock', title='ROCKY: THE 50M INFLUENCER', voice='alan', music='lofi', accent=(255,230,120),
  scenes=[
   V('v09_s1.jpg', 'POSTS NOTHING. 50M FOLLOWERS.', "Rocky is a rock. He posts nothing. He has fifty million followers.", [('ding',0)]),
   V('v09_s2.jpg', 'THE MORNING ROUTINE', "His morning routine: exist. Moisturize. Exist again.", [('pop',0)]),
   V('v09_s3.jpg', 'THE BRAND DEAL', "Brands love him: he is so low maintenance. Rocky just got a Lamborghini. He cannot drive.", [('cash',0),('applause',1.2)]),
  ]),
 dict(id='10_six_seven', title='THE 6-7 STANDOFF', voice='amy', music='meme', accent=(90,200,255),
  scenes=[
   V('v10_s1.jpg', 'LANE 6... OR LANE 7?', "Two cats. One supermarket. Checkout lane six... or lane seven.", [('riser',0)]),
   V('v10_s2.jpg', 'THE CASHIER SPEAKS', "The llama scanned their items, looked up, and said the forbidden number: six sevennnn.", [('boom',0)]),
   V('v10_s3.jpg', 'THE FROZEN AISLE', "Six. Seven. Everyone froze. The earth shook. Still no bagger.", [('buzzer',0),('applause',1.0)]),
  ]),
]

# ---------------- Timeline / audio build ----------------
def build_audio(spec):
    events = []  # (start_sec, np.float array)
    t = 0.0
    scene_times = []
    scene_cuts = []
    for i, sc in enumerate(spec['scenes']):
        lead = 0.30 if i == 0 else 0.18
        t += lead
        voice_start = t
        v = tts(sc['line'], spec['voice'], speed=1.05 if spec['voice']=='amy' else 1.0)
        events.append((t, v))
        end = t + len(v)/SR + 0.45
        cut = t - 0.62 * len(v)/SR + 0.30  # switch pose near punchline
        scene_times.append((voice_start - lead, end))
        scene_cuts.append(max(voice_start - lead + 0.5, cut))
        t = end
    total = t + 0.35
    mix = np.zeros(int(total*SR) + SR)
    for s, sig in events: add(mix, s, sig)
    mus = load_music(f"/workspace/viral/music/v{spec['id'][:2]}.mp3", total, events)
    mix[:len(mus)] += mus
    for i, sc in enumerate(spec['scenes']):
        st = scene_times[i][0]
        for name, off in sc['sfx']:
            sig = SFX[name]() if name not in ('applause',) else SFX[name]()
            add(mix, st + off, sig * 0.9)
    add(mix, scene_cuts[0], riser(0.4) * 0.0) if False else None
    # fade in/out
    fade = int(0.25*SR)
    mix[:fade] *= np.linspace(0, 1, fade); mix[-fade:] *= np.linspace(1, 0, fade)
    peak = np.abs(mix).max()
    if peak > 0.95: mix *= 0.95/peak
    wav_path = f"{OUT}/{spec['id']}_mix.wav"
    with wave.open(wav_path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    return wav_path, scene_times, scene_cuts, find_beats(mix), total

# ---------------- Video render ----------------
def cover(img, w, h):
    r = max(w/img.width, h/img.height)
    im = img.resize((int(img.width*r)+1, int(img.height*r)+1), Image.LANCZOS)
    x = (im.width-w)//2; y = (im.height-h)//2
    return im.crop((x, y, x+w, y+h))

def wrap(text, font, maxw):
    words = text.split(); lines = []; cur = ''
    for wd in words:
        trial = (cur+' '+wd).strip()
        if font.getlength(trial) <= maxw: cur = trial
        else: lines.append(cur); cur = wd
    if cur: lines.append(cur)
    return lines

def render(spec, wav_path, scene_times, scene_cuts, beats):
    prefits = []
    for sc in spec['scenes']:
        im = Image.open(f"{IMG}/{sc['img']}").convert('RGB')
        prefits.append(cover(im, int(W*1.28), int(H*1.28)))
    prefits_b = []
    for sc in spec['scenes']:
        alt = f"{IMG}/{sc['img'].replace('.jpg','b.jpg')}"
        if not os.path.exists(alt): alt = f"{IMG}/{sc['img']}"
        im = Image.open(alt).convert('RGB')
        prefits_b.append(cover(im, int(W*1.28), int(H*1.28)))
    cap_font = ImageFont.truetype(f"{FONT_DIR}/DejaVuSans-Bold.ttf", 46)
    ttl_font = ImageFont.truetype(f"{FONT_DIR}/DejaVuSans-Bold.ttf", 58)
    acc = spec['accent']

    vig = np.zeros((H, W), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx-W/2)/(W/2))**2 + ((yy-H/2)/(H/2))**2)
    vig = (255*np.clip(1.15 - 0.35*d**2, 0.75, 1)).astype(np.uint8)

    total = scene_times[-1][1]
    nf_ = int(total*FPS)
    proc = subprocess.Popen([FF, '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
        '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
        '-i', wav_path, '-c:v', 'libx264', '-preset', 'medium', '-crf', '22',
        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-shortest',
        f"{OUT}/{spec['id']}.mp4"], stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    warps = [WarpField(hash(spec['id'] + str(i)) % 99999) for i in range(len(spec['scenes']))]
    title_lines = wrap(spec['title'], ttl_font, W-80)
    cap_layers = []
    for si, sc in enumerate(spec['scenes']):
        lines = wrap(sc['cap'], cap_font, W-70)
        lh = cap_font.getbbox('Ag')[3] + 10
        lay = Image.new('RGBA', (W, 60 + lh*len(lines)), (0,0,0,0))
        dr = ImageDraw.Draw(lay)
        y = 30
        for ln in lines:
            wd = cap_font.getlength(ln)
            dr.text(((W-wd)/2, y), ln, font=cap_font, fill=(255,255,255,255),
                    stroke_width=7, stroke_fill=(0,0,0,255))
            y += lh
        cap_layers.append(lay)
    # title plate
    tlh = ttl_font.getbbox('Ag')[3] + 12
    plate_h = 24 + tlh*len(title_lines)
    plate = Image.new('RGBA', (W, plate_h), (0,0,0,0))
    pd = ImageDraw.Draw(plate)
    pd.rounded_rectangle([30, 6, W-30, plate_h-6], 18, fill=acc+(230,))
    ty = 18
    for ln in title_lines:
        wd = ttl_font.getlength(ln)
        pd.text(((W-wd)/2, ty), ln, font=ttl_font, fill=(20,20,20,255))
        ty += tlh

    import bisect
    for f in range(nf_):
        t = f/FPS
        si = 0
        while si < len(scene_times)-1 and t >= scene_times[si][1]: si += 1
        s0, s1 = scene_times[si]
        p = min(1.0, max(0.0, (t-s0)/max(s1-s0, 0.01)))
        in_b = t >= scene_cuts[si]
        base = (prefits_b if in_b else prefits)[si]
        j = bisect.bisect_right(beats, t) - 1
        pulse = 0.045 * math.exp(-(t - beats[j]) / 0.10) if j >= 0 else 0.0
        cutdt = t - scene_cuts[si]
        cutpunch = 0.05 * math.exp(-cutdt / 0.09) if (in_b and cutdt < 0.3) else 0.0
        zoom = 1.02 + 0.10*p + pulse + cutpunch
        cw, ch = int(W*1.28/zoom), int(H*1.28/zoom)
        cx = base.width//2 + int(math.sin(si*2.1)*30*(p-0.5))
        cy = base.height//2 + int(math.cos(si*1.7)*20*(p-0.5))
        shake = 0
        for name, off in spec['scenes'][si]['sfx']:
            if name in ('boom','buzzer') and 0 <= t - (s0+off) < 0.2: shake = 8
        if in_b and cutdt < 0.12: shake = 5
        if shake: cx += random.randint(-shake, shake); cy += random.randint(-shake, shake)
        cx = max(cw//2, min(base.width-cw//2, cx)); cy = max(ch//2, min(base.height-ch//2, cy))
        frame = base.crop((cx-cw//2, cy-ch//2, cx+cw//2, cy+ch//2)).resize((W, H), Image.BILINEAR)
        arr = (np.asarray(frame).astype(np.uint16) * vig[..., None] // 255).astype(np.uint8)
        dx, dy = warps[si].disp(t)
        frame = Image.fromarray(warp_frame(arr, dx, dy))
        fxname = FXMAP.get(sc['img'].replace('.jpg',''), 'dust')
        frame = Image.alpha_composite(frame.convert('RGBA'), particle_overlay(fxname, t, si*97 + 3)).convert('RGB')
        # flash at scene start and pose cut
        if t - s0 < 0.12 and si > 0:
            fl = Image.new('RGB', (W, H), (255,255,255))
            frame = Image.blend(frame, fl, 0.75*(1 - (t-s0)/0.12))
        elif in_b and cutdt < 0.10:
            fl = Image.new('RGB', (W, H), (255,255,255))
            frame = Image.blend(frame, fl, 0.65*(1 - cutdt/0.10))
        frame = frame.convert('RGBA')
        # title plate: scene 0, pops in
        if si == 0:
            tp = min(1.0, (t-s0)/0.35)
            ph = int(plate.height * (0.6 + 0.4*tp))
            pl = plate.resize((W, ph)) if ph != plate.height else plate
            frame.alpha_composite(pl, (0, 60))
        # caption: from 0.1s into scene until end
        if t - s0 > 0.10:
            cp = min(1.0, (t-s0-0.10)/0.18)
            cl = cap_layers[si]
            cs = 0.85 + 0.15*cp
            cw2 = int(cl.width*cs); ch2 = int(cl.height*cs)
            cls = cl.resize((cw2, ch2))
            frame.alpha_composite(cls, ((W-cw2)//2, H - ch2 - 150))
        proc.stdin.write(frame.convert('RGB').tobytes())
    proc.stdin.close(); proc.wait()
    if proc.returncode != 0: raise RuntimeError(f"ffmpeg failed for {spec['id']}")

if __name__ == '__main__':
    import sys
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for spec in SPECS:
        if only and only not in spec['id']: continue
        print('building', spec['id'], flush=True)
        wav, st, sc, beats, total = build_audio(spec)
        render(spec, wav, st, sc, beats)
        os.remove(wav)
        print('  done', round(total,1), 's', flush=True)
