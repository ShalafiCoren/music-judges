# -*- coding: utf-8 -*-
r"""¿Hay voz? Separa la voz con audio-separator (BS-RoFormer) y mide cuanta energia lleva.

POR QUE NO WHISPER. Sobre musica sin voz, Whisper se inventa frases («¡Suscribete al canal!», «Gracias por ver el
video»). Contar las palabras que transcribe no dice si hay voz.

QUE MIDE, por pista:
    cuota        energia de la voz separada sobre la suma de voz e instrumental
    cuota_max    la misma cuenta en la peor ventana de 5 s: una voz breve colada en una instrumental apenas mueve la
                 cuota total, y esta si
    fin_voz_s, cola_s, cola_pct    la ultima voz, y lo que dura la musica despues (`cola.py`)

COMO SE VALIDA, porque un juez no se cree sin musica real: `--valida` usa MUSDB18 (extractos de 7 s). De cada
cancion trae la MEZCLA y las pistas por separado, asi que hay la misma musica con voz (la mezcla) y sin voz
(bateria, bajo y otros). Si el detector no separa esos dos grupos, no vale. El corte entre «con voz» y «sin voz»
sale de esos datos reales y se guarda en `voz_musdb.json`; `--mide` y `--fichero` lo leen de alli.

Necesita `audio-separator` (y torch; con CUDA va mucho mas rapido). El modelo se baja solo la primera vez a
MUSIC_JUDGES_MODELS. Conviene un entorno aparte del de otros programas que usen torch.

    python -P voz.py --valida
    python -P voz.py --mide <resultados.json>      escribe voz.json al lado
    python -P voz.py --fichero <audio>             el parte de un solo fichero
    python -P voz.py --separa <audio> <carpeta>    voz e instrumental
"""
import glob
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cola                                                         # noqa: E402
import rutas                                                        # noqa: E402
from json_seguro import guarda                                      # noqa: E402

MODELO = 'model_bs_roformer_ep_317_sdr_12.9755.ckpt'
MODELOS = os.path.join(rutas.MODELOS, 'separacion')
MUSDB = rutas.MUSDB
VALIDA = rutas.resultado('voz_musdb.json')
SR = 16000

_SEP = None


def _sep(tmp):
    global _SEP
    from audio_separator.separator import Separator
    if _SEP is None:
        os.makedirs(MODELOS, exist_ok=True)
        _SEP = Separator(output_dir=tmp, output_format='WAV', model_file_dir=MODELOS,
                         log_level=40)
        _SEP.load_model(model_filename=MODELO)
    _SEP.output_dir = tmp
    if getattr(_SEP, 'model_instance', None) is not None:
        _SEP.model_instance.output_dir = tmp
    return _SEP


def _pcm(f):
    import numpy as np
    b = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', f, '-ac', '1', '-ar',
                        str(SR), '-f', 'f32le', '-'], capture_output=True, timeout=300).stdout
    return np.frombuffer(b, dtype=np.float32)


def separa(f, destino):
    """(voz, instrumental): las rutas de las dos pistas de `f`, escritas en `destino`. Una sola copia de la
    separacion: la usan `mide()` y la preparacion de la validacion de `cola.py`."""
    os.makedirs(destino, exist_ok=True)
    salidas = _sep(destino).separate(f)
    rutas_ = [s if os.path.isabs(s) else os.path.join(destino, s) for s in salidas]
    voc = next(r for r in rutas_ if 'vocal' in os.path.basename(r).lower())
    ins = next(r for r in rutas_ if 'instrumental' in os.path.basename(r).lower())
    return voc, ins


def mide(f):
    """{'cuota', 'cuota_max', 'fin_voz_s', 'cola_s', 'cola_pct'} de un fichero de audio."""
    import numpy as np
    tmp = tempfile.mkdtemp(prefix='voz_')
    try:
        voc, ins = separa(f, tmp)
        v, i = _pcm(voc), _pcm(ins)
        n = min(len(v), len(i))
        v, i = v[:n], i[:n]
        ev, ei = float(np.mean(v ** 2)), float(np.mean(i ** 2))
        cuota = ev / (ev + ei) if (ev + ei) else 0.0
        w = 5 * SR
        maxi = 0.0
        for a in range(0, max(1, n - w + 1), w // 2):
            sv, si = float(np.mean(v[a:a + w] ** 2)), float(np.mean(i[a:a + w] ** 2))
            if sv + si > 1e-9:
                maxi = max(maxi, sv / (sv + si))
        import final
        muda = final.mide_senal(final._pcm(f))['cola_muda_s'] or 0.0
        return dict(cola.mide(v, i, muda, SR), cuota=round(cuota, 4), cuota_max=round(maxi, 4))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _rms_db(x):
    import numpy as np
    r = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    return 20 * np.log10(r) if r > 0 else -120.0


def valida(limite=40):
    """Mezcla (con voz) contra acompanamiento (sin voz) de las mismas canciones de MUSDB18."""
    tmp = tempfile.mkdtemp(prefix='musdb_')
    filas = []
    try:
        for f in sorted(glob.glob(os.path.join(MUSDB, '**', '*.stem.mp4'),
                                  recursive=True))[:limite]:
            nombre = os.path.basename(f)[:-len('.stem.mp4')]
            mezcla = os.path.join(tmp, 'mezcla.wav')
            acomp = os.path.join(tmp, 'acomp.wav')
            vref = os.path.join(tmp, 'voz_ref.wav')
            subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', f,
                            '-map', '0:0', mezcla], timeout=120)
            subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', f,
                            '-filter_complex', '[0:1][0:2][0:3]amix=inputs=3:normalize=0',
                            acomp], timeout=120)
            subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', f,
                            '-map', '0:4', vref], timeout=120)
            # la etiqueta sale de la PISTA DE VOZ ORIGINAL: si en estos 7 s esta muda, la mezcla tampoco tiene voz y
            # no cuenta como «con voz»
            voz_db = _rms_db(_pcm(vref))
            m, a = mide(mezcla), mide(acomp)
            filas.append({'cancion': nombre, 'voz_ref_db': round(voz_db, 1), 'mezcla': m,
                          'acomp': a})
            print('%-44s voz %6.1f dB  mezcla %.3f (max %.3f)  sin voz %.3f (max %.3f)'
                  % (nombre[:44], voz_db, m['cuota'], m['cuota_max'], a['cuota'],
                     a['cuota_max']), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not filas:
        print('no hay extractos de MUSDB18 en %s (mira MUSIC_JUDGES_DATA)' % MUSDB)
        return 1
    con = [r['mezcla']['cuota_max'] for r in filas if r['voz_ref_db'] > -40]
    sin = [r['acomp']['cuota_max'] for r in filas]
    res = {'filas': filas, 'con_voz': sorted(con), 'sin_voz': sorted(sin)}
    if con and sin:
        # EL CORTE SALE DE LOS DATOS: entre el mayor «sin voz» y el menor «con voz». Si se solapan, se dice cuantos
        # quedan del lado equivocado, que es la tasa de error real.
        alto_sin, bajo_con = max(sin), min(con)
        corte = (alto_sin + bajo_con) / 2.0 if bajo_con > alto_sin else None
        if corte is None:
            # sin separacion limpia: el corte que menos falla, y cuanto falla
            cands = sorted(set(con + sin))
            mejor = min(cands, key=lambda c: sum(x < c for x in con) + sum(x >= c for x in sin))
            corte = mejor
        res['corte'] = round(corte, 4)
        res['fallos_con_voz'] = sum(1 for x in con if x < corte)
        res['fallos_sin_voz'] = sum(1 for x in sin if x >= corte)
        print('con voz: %d, min %.3f · sin voz: %d, max %.3f · corte %.3f · fallos %d y %d'
              % (len(con), min(con), len(sin), max(sin), corte, res['fallos_con_voz'],
                 res['fallos_sin_voz']))
    guarda(VALIDA, res)
    return 0


def corte_guardado():
    if os.path.exists(VALIDA):
        return json.load(io.open(VALIDA, encoding='utf-8')).get('corte')
    return None


def mide_resultados(ruta):
    """Mide la voz de cada pista de un resultados.json y la escribe en `voz.json`, AL LADO.

    No escribe en resultados.json: dos escritores en un mismo fichero se pisan sin avisar. Quien quiera las dos
    cosas, lee los dos.
    """
    r = json.load(io.open(ruta, encoding='utf-8'))
    corte = corte_guardado()
    destino = os.path.join(os.path.dirname(os.path.abspath(ruta)), 'voz.json')
    viejo = json.load(io.open(destino, encoding='utf-8')) if os.path.exists(destino) else {}
    out = {}
    for clave, e in sorted(r['pistas'].items()):
        f = e.get('fichero')
        if not e.get('ok') or not f or not os.path.exists(f):
            continue
        # LA FIRMA LLEVA LA RECETA: el audio, el modelo, este mismo fichero y `cola.py`. Si cambia cualquiera, se
        # vuelve a separar. El corte no va en la firma: se aplica despues y se recalcula siempre.
        firma = '%s|%d|%s|%s|%s' % (os.path.getmtime(f), os.path.getsize(f), MODELO,
                                    os.path.getmtime(os.path.abspath(__file__)),
                                    os.path.getmtime(os.path.abspath(cola.__file__)))
        antes = viejo.get(clave) or {}
        if antes.get('firma') == firma:
            m = {x: antes[x] for x in ('cuota', 'cuota_max', 'fin_voz_s', 'cola_s', 'cola_pct')}
        else:
            m = mide(f)
        m['firma'] = firma
        m['corte'] = corte
        m['hay_voz'] = (m['cuota_max'] >= corte) if corte is not None else None
        m['corte_cola_pct'] = cola.corte()
        out[clave] = m
        print('%-40s cuota %.3f  max %.3f  %s%s' % (
            clave[:40], m['cuota'], m['cuota_max'], {True: 'CON VOZ', False: 'sin voz', None: '?'}[m['hay_voz']],
            '  acaba con %.0f s sin voz (%.0f %%)' % (m['cola_s'], m['cola_pct']) if m['hay_voz'] and m['cola_s'] is not None else ''),
              flush=True)
    guarda(destino, out)
    print(destino, len(out), 'pistas')
    return 0


def mide_fichero(f):
    m = mide(f)
    m['corte'] = corte_guardado()
    m['hay_voz'] = (m['cuota_max'] >= m['corte']) if m['corte'] is not None else None
    m['corte_cola_pct'] = cola.corte()
    print(json.dumps(m, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    if '--valida' in sys.argv:
        sys.exit(valida())
    if '--mide' in sys.argv:
        sys.exit(mide_resultados(sys.argv[sys.argv.index('--mide') + 1]))
    if '--fichero' in sys.argv:
        sys.exit(mide_fichero(sys.argv[sys.argv.index('--fichero') + 1]))
    if '--separa' in sys.argv:
        i = sys.argv.index('--separa')
        print(json.dumps(separa(sys.argv[i + 1], sys.argv[i + 2])))
        sys.exit(0)
    print(__doc__)
