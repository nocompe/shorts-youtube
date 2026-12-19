"""Motor de clips virales con material de licencia libre: un clip.json -> un Short 1080x1920 terminado.

Uso:
  python clips/motor.py clips/0005-mapache-ladron --hoja      solo una hoja de fotogramas (out/hoja.jpg) para revisar
  python clips/motor.py clips/0005-mapache-ladron             video completo + control de calidad (out/video.mp4)
  python clips/motor.py clips/0005-mapache-ladron --encolar   ademas lo pone en la cola de subida diaria

Formato del canal: fondo negro, "PALABRA" entre comillas + frase fija arriba, clip cuadrado, repeticion lenta y remate.
Los campos de clip.json estan explicados en clips/README.md. Necesita ffmpeg, numpy y pillow.
"""
import hashlib, json, math, re, subprocess, sys, urllib.request, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

AQUI = Path(__file__).parent
FONT = str(AQUI/'fuentes'/'LuckiestGuy.ttf')
FPS, SR, W, H = 30, 48000, 1080, 1920
COL = {'b': (255, 255, 255), 'a': (255, 225, 28), 'r': (255, 70, 60), 'v': (120, 255, 120)}
LIBRES = re.compile(r'^(CC0|Dominio público|CC BY [1-4]\.0)', re.I)


def run(c): subprocess.run(c, check=True)
def fnt(n, _c={}): return _c.setdefault(n, ImageFont.truetype(FONT, n))


def text(d, xy, s, size, fill, stroke=0, anchor='mm', maxw=1010):
    while size > 20 and d.textlength(s, font=fnt(size)) > maxw: size -= 2
    d.text(xy, s, font=fnt(size), fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


class Clip:
    def __init__(self, carpeta):
        self.dir = Path(carpeta); self.out = self.dir/'out'; self.out.mkdir(exist_ok=True)
        self.c = c = json.loads((self.dir/'clip.json').read_text('utf-8'))
        assert LIBRES.match(c['fuente']['licencia']), f"licencia no permitida: {c['fuente']['licencia']}"
        self.src = self.fuente()
        self.alto = c.get('alto', 1080); self.y0 = c.get('y', 520)
        t = 0
        for s in c['seg']:
            s.setdefault('v', 1.0); s['t0'] = t; s['n'] = round((s['b']-s['a'])/s['v']*FPS); t += s['n']/FPS
        self.n = sum(s['n'] for s in c['seg']); self.dur = self.n/FPS

    def fuente(self):
        f = self.c['fuente']; p = self.dir/'fuente'/(f.get('archivo') or 'clip'+Path(f['url'].split('?')[0]).suffix)
        if not p.exists():
            p.parent.mkdir(exist_ok=True)
            r = urllib.request.Request(f['url'], headers={'User-Agent': 'clip-license-check/1.0 (generic script)'})
            p.write_bytes(urllib.request.urlopen(r, timeout=180).read())
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        assert f.get('sha256', h) == h, f'la fuente cambio: sha256 {h}'
        return p

    def T(self, seg, t):
        """segundo de la fuente -> segundo del video final"""
        s = self.c['seg'][seg]; return s['t0'] + (t-s['a'])/s['v']

    # ---------------- imagen ----------------
    def base(self):
        c = self.c; im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im); n = len(c['frase'])
        text(d, (540, self.y0-72-57*n-27), f'"{c["palabra"]}"', 104, 'white')
        for i, l in enumerate(c['frase']): text(d, (540, self.y0-46-57*(n-1-i)), l, 54, 'white')
        text(d, (540, self.y0+self.alto+36), c['credito'], 28, (150, 150, 150))
        return im

    def cam(self, s, t):
        k = np.array(s['cam'], float); m = t + np.linspace(-.3, .3, 13)
        return [np.mean(np.interp(m, k[:, 0], k[:, j])) for j in (1, 2, 3)]

    def lee(self, s):
        """fotogramas ya recortados a la zona que usa la camara, uno por fotograma de salida"""
        k = np.array(s['cam'], float); r = self.alto/W
        x0, x1 = (k[:, 1]-k[:, 3]/2).min(), (k[:, 1]+k[:, 3]/2).max()
        y0, y1 = (k[:, 2]-k[:, 3]*r/2).min(), (k[:, 2]+k[:, 3]*r/2).max()
        x0, y0 = max(0, int(x0)//2*2), max(0, int(y0)//2*2)
        w, h = min(self.sw-x0, math.ceil((x1-x0)/2)*2+2)//2*2, min(self.sh-y0, math.ceil((y1-y0)/2)*2+2)//2*2
        f = [f'crop={w}:{h}:{x0}:{y0}', 'setpts=PTS-STARTPTS']
        if self.c.get('limpia'): f.append('hqdn3d=3:2:5:4')
        if s['v'] < 1 and s.get('suave', True): f.append(f"minterpolate=fps={round(3000/s['v'])}/100:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1")
        f += [f"setpts=PTS/{s['v']}", f'fps={FPS}', 'tpad=stop_mode=clone:stop=90']
        if self.c.get('eq'): f.append('eq='+self.c['eq'])
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', str(s['a']), '-t', str(s['b']-s['a']+.25), '-i', str(self.src), '-an', '-vf', ','.join(f),
                              '-frames:v', str(s['n']), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
        for _ in range(s['n']):
            b = p.stdout.read(w*h*3)
            assert len(b) == w*h*3, 'la fuente se quedo sin fotogramas'
            yield Image.frombuffer('RGB', (w, h), b, 'raw', 'RGB', 0, 1), x0, y0
        p.stdout.close(); p.wait()

    def video(self, solo=None):
        i = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'json', str(self.src)], stdout=subprocess.PIPE).stdout)
        self.sw, self.sh = i['streams'][0]['width'], i['streams'][0]['height']
        bg = self.base(); r = self.alto/W; Y = self.y0; p = None; hoja = []; k = 0
        if solo is None:
            p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
                '-vf', 'scale=out_color_matrix=bt709:out_range=tv', str(self.out/'mute.mp4')], stdin=subprocess.PIPE)
        for si, s in enumerate(self.c['seg']):
            for i, (im, ox, oy) in enumerate(self.lee(s)):
                t = k/FPS; k += 1
                if solo is not None and k-1 not in solo: continue
                ts = s['a'] + i/FPS*s['v']; cx, cy, w = self.cam(s, ts); h = w*r
                x0 = min(max(cx-w/2, ox), ox+im.width-w); y0 = min(max(cy-h/2, oy), oy+im.height-h)
                c = im.resize((W, self.alto), Image.LANCZOS, box=(x0-ox, y0-oy, x0-ox+w, y0-oy+h))
                if w < 1000: c = c.filter(ImageFilter.UnsharpMask(4, 60, 2))
                for m in self.c.get('marcas', []):
                    if m['seg'] == si and m['a'] <= ts < m['b']:
                        q = np.array(m['pos'], float); z = W/w
                        mx, my = [(np.interp(ts, q[:, 0], q[:, j])-o)*z for j, o in ((1, x0), (2, y0))]
                        R = m['r']*z*(1+.10*math.sin(t*9)); a = max(0, 1-(ts-m['a'])/.25); R *= 1+1.6*a*a
                        L = Image.new('L', (W*2, self.alto*2)); ImageDraw.Draw(L).ellipse([2*(mx-R), 2*(my-R), 2*(mx+R), 2*(my+R)], outline=255, width=18)
                        c.paste(COL['r'], (0, 0), L.resize(c.size, Image.BOX))
                fr = bg.copy(); fr.paste(c, (0, Y)); d = ImageDraw.Draw(fr)
                if s.get('tag') and (i//12) % 4 != 3: text(d, (36, Y+46), s['tag'], 44, COL['r'], 5, 'lm')
                for u in self.c.get('subs', []):
                    a, b = self.T(u['seg'], u['a']), self.T(u['seg'], u['b'])
                    if a <= t < b:
                        z = 1 + .14*max(0, 1-(t-a)*FPS/4); ls = u['t']
                        for m, l in enumerate(ls): text(d, (540, Y+self.alto-60-(len(ls)-1-m)*70), l, int(u.get('tam', 60)*z), COL[u.get('c', 'b')], 9, maxw=1030)
                if p: p.stdin.write(fr.tobytes())
                else: hoja.append((t, fr))
        if p: p.stdin.close(); assert p.wait() == 0
        return hoja

    def hoja(self, cada=.75):
        fs = self.video({round(x*FPS) for x in np.arange(0.3, self.dur, cada)} | {self.n-1})
        cols = 8; w, h = 300, 533; S = Image.new('RGB', (cols*w, math.ceil(len(fs)/cols)*h), (60, 60, 60)); d = ImageDraw.Draw(S)
        for i, (t, f) in enumerate(fs):
            S.paste(f.resize((w-4, h-4), Image.LANCZOS), (i % cols*w, i//cols*h)); d.text((i % cols*w+6, i//cols*h+6), f'{t:.1f}s', fill=(0, 255, 255), font=ImageFont.truetype(FONT, 22))
        S.save(self.out/'hoja.jpg', quality=88); print('hoja', self.out/'hoja.jpg', S.size)

    # ---------------- sonido ----------------
    def audio(self):
        import musica as M
        N = int(self.dur*SR)+2*SR; mix = np.zeros(N); C = self.c
        r = subprocess.run(['ffmpeg', '-v', 'quiet', '-i', str(self.src), '-vn', '-af', C.get('filtro_audio', 'highpass=f=90'), '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], stdout=subprocess.PIPE).stdout
        o = np.frombuffer(r, np.float32).astype(float)
        if len(o) and np.abs(o).max() > 1e-4:
            o = o/np.abs(o).max()
            for s in C['seg']:
                g = s.get('vol', 1.0 if s['v'] == 1 else .5)
                if not g: continue
                n = round(s['n']/FPS*SR); y = np.interp(s['a']*SR + np.arange(n)*s['v'], np.arange(len(o)), o, right=0)
                f = int(.04*SR); y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f); M.put(mix, y, s['t0'], g)
        for m in C.get('musica', []):
            a, b = self.T(m['seg'], m['a']), self.T(m.get('seg2', m['seg']), m['b'])
            M.put(mix, M.tema(m['tema'], b-a, m.get('bpm'), m.get('tono', 0), m.get('acelera', 1)), a, m.get('vol', .5))
        for g in C.get('golpes', []): M.put(mix, M.GOLPE[g['tipo']](), self.T(g['seg'], g['t']), g.get('vol', .6))
        x = mix[:round(self.dur*SR)]; f = round(.08*SR); x[-f:] *= np.linspace(1, 0, f); x = np.tanh(x*1.1); x = x/max(1e-6, np.abs(x).max())*.9
        with wave.open(str(self.out/'pre.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x*32767).astype('<i2').tobytes())
        comp = 'acompressor=threshold=-22dB:ratio=3:attack=5:release=140:makeup=3'
        g = -14 - self.lufs(self.out/'pre.wav', comp+',')
        run(['ffmpeg', '-y', '-v', 'error', '-i', str(self.out/'pre.wav'), '-af', f'{comp},volume={g:.2f}dB,alimiter=limit=0.8:level=false', '-ac', '2', '-ar', str(SR), str(self.out/'mix.wav')])

    @staticmethod
    def lufs(p, pre=''):
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(p), '-vn', '-af', pre+'ebur128', '-f', 'null', '-'], stderr=subprocess.PIPE).stderr.decode(errors='ignore')
        return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', r)[-1])

    def monta(self):
        self.audio(); self.video()
        run(['ffmpeg', '-y', '-v', 'error', '-i', str(self.out/'mute.mp4'), '-i', str(self.out/'mix.wav'), '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', str(self.out/'video.mp4')])

    def calidad(self):
        """fallos que nunca deben publicarse; lista vacia = bien"""
        v = self.out/'video.mp4'; e = []
        i = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height:format=duration', '-of', 'json', str(v)], stdout=subprocess.PIPE).stdout)
        s = {x['codec_type']: x for x in i['streams']}; d = float(i['format']['duration']); L = self.lufs(v)
        if (s['video']['width'], s['video']['height']) != (W, H): e.append('tamano')
        if 'audio' not in s: e.append('sin audio')
        if not 8 <= d <= 59: e.append(f'duracion {d:.1f}')
        if not -16.5 <= L <= -12.5: e.append(f'volumen {L}')
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(v), '-an', '-vf', f'crop={W}:{self.alto-200}:0:{self.y0+90},blackdetect=d=0.3:pix_th=0.06:pic_th=0.995,freezedetect=n=-62dB:d=1.2', '-f', 'null', '-'], stderr=subprocess.PIPE).stderr.decode(errors='ignore')
        e += re.findall(r'black_start:[\d.]+|freeze_start: [\d.]+', r)
        c = self.c
        if len(c['titulo']) > 100: e.append('titulo largo')
        if c['fuente']['licencia'].upper().startswith('CC BY') and (c['fuente']['autor'] not in c['descripcion'] or 'creativecommons.org' not in c['descripcion']): e.append('falta el credito CC BY en la descripcion')
        print(f'calidad: {d:.2f}s {L} LUFS', 'FALLOS '+str(e) if e else 'bien'); return e

    def encola(self):
        c = self.c; f = self.out/'desc.txt'; f.write_text(c['descripcion'], 'utf-8')
        cmd = [sys.executable, str(AQUI.parent/'tools'/'queue_video.py'), str(self.out/'video.mp4'), '--id', self.dir.name, '--title', c['titulo'], '--description-file', str(f),
               '--tags', ','.join(c['tags']), '--privacy', 'public', '--category', str(c.get('categoria', 23)), '--lang', 'es']
        if c.get('publicar'): cmd += ['--publish-after', c['publicar']]
        run(cmd)


if __name__ == '__main__':
    sys.path.insert(0, str(AQUI)); k = Clip(Path(sys.argv[1]).resolve())
    print('segmentos', [(round(s['t0'], 2), s['n']) for s in k.c['seg']], 'duracion', round(k.dur, 2))
    if '--hoja' in sys.argv: k.hoja(); sys.exit()
    if '--audio' in sys.argv: k.audio(); sys.exit()
    v = k.out/'video.mp4'                       # si ya esta hecho y nada cambio, no se repite
    if not v.exists() or v.stat().st_mtime < (k.dir/'clip.json').stat().st_mtime: k.monta()
    if k.calidad(): sys.exit(1)
    if '--encolar' in sys.argv: k.encola()
