# -*- coding: utf-8 -*-
r"""Tempo con beat_this (CPJKU, MIT): pulso y compas con una red, no con autocorrelacion.

POR QUE. El estimador clasico de `mide.tempo()` acierta 16 de 30 piezas reales de GuitarSet: en funk y rock da unos
4/3 del tempo, porque confunde el pulso con la subdivision. No se afino contra esas 30 (seria aprenderse el examen):
se probo otra herramienta con la MISMA validacion.

El criterio de acierto es el de `mide.tempo_casa`: a un 4 % de lo pedido, o del doble, la mitad, el triple o el
tercio (Acc2 de MIREX). Una sola copia del criterio para los dos estimadores.

Necesita `beat_this` (y torch). Va en el procesador; con --cuda, en la tarjeta.

    python -P pulso.py --valida                    GuitarSet, 30 piezas
    python -P pulso.py --mide <resultados.json>    escribe pulso.json al lado; el tempo pedido sale de fichas/
    python -P pulso.py --fichero <audio>           el tempo de un solo fichero

`--mide` escribe `pulso.json` al lado de resultados.json y no toca resultados.json: un fichero, un escritor. El
tempo pedido de cada pista sale del campo `bpm` de su ficha, en la carpeta `fichas/` de la tanda (`tanda.py`).
"""
import glob
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rutas                                                        # noqa: E402
from json_seguro import guarda                                      # noqa: E402
from mide import tempo_casa as casa                                 # noqa: E402

GUITARSET = rutas.GUITARSET
VALIDA = rutas.resultado('tempo_guitarset_beatthis.json')
_F2B = None


def _modelo(dispositivo):
    global _F2B
    if _F2B is None:
        from beat_this.inference import File2Beats
        _F2B = File2Beats(checkpoint_path='final0', device=dispositivo, dbn=False)
    return _F2B


def tempo(f, dispositivo='cpu'):
    """(bpm, numero de pulsos). El BPM sale de la mediana del intervalo entre pulsos."""
    import numpy as np
    beats, _ = _modelo(dispositivo)(f)
    if len(beats) < 3:
        return None, len(beats)
    return round(float(60.0 / np.median(np.diff(beats))), 1), len(beats)


def valida(dispositivo='cpu'):
    out = []
    for j in sorted(glob.glob(os.path.join(GUITARSET, '00_*_comp.jams'))):
        d = json.load(io.open(j, encoding='utf-8'))
        ref = [a['data'][0]['value'] for a in d['annotations'] if a['namespace'] == 'tempo']
        wav = j[:-len('.jams')] + '_mic.wav'
        if not ref or not os.path.exists(wav):
            continue
        bpm, n = tempo(wav, dispositivo)
        out.append({'pieza': os.path.basename(wav), 'ref': ref[0], 'medido': bpm,
                    'casa': casa(bpm, ref[0])})
        print('%-34s ref %6.1f  medido %6s  %s' % (out[-1]['pieza'][:34], ref[0], bpm,
                                                  out[-1]['casa']), flush=True)
    if not out:
        print('no hay piezas de GuitarSet en %s (mira MUSIC_JUDGES_DATA)' % GUITARSET)
        return 1
    ex = sum(1 for e in out if e['casa'] == 'exacto')
    oc = sum(1 for e in out if e['casa'] in ('exacto', 'octava'))
    guarda(VALIDA, out)
    print('%d piezas: %d exactas (a un 4 %%) y %d contando doble y mitad' % (len(out), ex, oc))
    return 0


def mide_resultados(ruta, dispositivo='cpu'):
    from tanda import lee_fichas
    r = json.load(io.open(ruta, encoding='utf-8'))
    carpeta = os.path.dirname(os.path.abspath(ruta))
    fichas = lee_fichas(carpeta)
    destino = os.path.join(carpeta, 'pulso.json')
    viejo = json.load(io.open(destino, encoding='utf-8')) if os.path.exists(destino) else {}
    out = {}
    for clave, e in sorted(r['pistas'].items()):
        f = e.get('fichero')
        if not e.get('ok') or not f or not os.path.exists(f):
            continue
        pedido = (fichas.get(e.get('ficha')) or {}).get('bpm')
        # la firma lleva el audio y este fichero; el pedido y el veredicto se recalculan siempre, porque la ficha
        # puede cambiar
        firma = '%s|%d|final0|%s' % (os.path.getmtime(f), os.path.getsize(f),
                                     os.path.getmtime(os.path.abspath(__file__)))
        antes = viejo.get(clave) or {}
        if antes.get('firma') == firma:
            bpm, n = antes['medido'], antes['pulsos']
        else:
            bpm, n = tempo(f, dispositivo)
        out[clave] = {'pedido': pedido, 'medido': bpm, 'pulsos': n, 'casa': casa(bpm, pedido),
                      'firma': firma}
        print('%-40s pedido %-4s medido %-6s %s' % (clave[:40], pedido, bpm,
                                                   out[clave]['casa']), flush=True)
    guarda(destino, out)
    print(destino, len(out), 'pistas')
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    disp = 'cuda' if '--cuda' in sys.argv else 'cpu'
    if '--valida' in sys.argv:
        sys.exit(valida(disp))
    if '--mide' in sys.argv:
        sys.exit(mide_resultados(sys.argv[sys.argv.index('--mide') + 1], dispositivo=disp))
    if '--fichero' in sys.argv:
        bpm, n = tempo(sys.argv[sys.argv.index('--fichero') + 1], disp)
        print(json.dumps({'bpm': bpm, 'pulsos': n}))
        sys.exit(0)
    print(__doc__)
