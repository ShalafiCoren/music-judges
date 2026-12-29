# -*- coding: utf-8 -*-
r"""El Whisper de `mide.py`, en el procesador y con dos hilos: para medir la letra sin tarjeta.

Es el mismo modelo, large-v3-turbo, en int8 con CTranslate2 (faster-whisper). Los filtros contra la repeticion son
los de `mide.DECODIFICA`: sin arrastrar el texto anterior, con caida de temperatura y con umbral de no-voz. La cuenta
del WER es la de `mide.compara`: una sola, para que los numeros se puedan comparar.

El modelo sale de MUSIC_JUDGES_WHISPER_CPU: un nombre que faster-whisper sabe bajar (por defecto large-v3-turbo) o la
carpeta de un modelo ya convertido.

    python -P oido_cpu.py cancion.flac [es]          lo que se canta, frase a frase
    python -P oido_cpu.py --compara-jamalt [N]       las N primeras canciones de Jam-ALT (por defecto 5), contra lo
                                                     que oyo el Whisper de la tarjeta en `mide.py --real`
"""
import io
import json
import os
import sys

for _v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_v, '2')

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import mide                                                         # noqa: E402
import rutas                                                        # noqa: E402
from pcm import pcm                                                 # noqa: E402

MODELO = rutas.WHISPER_CPU
_M = None


def frases(f, idioma='es', rapido=False):
    """[{'t0', 't1', 'texto'}] de lo que se canta en `f`, que puede ser una ruta o audio a 16 kHz.
    `rapido` no repite los tramos dudosos: es para buscar donde se canta, no para medir la letra."""
    global _M
    if _M is None:
        from faster_whisper import WhisperModel
        _M = WhisperModel(MODELO, device='cpu', compute_type='int8', cpu_threads=2)
    # el audio lo lee ffmpeg con el lector comun: no depende del lector que traiga faster-whisper
    x = pcm(f, 16000) if isinstance(f, str) else f
    seg, _ = _M.transcribe(x, language=idioma, beam_size=1, condition_on_previous_text=False,
                           temperature=0.0 if rapido else mide.DECODIFICA['secuencial']['temperature'],
                           max_new_tokens=120 if rapido else None,
                           log_prob_threshold=-1.0, no_speech_threshold=0.6)
    tr = [{'timestamp': (s.start, s.end), 'text': s.text.strip()} for s in seg if s.text.strip()]
    return [{'t0': c['timestamp'][0], 't1': c['timestamp'][1], 'texto': c['text']} for c in mide.sin_eco_final(tr)]


def letra(f, pedida, idioma='es'):
    """Lo mismo que `mide.letra`: WER, CER y palabras de la letra que se oyen."""
    oida = ' '.join(x['texto'] for x in frases(f, idioma))
    return dict(mide.compara(pedida, oida), transcripcion=oida, bucle=mide.bucle(oida), alucina=mide.alucina(oida),
                modo='procesador')


def compara_jamalt(n=5):
    """Las mismas canciones con los dos oidos: este y el de la tarjeta, que se valido con Jam-ALT (`mide.py --real`).
    Pasa si la mayor diferencia de WER por cancion es 0,06 o menos."""
    if not os.path.exists(mide.REAL_SALIDA):
        print('falta %s: corre antes mide.py --real' % mide.REAL_SALIDA)
        return 2
    tarjeta = json.load(io.open(mide.REAL_SALIDA, encoding='utf-8'))
    filas = [json.loads(ln) for ln in io.open(os.path.join(mide.JAM_ALT_ES, 'metadata.jsonl'), encoding='utf-8')
             if ln.strip()]
    difs = []
    for fila in [x for x in filas if x['name'] in tarjeta][:n]:
        f = os.path.join(mide.JAM_ALT_ES, 'audio', fila['name'] + '.mp3')
        a, b = tarjeta[fila['name']]['letra'], letra(f, fila['text'])
        difs.append(abs(a['wer'] - b['wer']))
        print('%-44s tarjeta %.3f   procesador %.3f' % (fila['name'][:44], a['wer'], b['wer']), flush=True)
    if not difs:
        print('ninguna cancion en comun con %s' % mide.REAL_SALIDA)
        return 2
    ok = max(difs) <= 0.06
    print('%s  la mayor diferencia es %.3f' % ('OK   ' if ok else 'FALLA', max(difs)))
    return 0 if ok else 1


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--compara-jamalt' in sys.argv:
        sys.exit(compara_jamalt(int(a[0]) if a else 5))
    if not a:
        print(__doc__)
        sys.exit(2)
    for x in frases(a[0], a[1] if len(a) > 1 else 'es'):
        print('%7.2f %7.2f  %s' % (x['t0'], x['t1'], x['texto']))
