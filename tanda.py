# -*- coding: utf-8 -*-
r"""Una tanda: la carpeta con las canciones que se van a juzgar, y su `resultados.json`.

Los jueces leen la tanda en este formato:

    <tanda>/resultados.json    {"pistas": {"<clave>": {"fichero": ruta, "ok": true, "ficha": id, "motor": nombre,
                                "semilla": n, "medidas": {"tecnico": {...}, "letra": {...}}}}}
    <tanda>/fichas/<id>.json   lo que se pidio de cada cancion: "duracion" (s), "bpm", "letra", "encargo" y
                               "idioma" (el codigo de Whisper: "es", "en"...; por defecto "es")

y escriben al lado `final.json`, `voz.json` y `pulso.json`; `revision.py` escribe `revision.json`. Cada fichero tiene
un solo escritor. Una ficha sin letra, o con una letra hecha solo de [secciones], es una pieza instrumental.

Este programa hace `resultados.json` desde una carpeta de audios. La clave de cada pista es el nombre del fichero
sin extension. Si el nombre sigue la forma `<ficha>__<motor>__s<semilla>`, de ahi salen la ficha, el motor y la
semilla, y la revision compara entre si las tomas de una misma ficha y motor. Si no, la ficha es el nombre entero.

    python -P tanda.py CARPETA                  lo tecnico de cada audio (ffmpeg) -> resultados.json
    python -P tanda.py CARPETA --letra          ademas la letra, si la ficha la trae (Whisper en la tarjeta)
    python -P tanda.py CARPETA --letra-cpu      lo mismo con oido_cpu.py, en el procesador
    python -P tanda.py --prueba                 una tanda de mentira, de principio a fin, sin modelos
"""
import glob
import io
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from json_seguro import guarda                                      # noqa: E402

AUDIO = ('.mp3', '.wav', '.flac', '.ogg', '.m4a', '.opus')
NOMBRE = re.compile(r'^(?P<ficha>.+?)__(?P<motor>.+)__s(?P<semilla>\d+)$')


def lee_fichas(carpeta):
    """{id: ficha} de `<carpeta>/fichas/*.json`."""
    out = {}
    for f in sorted(glob.glob(os.path.join(carpeta, 'fichas', '*.json'))):
        out[os.path.splitext(os.path.basename(f))[0]] = json.load(io.open(f, encoding='utf-8'))
    return out


def es_instrumental(ficha):
    """Sin letra, o con una letra hecha solo de [secciones]: no se canta."""
    return not re.sub(r'\[[^\]]*\]', '', ficha.get('letra') or '').strip()


def partes(nombre):
    """(ficha, motor, semilla) de un nombre `<ficha>__<motor>__s<semilla>`; si no lo sigue, (nombre, '-', 0)."""
    m = NOMBRE.match(nombre)
    return (m.group('ficha'), m.group('motor'), int(m.group('semilla'))) if m else (nombre, '-', 0)


def hace(carpeta, letra=None):
    """resultados.json de los audios de `carpeta`. `letra`: None, 'tarjeta' o 'procesador'."""
    import mide
    carpeta = os.path.abspath(carpeta)
    fichas = lee_fichas(carpeta)
    pistas = {}
    for f in sorted(os.listdir(carpeta)):
        ruta = os.path.join(carpeta, f)
        base, ext = os.path.splitext(f)
        if ext.lower() not in AUDIO or not os.path.isfile(ruta):
            continue
        ficha, motor, semilla = partes(base)
        e = {'fichero': ruta, 'ok': True, 'ficha': ficha, 'motor': motor, 'semilla': semilla,
             'medidas': {'tecnico': mide.tecnico(ruta)}}
        fi = fichas.get(ficha) or {}
        if letra and fi.get('letra') and not es_instrumental(fi):
            # el codigo de idioma de Whisper ('es', 'en'...): lo entienden los dos reconocedores
            idioma = fi.get('idioma') or 'es'
            if letra == 'tarjeta':
                e['medidas']['letra'] = dict(mide.letra(ruta, fi['letra'], idioma), receta=mide.RECETA)
            else:
                import oido_cpu
                e['medidas']['letra'] = oido_cpu.letra(ruta, fi['letra'], idioma)
        pistas[base] = e
        t = e['medidas']['tecnico']
        print('%-40s ficha %-14s %6.1f s  %s LUFS%s' % (base[:40], ficha[:14], t['segundos'], t['lufs'],
              '  WER %.3f' % e['medidas']['letra']['wer'] if 'letra' in e['medidas'] else ''), flush=True)
    destino = os.path.join(carpeta, 'resultados.json')
    guarda(destino, {'pistas': pistas})
    sin = sorted({e['ficha'] for e in pistas.values()} - set(fichas))
    print('%s: %d pistas%s' % (destino, len(pistas), '; sin ficha: %s' % ', '.join(sin) if sin else ''))
    return 0


def _escribe_wav(ruta, x, sr=22050):
    import wave
    import numpy as np
    with wave.open(ruta, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())


def prueba():
    """Una tanda de mentira, de principio a fin: tanda.py, final.py y revision.py de verdad; voz.json y pulso.json
    escritos a mano, porque sus jueces necesitan modelos. Lo que tiene que salir es conocido."""
    import shutil
    import tempfile
    import numpy as np
    import final
    import revision
    casos = []

    def mira(t, ok, sale=''):
        casos.append(bool(ok))
        print('%s  %s%s' % ('OK   ' if ok else 'FALLA', t, '' if ok else '   sale: %s' % (sale,)))

    tmp = tempfile.mkdtemp(prefix='tanda_prueba_')
    valida_antes = final.VALIDA
    try:
        os.makedirs(os.path.join(tmp, 'fichas'))
        for nombre, ficha in (('cancion', {'duracion': 30, 'bpm': 120, 'letra': '[Verse]\nla luz se apaga'}),
                              ('fondo', {'duracion': 30})):
            with io.open(os.path.join(tmp, 'fichas', nombre + '.json'), 'w', encoding='utf-8') as f:
                json.dump(ficha, f)
        sr = 22050
        t = np.arange(30 * sr) / float(sr)
        musica = 0.3 * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.5 * t))
        apaga = musica.copy()
        apaga[-4 * sr:] *= np.logspace(0, -3, 4 * sr)
        _escribe_wav(os.path.join(tmp, 'cancion__a__s1.wav'), musica)          # se corta en seco
        _escribe_wav(os.path.join(tmp, 'cancion__a__s2.wav'), apaga)           # acaba bien
        _escribe_wav(os.path.join(tmp, 'fondo.wav'), musica)                   # se corta en seco
        _escribe_wav(os.path.join(tmp, 'suelta.wav'), musica)                  # sin ficha
        hace(tmp)
        r = json.load(io.open(os.path.join(tmp, 'resultados.json'), encoding='utf-8'))['pistas']
        mira('tanda: cuatro pistas, con ficha, motor y semilla sacados del nombre',
             sorted(r) == ['cancion__a__s1', 'cancion__a__s2', 'fondo', 'suelta']
             and (r['cancion__a__s2']['ficha'], r['cancion__a__s2']['motor'], r['cancion__a__s2']['semilla']) == ('cancion', 'a', 2)
             and (r['fondo']['ficha'], r['fondo']['motor'], r['fondo']['semilla']) == ('fondo', '-', 0),
             {k: (v['ficha'], v['motor'], v['semilla']) for k, v in r.items()})
        mira('tanda: lo tecnico, 30 s cada una', all(abs(v['medidas']['tecnico']['segundos'] - 30) < 0.1 for v in r.values()))
        # el juez de finales, de verdad, con un corte guardado en una validacion de mentira
        final.VALIDA = os.path.join(tmp, os.path.basename(valida_antes))
        guarda(final.VALIDA, {'corte_db': -11.2})
        final.mide_resultados(os.path.join(tmp, 'resultados.json'))
        fj = json.load(io.open(os.path.join(tmp, 'final.json'), encoding='utf-8'))
        mira('final: las cortadas se ven cortadas y la que se apaga no',
             (fj['cancion__a__s1']['cortado'], fj['cancion__a__s2']['cortado'], fj['fondo']['cortado']) == (True, False, True),
             {k: (v['final_db'], v['cortado']) for k, v in fj.items()})
        # voz y tempo, como los escribirian voz.py y pulso.py
        canta = {'hay_voz': True, 'cuota_max': 0.4, 'corte': 0.0031, 'cola_s': 1.0, 'cola_pct': 3.3, 'corte_cola_pct': 15.2}
        guarda(os.path.join(tmp, 'voz.json'), {'cancion__a__s1': canta, 'cancion__a__s2': canta,
                                               'fondo': {'hay_voz': False, 'cuota_max': 0.0, 'corte': 0.0031, 'cola_s': None,
                                                         'cola_pct': None, 'corte_cola_pct': 15.2}})
        guarda(os.path.join(tmp, 'pulso.json'), {'cancion__a__s1': {'casa': 'exacto', 'medido': 120.0},
                                                 'cancion__a__s2': {'casa': 'exacto', 'medido': 120.0}})
        out, _ = revision.revisa(tmp)
        p = out['pistas']
        mira('revision: las tres con ficha pasan; las cortadas, con su aviso',
             all(p[k]['pasa'] for k in ('cancion__a__s1', 'cancion__a__s2', 'fondo'))
             and p['cancion__a__s1']['avisos'] and p['fondo']['avisos'] and not p['cancion__a__s2']['avisos'],
             {k: (v['pasa'], v['fallos'], v['avisos']) for k, v in p.items()})
        eleg = {(e['ficha'], e['motor']): e['clave'] for e in out['elegidas']}
        mira('revision: de la cancion se entrega la toma que acaba bien', eleg.get(('cancion', 'a')) == 'cancion__a__s2', eleg)
        mira('revision: del fondo, que solo se corta, se pide otra toma con la semilla 1',
             out['repetir'] == [{'ficha': 'fondo', 'motor': '-', 'semilla': 1}], out['repetir'])
        mira('revision: la pista sin ficha no se revisa, y se dice', out['sin_ficha'] == ['suelta'], out['sin_ficha'])
    finally:
        final.VALIDA = valida_antes
        shutil.rmtree(tmp, ignore_errors=True)
    print('%d de %d' % (sum(casos), len(casos)))
    return 0 if all(casos) else 1


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    if '--prueba' in sys.argv:
        sys.exit(prueba())
    resto = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not resto or not os.path.isdir(resto[0]):
        print(__doc__)
        sys.exit(2)
    sys.exit(hace(resto[0], 'tarjeta' if '--letra' in sys.argv else 'procesador' if '--letra-cpu' in sys.argv else None))
