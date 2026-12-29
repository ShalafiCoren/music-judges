# -*- coding: utf-8 -*-
r"""¿Cuanto dura el final sin voz? De la ultima voz al final de la musica.

POR QUE. Una cancion que en lo demas vale se hace pesada si acaba con un minuto de los mismos acordes sin voz. Es
una queja que salio en escuchas a ciegas, y ningun otro juez la mira.

QUE MIDE, sobre la voz que ya separa `voz.py`:
    fin_voz_s    el ultimo segundo en que se canta: la voz separada esta a menos de CAE dB de su parte fuerte y no la
                 tapa lo demas, durante un cuarto de segundo. Los dos numeros salen de MUSDB18 (`--valida`)
    cola_s       de ahi al final de la musica, sin contar el silencio de detras (`final.py`)
    cola_pct     lo mismo, en tanto por ciento de la cancion

EL CORTE SALE DE CANCIONES DE VERDAD: las 79 de Jam-ALT, con la hora de cada verso anotada a mano. Una cancion falla
si su final sin voz es mas largo, en proporcion, que el de 9 de cada 10 de ellas. O sea que de cada 10 canciones de
verdad echaria atras una. Ese fallo no se puede quitar, porque hay canciones buenas que acaban con un minuto de
guitarra, y sale barato: la revision pide otra toma. Con 95 de cada 100 el corte subia al 21,9 %, y la cancion de
la queja, con su 20 %, pasaba. Por eso es el de 90.

    python -P cola.py --anota                       Jam-ALT -> cola_jamalt.json (sin tarjeta)
    python -P cola.py --corte                       el corte, de cola_jamalt.json
    python -P cola.py --separa-validacion CARPETA   separa MUSDB18 y Jam-ALT en .npz para --valida (voz.py)
    python -P cola.py --valida CARPETA              con lo que ya hay separado en CARPETA
    python -P cola.py --prueba                      sin tarjeta ni datos
"""
import glob
import io
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import rutas                                                        # noqa: E402
from json_seguro import guarda                                      # noqa: E402

COLAS = rutas.resultado('cola_jamalt.json')     # la anotacion y el final de cada cancion real
VALIDA = rutas.resultado('cola_valida.json')
CUANTIL = 0.90
SR = 16000
CAE, TAPA = 26.0, 14.0      # dB. Los pone `--valida` con MUSDB18


def _niveles(x, sr=SR):
    """El nivel en dB de cada tramo de 50 ms."""
    import numpy as np
    h = sr // 20
    n = len(x) // h
    return 10 * np.log10(np.mean(np.asarray(x[:n * h], np.float64).reshape(n, h) ** 2, axis=1) + 1e-12)


def canta_en(voz, resto, sr=SR, cae=None, tapa=None):
    """Por tramos de 50 ms, si se esta cantando. `voz` y `resto` son las dos pistas que da el separador."""
    import numpy as np
    v, r = _niveles(voz, sr), _niveles(resto, sr)
    n = min(len(v), len(r))
    v, r = v[:n], r[:n]
    if not (v > -60).any():
        return np.zeros(n, bool)
    fuerte = np.percentile(v[v > -60], 95)
    a = (v > fuerte - (CAE if cae is None else cae)) & (v > r - (TAPA if tapa is None else tapa))
    return np.convolve(a, np.ones(10), 'same') >= 5             # un cuarto de segundo dentro de medio: ni un chasquido ni un eco


def mide(voz, resto, muda=0.0, sr=SR):
    """{'fin_voz_s', 'cola_s', 'cola_pct'} de una cancion ya separada. `muda`: el silencio del final, de `final.py`."""
    import numpy as np
    a = np.where(canta_en(voz, resto, sr))[0]
    dura = min(len(voz), len(resto)) / float(sr) - muda
    if not len(a) or dura <= 0:
        return {'fin_voz_s': None, 'cola_s': None, 'cola_pct': None}
    fin = min(dura, (a[-1] + 1) * 0.05)
    return {'fin_voz_s': round(float(fin), 2), 'cola_s': round(float(dura - fin), 2), 'cola_pct': round(100 * float(dura - fin) / dura, 1)}


def corte(colas=None):
    """El tanto por ciento de final sin voz que pasa solo una de cada diez canciones reales. None si no estan medidas."""
    import numpy as np
    colas = colas or COLAS
    if not os.path.exists(colas):
        return None
    c = json.load(io.open(colas, encoding='utf-8'))
    p = [100 * x['cola'] / (x['dura'] - x['muda']) for x in c.values()]
    return round(float(np.quantile(p, CUANTIL)), 1)


def ensena_corte():
    import numpy as np
    if not os.path.exists(COLAS):
        print('falta %s: hazlo con --anota' % COLAS)
        return 1
    c = json.load(io.open(COLAS, encoding='utf-8'))
    s = np.array([x['cola'] for x in c.values()])
    p = np.array([100 * x['cola'] / (x['dura'] - x['muda']) for x in c.values()])
    print('%d canciones de verdad. Final sin voz: la mitad, menos de %.1f s (%.1f %%); 9 de cada 10, menos de %.1f s (%.1f %%); la mas larga, %.1f s (%.1f %%)'
          % (len(c), np.median(s), np.median(p), np.quantile(s, 0.9), np.quantile(p, 0.9), s.max(), p.max()))
    print('corte: %.1f %% de la cancion. Lo pasan %d de %d' % (corte(), (p > corte()).sum(), len(p)))
    return 0


def anota(jamalt=None, destino=None):
    """cola_jamalt.json desde Jam-ALT: por cancion, su duracion, el silencio del final (`final.py`), la ultima voz
    anotada (el final del ultimo verso, de `lines` en metadata.jsonl) y lo que queda entre las dos. Sin tarjeta."""
    import final
    jamalt, destino = jamalt or rutas.JAMALT, destino or COLAS
    out = {}
    for meta in sorted(glob.glob(os.path.join(jamalt, 'subsets', '*', 'metadata.jsonl'))):
        carpeta = os.path.dirname(meta)
        for ln in io.open(meta, encoding='utf-8'):
            if not ln.strip():
                continue
            d = json.loads(ln)
            f = os.path.join(carpeta, 'audio', d['name'] + '.mp3')
            versos = [v for v in d.get('lines') or [] if v.get('end') is not None]
            if not versos or not os.path.exists(f):
                print('sin audio o sin versos con hora:', d.get('name'))
                continue
            x = final._pcm(f)
            dura = len(x) / float(final.SR)
            muda = final.mide_senal(x)['cola_muda_s'] or 0.0
            ultima = max(float(v['end']) for v in versos)
            out[d['name']] = {'lengua': d.get('language'), 'genero': d.get('genre'), 'dura': round(dura, 2),
                              'muda': muda, 'ultima_voz': round(ultima, 2),
                              'cola': round(max(0.0, dura - muda - ultima), 2)}
            print('%-46s dura %6.1f  ultima voz %6.1f  silencio final %4.1f  final sin voz %5.1f s'
                  % (d['name'][:46], dura, ultima, muda, out[d['name']]['cola']), flush=True)
    if not out:
        print('no hay canciones de Jam-ALT con audio y versos en %s (mira MUSIC_JUDGES_DATA)' % jamalt)
        return 1
    guarda(destino, out)
    print('%s: %d canciones; corte %s %%' % (destino, len(out), corte(destino)))
    return 0


def _guarda_npz(f, destino, trabajo):
    """Separa `f` con voz.py y guarda la voz y el resto a 16 kHz, en int16, como los lee `valida`."""
    import numpy as np
    import voz as V
    from pcm import pcm
    if os.path.exists(destino):
        return
    voc, ins = V.separa(f, trabajo)
    v, r = pcm(voc, SR), pcm(ins, SR)
    n = min(len(v), len(r))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    np.savez_compressed(destino, voz=(np.clip(v[:n], -1, 1) * 32767).astype(np.int16),
                        resto=(np.clip(r[:n], -1, 1) * 32767).astype(np.int16))
    for x in (voc, ins):
        os.remove(x)
    print('separada', os.path.basename(destino), flush=True)


def separa_para_validar(casa):
    """Lo que lee `valida`: `casa/musdb/<extracto>.npz` (la mezcla de cada extracto de MUSDB18) y
    `casa/jamalt/<cancion>.npz` (cada cancion de Jam-ALT). Usa el separador de voz.py: con tarjeta, unos minutos."""
    import shutil
    import subprocess
    import tempfile
    import voz as V
    trabajo = tempfile.mkdtemp(prefix='cola_')
    try:
        for f in sorted(glob.glob(os.path.join(V.MUSDB, '**', '*.stem.mp4'), recursive=True)):
            nombre = os.path.basename(f)[:-len('.stem.mp4')]
            mezcla = os.path.join(trabajo, 'mezcla.wav')
            subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', f, '-map', '0:0', mezcla],
                           timeout=120)
            _guarda_npz(mezcla, os.path.join(casa, 'musdb', nombre + '.npz'), trabajo)
        for meta in sorted(glob.glob(os.path.join(rutas.JAMALT, 'subsets', '*', 'metadata.jsonl'))):
            for ln in io.open(meta, encoding='utf-8'):
                if ln.strip():
                    d = json.loads(ln)
                    f = os.path.join(os.path.dirname(meta), 'audio', d['name'] + '.mp3')
                    if os.path.exists(f):
                        _guarda_npz(f, os.path.join(casa, 'jamalt', d['name'] + '.npz'), trabajo)
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)
    return 0


def valida(casa):
    """Dos cosas. Con MUSDB18, que trae la voz suelta: si acierta donde se canta, y con que numeros acierta mas. Con
    Jam-ALT, que trae la hora de cada verso: cuanto se equivoca en la ultima voz. `casa` tiene los .npz ya separados
    (`--separa-validacion`)."""
    import numpy as np
    import itertools
    import subprocess
    import voz as V
    trozos = []
    for f in sorted(glob.glob(os.path.join(casa, 'musdb', '*.npz'))):
        z = np.load(f)
        stem = glob.glob(os.path.join(V.MUSDB, '**', glob.escape(os.path.basename(f)[:-4]) + '.stem.mp4'), recursive=True)[0]
        r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-i', stem, '-map', '0:a:4', '-ac', '1', '-ar', str(SR),
                            '-f', 'f32le', '-'], capture_output=True, timeout=300).stdout
        v = _niveles(np.frombuffer(r, np.float32))
        de_verdad = v > max(-50.0, np.percentile(v, 95) - 30.0) if v.max() > -50 else np.zeros(len(v), bool)
        de_verdad = np.convolve(de_verdad, np.ones(10), 'same') >= 5
        trozos.append((z['voz'] / 32767.0, z['resto'] / 32767.0, de_verdad))

    def falla(cae, tapa):
        mal = [np.mean(canta_en(v, r, SR, cae, tapa)[:len(d)] != d[:len(canta_en(v, r, SR, cae, tapa))]) for v, r, d in trozos]
        return float(np.mean(mal))
    tabla = sorted((falla(c, t), c, t) for c, t in itertools.product((14, 18, 22, 26, 30, 34, 38), (6, 10, 14, 18, 22, 30, 60)))
    print('MUSDB18, %d extractos: los que menos fallan (tramos mal, CAE, TAPA): %s' % (len(trozos), ['%.3f %d %d' % x for x in tabla[:6]]))
    print('  con los de ahora, %.0f y %.0f: %.1f %% de los tramos mal' % (CAE, TAPA, 100 * falla(CAE, TAPA)))
    c, dif, filas = json.load(io.open(COLAS, encoding='utf-8')), [], []
    for f in sorted(glob.glob(os.path.join(casa, 'jamalt', '*.npz'))):
        n = os.path.basename(f)[:-4]
        z = np.load(f)
        m = mide(z['voz'] / 32767.0, z['resto'] / 32767.0, c[n]['muda'])
        dif.append(m['fin_voz_s'] - c[n]['ultima_voz'])
        filas.append((n, m['fin_voz_s'], c[n]['ultima_voz'], m['cola_pct']))
    dif = np.array(dif)
    for (n, a, b, p), d in zip(filas, dif):
        print('  %-46s oye la ultima voz en %6.1f, anotada en %6.1f  %+5.1f s   final sin voz %.1f %%' % (n[:46], a, b, d, p))
    sobran = sum(p > corte() for *_, p in filas)
    print('Jam-ALT, %d canciones: se equivoca %.1f s de mediana; a menos de 3 s, %d. Echaria atras %d' % (
        len(dif), np.median(np.abs(dif)), (np.abs(dif) <= 3).sum(), sobran))
    guarda(VALIDA, {'musdb': {'extractos': len(trozos), 'cae': CAE, 'tapa': TAPA, 'tramos_mal': round(falla(CAE, TAPA), 4), 'mejores': tabla[:6]},
                    'jamalt': {'canciones': len(dif), 'error_mediano_s': round(float(np.median(np.abs(dif))), 2),
                               'a_menos_de_3_s': int((np.abs(dif) <= 3).sum()), 'echaria_atras': int(sobran)}, 'corte_pct': corte()})
    return 0


def _jamalt_de_mentira(raiz):
    """Dos canciones de Jam-ALT de mentira, con audio mp3 y versos con hora. Lo que tiene que salir es conocido."""
    import subprocess
    import numpy as np
    sub = os.path.join(raiz, 'subsets', 'xx')
    os.makedirs(os.path.join(sub, 'audio'))
    canciones = {'a': (20.0, 2.0, 12.0), 'b': (10.0, 0.0, 9.0)}    # musica s, silencio final s, ultima voz s
    with io.open(os.path.join(sub, 'metadata.jsonl'), 'w', encoding='utf-8') as m:
        for nombre, (musica, silencio, ultima) in canciones.items():
            t = np.arange(int(musica * 22050)) / 22050.0
            x = np.concatenate([0.2 * np.sin(2 * np.pi * 220 * t), np.zeros(int(silencio * 22050))]).astype(np.float32)
            subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-f', 'f32le', '-ar', '22050',
                            '-ac', '1', '-i', '-', '-c:a', 'libmp3lame', '-q:a', '4',
                            os.path.join(sub, 'audio', nombre + '.mp3')], input=x.tobytes(), timeout=60)
            versos = [{'start': 1.0, 'end': ultima - 3.0, 'text': 'uno'}, {'start': ultima - 2.0, 'end': ultima, 'text': 'dos'}]
            m.write(json.dumps({'name': nombre, 'language': 'xx', 'genre': 'Pop', 'lines': versos}) + '\n')
    return canciones


def prueba():
    """Con señales hechas aqui: se sabe donde acaba la voz. Y la anotacion, con un Jam-ALT de mentira."""
    import shutil
    import tempfile
    import numpy as np
    r = np.random.default_rng(27)
    casos = []

    def mira(t, ok, sale=''):
        casos.append(bool(ok))
        print('%s  %s%s' % ('OK   ' if ok else 'FALLA', t, '' if ok else '   sale: %s' % (sale,)))
    seg = lambda a: np.arange(int(a * SR)) / float(SR)              # noqa: E731
    musica = 0.1 * r.standard_normal(100 * SR)
    v = np.zeros(100 * SR)
    v[10 * SR:70 * SR] = 0.2 * np.sin(2 * np.pi * 220 * seg(60)) * (np.sin(2 * np.pi * 0.25 * seg(60)) > -0.6)
    v += 0.0005 * r.standard_normal(len(v))                         # lo que se cuela al separar
    m = mide(v, musica)
    mira('la voz acaba en el 70: quedan 30 s, el 30 %', abs(m['fin_voz_s'] - 70) < 0.6 and abs(m['cola_pct'] - 30) < 1, m)
    m = mide(v, musica, muda=10.0)
    mira('el silencio de detras no cuenta: 20 s', abs(m['cola_s'] - 20) < 0.6, m)
    x = v.copy()
    x[int(90 * SR):int(90.05 * SR)] = 0.2
    m = mide(x, musica)
    mira('un chasquido no es voz', abs(m['fin_voz_s'] - 70) < 0.6, m)
    x = v + 0.012 * r.standard_normal(len(v)) * (np.arange(len(v)) > 70 * SR)
    m = mide(x, musica)
    mira('la guitarra que se cuela en la voz, tapada por la de verdad, no es voz', abs(m['fin_voz_s'] - 70) < 0.6, m)
    m = mide(np.zeros(20 * SR), musica[:20 * SR])
    mira('sin voz no se inventa un final', m['cola_s'] is None, m)
    # la anotacion: a deja 8 s sin voz de 20 con sonido (40 %), b 1 de 10 (10 %); el cuantil 0,9 de los dos es 37 %
    tmp = tempfile.mkdtemp(prefix='cola_prueba_')
    try:
        _jamalt_de_mentira(os.path.join(tmp, 'jam-alt'))
        colas = os.path.join(tmp, 'cola_jamalt.json')
        anota(os.path.join(tmp, 'jam-alt'), colas)
        c = json.load(io.open(colas, encoding='utf-8')) if os.path.exists(colas) else {}
        mira('anota: el final sin voz de cada cancion (8 s y 1 s)', len(c) == 2 and abs(c['a']['cola'] - 8.0) < 0.3
             and abs(c['b']['cola'] - 1.0) < 0.3, {k: (v['dura'], v['muda'], v['cola']) for k, v in c.items()})
        mira('anota: el silencio final sale de final.py (2 s y 0 s)', len(c) == 2 and abs(c['a']['muda'] - 2.0) < 0.3
             and c['b']['muda'] < 0.3, {k: v['muda'] for k, v in c.items()})
        mira('y el corte es el cuantil 0,9 de esas canciones (37 %)', c and abs(corte(colas) - 37.0) < 1.5, corte(colas) if c else None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if os.path.exists(COLAS):
        k = corte()
        mira('el corte guardado es el de las canciones reales y no esta en un extremo (%.1f %%)' % k, 5 < k < 60, k)
    print('%d de %d' % (sum(casos), len(casos)))
    return 0 if all(casos) else 1


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    if '--prueba' in sys.argv:
        sys.exit(prueba())
    if '--corte' in sys.argv:
        sys.exit(ensena_corte())
    if '--anota' in sys.argv:
        sys.exit(anota())
    resto = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--separa-validacion' in sys.argv and resto:
        sys.exit(separa_para_validar(resto[0]))
    if '--valida' in sys.argv and resto:
        sys.exit(valida(resto[0]))
    print(__doc__)
    sys.exit(2)
