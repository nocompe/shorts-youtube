"""Musica y efectos sintetizados con numpy. Todas las composiciones son de dominio publico (autores muertos antes de 1923);
la interpretacion es propia, asi no hay ninguna grabacion ajena en los videos."""
import numpy as np
SR = 48000
hz = lambda m: 440*2**((m-69)/12)
_N = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def put(mix, x, t0, g=1.0):
    i = round(t0*SR)
    if i < 0: x = x[-i:]; i = 0
    n = min(len(x), len(mix)-i)
    if n > 0: mix[i:i+n] += g*x[:n]


def nota(s):
    if s == '-': return None
    a = s[1:].count('#')-s[1:].count('b'); return 12*(int(s[-1])+1)+_N[s[0]]+a


def celesta(m, d=1.3):
    t = np.arange(int(d*SR))/SR; f = hz(m)
    return (np.sin(2*np.pi*f*t)*np.exp(-t*3.6)+.35*np.sin(2*np.pi*4*f*t)*np.exp(-t*9)+.12*np.sin(2*np.pi*2*f*t)*np.exp(-t*5))*np.minimum(1, t/.002)


def pizz(m, d=.5):
    t = np.arange(int(d*SR))/SR; f = hz(m)
    return sum(np.sin(2*np.pi*f*h*t)/h**1.2*np.exp(-t*(8+3*h)) for h in range(1, 9))*np.minimum(1, t/.003)


def viento(m, d=.4, br=5.0):
    """fagot/tuba: armonicos con ataque suave"""
    t = np.arange(int((d+.06)*SR))/SR; f = hz(m)*(1+.003*np.sin(2*np.pi*5*t)*np.minimum(1, t*3)); ph = 2*np.pi*np.cumsum(f)/SR
    e = np.minimum(1, t/.02)*np.clip((d+.05-t)/.05, 0, 1)
    return sum(np.sin(h*ph)*np.exp(-((h-2.5)/br)**2) for h in range(1, 13) if hz(m)*h < 9000)*e*.42


# (nota, duracion en pulsos)
REY = "B2:.5 C#3:.5 D3:.5 E3:.5 F#3:.5 D3:.5 F#3:1 F3:.5 C#3:.5 F3:1 E3:.5 C3:.5 E3:1 B2:.5 C#3:.5 D3:.5 E3:.5 F#3:.5 D3:.5 F#3:.5 B3:.5 A3:.5 F#3:.5 D3:.5 F#3:.5 A3:2"
CAN = "C5:2 D5:.5 F5:.5 E5:.5 D5:.5 G5:1 G5:1 G5:.5 A5:.5 E5:.5 F5:.5 D5:1 D5:1 D5:.5 F5:.5 E5:.5 D5:.5 C5:.5 C6:.5 B5:.5 A5:.5 G5:.5 F5:.5 E5:.5 D5:.5"
DAN = "C4:1 C4:1 E4:1 G4:1 G4:1 -:1 G5:1 G5:1 -:1 E5:1 E5:1 -:1 C4:1 C4:1 E4:1 G4:1 G4:1 -:1 G5:1 G5:1 -:1 F5:1 F5:1 -:1"
FUN = "Bb3:1 Bb3:.75 Bb3:.25 Bb3:1 Db4:.75 C4:.25 C4:.75 Bb3:.25 Bb3:.75 A3:.25 Bb3:2"
QUI = "G3:.33 G3:.33 G3:.33 Eb3:2.4 F3:.33 F3:.33 F3:.33 D3:3"
TEMAS = {   # melodia, pulsos por minuto, bajo por pulso (lista ciclica de acordes: bajo, [notas debiles]), pulsos por acorde
    'rey':     (REY, 138, [('B1', ['F#2'])], 1),                      # Grieg, En la gruta del rey de la montana (1875)
    'cancan':  (CAN, 150, [('C3', ['E4', 'G4']), ('G2', ['D4', 'F4'])], 2),  # Offenbach, Orfeo en los infiernos (1858)
    'danubio': (DAN, 168, [('C3', ['E3', 'G3'])], 3),                 # J. Strauss II, El Danubio azul (1866)
    'funebre': (FUN, 62, [('Bb1', ['F2'])], 1),                       # Chopin, Marcha funebre (1839)
    'quinta':  (QUI, 108, [], 1),                                     # Beethoven, Quinta sinfonia (1808)
}


def tema(nombre, dur, bpm=None, tono=0, acelera=1.0):
    """`dur` segundos del tema, en bucle, cortado en seco al final; `acelera` = tempo final / inicial"""
    mel, b0, ac, _ = TEMAS[nombre]; b0 = bpm or b0; x = np.zeros(int(dur*SR)+3*SR); ns = [n.split(':') for n in mel.split()]
    seg = lambda p: 60/(b0*(1+(acelera-1)*min(1, p/dur)))              # segundos por pulso en el instante p
    p, i = 0.0, 0
    while p < dur:
        n, d = nota(ns[i % len(ns)][0]), float(ns[i % len(ns)][1]); s = d*seg(p)
        if n is not None:
            n += tono
            if nombre == 'rey': put(x, pizz(n, .45), p, .8); put(x, pizz(n+12, .3), p, .28); put(x, viento(n, min(s*.55, .3)), p, .35)
            elif nombre == 'cancan': put(x, viento(n, s*.7, 4), p, .34); put(x, celesta(n+12, .5), p, .16)
            elif nombre == 'danubio': put(x, celesta(n+12 if n < 76 else n, 1.1), p, .45); put(x, pizz(n, .4), p, .3)
            else: put(x, viento(n, s*.9, 6), p, .6); put(x, viento(n-12, s*.9, 5), p, .5)
        p += s; i += 1
    p, k = 0.0, 0
    while ac and p < dur:
        s = seg(p)
        if nombre == 'danubio':
            if k >= 3: put(x, pizz(nota(ac[0][0])+tono if k % 3 == 0 else nota(ac[0][1][k % 3-1])+tono), p, .5 if k % 3 == 0 else .22)
        elif nombre == 'cancan':
            c = ac[(k//4) % 2]; put(x, pizz(nota(c[0])+tono), p, .5); [put(x, pizz(nota(q)+tono, .25), p+s/2, .2) for q in c[1]]
        elif nombre == 'rey': put(x, pizz(nota(ac[0][0])+tono+12), p, .4); put(x, pizz(nota(ac[0][1][0])+tono+12, .25), p+s/2, .22)
        elif nombre == 'funebre' and k % 2 == 0: put(x, pizz(nota(ac[0][0])+tono, 1.0), p, .5)
        p += s; k += 1
    n = int(dur*SR); x = x[:n]; f = min(n, int(.05*SR)); x[-f:] *= np.linspace(1, 0, f); return x/max(1e-6, np.abs(x).max())


_r = np.random.default_rng(7)
def _ruido(n, lo, hi):
    X = np.fft.rfft(_r.standard_normal(n)); f = np.fft.rfftfreq(n, 1/SR); X[(f < lo) | (f > hi)] = 0; y = np.fft.irfft(X, n); return y/np.abs(y).max()
def boom():
    t = np.arange(int(.9*SR))/SR; f = 42+90*np.exp(-t*14); return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*4.5)+.25*_ruido(len(t), 60, 900)*np.exp(-t*30)
def pop():
    t = np.arange(int(.12*SR))/SR; return np.sin(2*np.pi*np.cumsum(420+900*t/.12)/SR)*np.exp(-t*28)*np.minimum(1, t/.002)
def zas():
    n = int(.42*SR); t = np.linspace(0, 1, n); a, b = _ruido(n, 300, 1600), _ruido(n, 1400, 6500); return (a*(1-t)+b*t)*np.sin(np.pi*t)**2*.8
def boing():
    t = np.arange(int(.7*SR))/SR; f = 190+130*np.exp(-t*3)*np.sin(2*np.pi*13*t)+60*t; return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*4.5)*np.minimum(1, t/.004)
def rebobina():
    n = int(.5*SR); t = np.linspace(0, 1, n); f = 500+2600*np.abs(np.sin(2*np.pi*(2.2*t+1.1*t*t))); return (.5*np.sin(2*np.pi*np.cumsum(f)/SR)+.4*_ruido(n, 900, 6000))*np.sin(np.pi*t)**.5*.7
def tambor():
    x = np.zeros(int(1.0*SR))
    for t0, f0 in ((0, 190), (.14, 150)):
        t = np.arange(int(.2*SR))/SR; put(x, np.sin(2*np.pi*f0*t)*np.exp(-t*20)+.4*_ruido(len(t), 800, 7000)*np.exp(-t*28), t0, .8)
    t = np.arange(int(.6*SR))/SR; put(x, _ruido(len(t), 4000, 14000)*np.exp(-t*6), .36, .7); return x
GOLPE = dict(boom=boom, pop=pop, zas=zas, boing=boing, rebobina=rebobina, tambor=tambor)
