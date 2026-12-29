# -*- coding: utf-8 -*-
r"""Lo que se puede MEDIR de una cancion generada, sin oirla.

Esto mide lo que tiene respuesta fisica o textual, y nada mas:

    tecnico(f)        duracion, sonoridad integrada (LUFS), pico verdadero (dBTP), silencio, nivel del ultimo
                      segundo (un corte seco deja la cola alta)
    letra(f, pedida)  transcribe la voz con Whisper large-v3-turbo y la compara con la letra pedida: WER, CER y
                      cuantas palabras de la letra aparecen
    tempo(f)          el estimador clasico de tempo, sin modelo. Es la linea base: el juez de tempo es pulso.py

LO QUE NO MIDE: si la musica es buena. Eso lo dice quien escucha.

LA LETRA SE MIDE SOBRE LA MEZCLA, sin separar la voz. Es una medida PEOR que la de los papers (separan antes), asi
que sirve para COMPARAR motores entre si en las mismas condiciones. La vara para leer el WER de una cancion
generada es el de canciones reales bien cantadas: `--real`, con Jam-ALT.

EL MEDIDOR DE LETRA TIENE CONTROLES (`--prueba`), porque un medidor que no ha visto el fallo no prueba su ausencia:

    1. voz sintetica (es-ES) leyendo la letra                       -> WER bajo
    2. la misma voz MEZCLADA con una pista instrumental, en seis niveles -> el WER sube con la musica
    3. la pista instrumental sola                                   -> casi nada reconocido
    4. la voz de 1 comparada con OTRA letra                         -> WER alto

Se afirma el ORDEN, no un umbral inventado.

Lo tecnico solo necesita ffmpeg y ffprobe. La letra necesita torch, transformers y una tarjeta con CUDA (en el
procesador: oido_cpu.py). El control de letra usa la voz sintetica de Windows.

    python -P mide.py <audio> [--letra fichero.txt]     el parte de un fichero
    python -P mide.py --real                            la letra contra las 20 canciones en español de Jam-ALT
    python -P mide.py --real-de=<transcripciones.json>  el WER de otro reconocedor, con la misma cuenta
    python -P mide.py --real-tempo                      el tempo clasico contra GuitarSet
    python -P mide.py --prueba <instrumental>           los controles de la letra (Windows, tarjeta)
    python -P mide.py --prueba-cuentas                  las cuentas, sin modelo ni datos
"""
import io
import json
import os
import re
import subprocess
import sys
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import rutas                                                        # noqa: E402
from json_seguro import guarda                                      # noqa: E402

WHISPER = rutas.WHISPER
VOZ_SINTETICA = os.environ.get('MUSIC_JUDGES_TTS_VOZ') or 'Microsoft Helena Desktop'
GUITARSET = rutas.GUITARSET
JAM_ALT_ES = rutas.JAMALT_ES
REAL_SALIDA = rutas.resultado('jam_alt_es.json')
TEMPO_SALIDA = rutas.resultado('tempo_guitarset.json')
# Whisper large-v3 con el idioma forzado, sobre estas mismas 20 canciones (arXiv 2408.06370)
WER_PUBLICADO = 0.224


def _ff(args, timeout=600):
    return subprocess.run(['ffmpeg', '-hide_banner', '-nostats'] + args,
                          capture_output=True, text=True, errors='replace',
                          timeout=timeout)


def duracion(f):
    o = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'format=duration:stream=sample_rate,channels', '-of', 'json', f],
                       capture_output=True, text=True, timeout=60).stdout
    d = json.loads(o or '{}')
    st = (d.get('streams') or [{}])[0]
    return (round(float(d.get('format', {}).get('duration') or 0), 2),
            int(st.get('sample_rate') or 0), int(st.get('channels') or 0))


def tecnico(f):
    """Lo fisico. Ningun veredicto: los numeros, y el pico por encima de 0 dBTP como unico defecto con definicion
    fisica (recorte al convertir)."""
    d = {}
    d['segundos'], d['hz'], d['canales'] = duracion(f)
    r = _ff(['-i', f, '-af', 'ebur128=peak=true', '-f', 'null', '-'])
    resumen = r.stderr.split('Summary:')[-1]
    m = re.search(r'I:\s+(-?[\d.]+)\s+LUFS', resumen)
    d['lufs'] = float(m.group(1)) if m else None
    m = re.search(r'LRA:\s+(-?[\d.]+)\s+LU', resumen)
    d['lra'] = float(m.group(1)) if m else None
    m = re.search(r'Peak:\s+(-?[\d.]+|-inf)\s+dBFS', resumen)
    d['pico_dbtp'] = (float(m.group(1)) if m and m.group(1) != '-inf' else None)
    r = _ff(['-i', f, '-af', 'silencedetect=noise=-45dB:d=0.5', '-f', 'null', '-'])
    mudo, inicio = 0.0, 0.0
    for ln in r.stderr.splitlines():
        if 'silence_duration' in ln:
            mudo += float(ln.split('silence_duration:')[-1].strip())
        m = re.search(r'silence_end:\s+([\d.]+)\s+\|\s+silence_duration:\s+([\d.]+)', ln)
        if m and abs(float(m.group(1)) - float(m.group(2))) < 0.05:
            inicio = float(m.group(2))          # el silencio que empieza en el segundo 0
    d['silencio_pct'] = round(mudo / d['segundos'] * 100, 1) if d['segundos'] else None
    d['silencio_inicio_s'] = round(inicio, 2)
    r = _ff(['-sseof', '-1', '-i', f, '-af', 'astats=measure_overall=RMS_level',
             '-f', 'null', '-'])
    m = re.findall(r'RMS level dB:\s+(-?[\d.]+|-inf)', r.stderr)
    d['ultimo_segundo_db'] = (float(m[-1]) if m and m[-1] != '-inf' else None)
    d['recorta'] = d['pico_dbtp'] is not None and d['pico_dbtp'] > 0.0
    return d


def tempo(f):
    """BPM estimado: envolvente de ataques (flujo espectral) y su autocorrelacion, con una preferencia suave por 120
    BPM, como el estimador clasico de librosa. Sin modelo.

    Devuelve (bpm, segundo candidato). Se valida con `--real-tempo` contra las 30 piezas de GuitarSet, que traen el
    tempo anotado por personas: un medidor no se cree sin eso.
    """
    import numpy as np
    sr, n, hop = 22050, 2048, 512
    b = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', f, '-ac', '1', '-ar',
                        str(sr), '-f', 'f32le', '-'], capture_output=True, timeout=300).stdout
    x = np.frombuffer(b, dtype=np.float32)
    if len(x) < n * 4:
        return None, None
    v = np.hanning(n)
    marcos = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * v
    mag = np.log1p(1000 * np.abs(np.fft.rfft(marcos, axis=1)))
    flujo = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    fps = sr / float(hop)
    k = int(fps)                                   # media movil de un segundo
    flujo = np.maximum(0, flujo - np.convolve(flujo, np.ones(k) / k, mode='same'))
    flujo -= flujo.mean()
    ac = np.correlate(flujo, flujo, mode='full')[len(flujo) - 1:]
    ac /= ac[0] if ac[0] else 1
    bpms = np.arange(60.0, 200.5, 0.5)
    lags = 60.0 * fps / bpms
    val = np.interp(lags, np.arange(len(ac)), ac)
    previa = np.exp(-0.5 * (np.log2(bpms / 120.0) / 1.0) ** 2)
    puntua = val * previa
    orden = np.argsort(puntua)[::-1]
    primero = bpms[orden[0]]
    segundo = next((bpms[i] for i in orden[1:] if abs(bpms[i] - primero) > 4), None)
    return float(primero), (float(segundo) if segundo is not None else None)


def tempo_casa(medido, pedido):
    """'exacto' si cae a un 4 %; 'octava' si cae a un 4 % del doble, la mitad, el triple o el tercio (lo que MIREX
    llama Acc2); 'fuera' si no. Es el criterio estandar, no uno propio. Lo usa tambien pulso.py."""
    if not medido or not pedido:
        return None
    if abs(medido - pedido) <= 0.04 * pedido:
        return 'exacto'
    for m in (2.0, 0.5, 3.0, 1 / 3.0):
        if abs(medido - pedido * m) <= 0.04 * pedido * m:
            return 'octava'
    return 'fuera'


def real_tempo():
    """El medidor de tempo contra GuitarSet: 30 piezas con el tempo anotado por personas."""
    import glob
    out = []
    for j in sorted(glob.glob(os.path.join(GUITARSET, '00_*_comp.jams'))):
        d = json.load(io.open(j, encoding='utf-8'))
        ref = [a['data'][0]['value'] for a in d['annotations'] if a['namespace'] == 'tempo']
        wav = j[:-len('.jams')] + '_mic.wav'
        if not ref or not os.path.exists(wav):
            continue
        bpm, otro = tempo(wav)
        out.append({'pieza': os.path.basename(wav), 'ref': ref[0], 'medido': bpm,
                    'segundo': otro, 'casa': tempo_casa(bpm, ref[0])})
        print('%-34s ref %6.1f  medido %6.1f  %s' % (out[-1]['pieza'][:34], ref[0], bpm,
                                                    out[-1]['casa']), flush=True)
    if not out:
        print('no hay piezas de GuitarSet en %s (mira MUSIC_JUDGES_DATA)' % GUITARSET)
        return 1
    ex = sum(1 for e in out if e['casa'] == 'exacto')
    oc = sum(1 for e in out if e['casa'] in ('exacto', 'octava'))
    guarda(TEMPO_SALIDA, out)
    print('%d piezas: %d exactas (a un 4 %%) y %d contando doble y mitad' % (len(out), ex, oc))
    return 0


# ---------------------------------------------------------------- la letra

def normaliza(t):
    """minusculas, sin tildes, sin signos, sin [secciones] ni (coros)."""
    t = re.sub(r'\[[^\]]*\]', ' ', t or '')
    t = t.replace('(', ' ').replace(')', ' ')
    t = unicodedata.normalize('NFD', t.lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r"[^a-z0-9ñ' ]+", ' ', t.replace('\n', ' '))
    return re.sub(r'\s+', ' ', t).strip()


def _lev(a, b):
    """Distancia de edicion entre dos secuencias (palabras o caracteres)."""
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def compara(pedida, oida):
    """WER, CER y la fraccion de palabras distintas de la letra (4+ letras) que aparecen en lo transcrito. La ultima
    aguanta que el motor repita o salte un estribillo."""
    p, o = normaliza(pedida), normaliza(oida)
    pw, ow = p.split(), o.split()
    wer = _lev(pw, ow) / max(len(pw), 1)
    cer = _lev(p, o) / max(len(p), 1)
    distintas = {w for w in pw if len(w) >= 4}
    vistas = {w for w in ow if len(w) >= 4}
    rec = len(distintas & vistas) / max(len(distintas), 1)
    return {'wer': round(wer, 3), 'cer': round(cer, 3), 'palabras_letra': round(rec, 3),
            'n_pedidas': len(pw), 'n_oidas': len(ow)}


_ASR = None


def _asr():
    global _ASR
    if _ASR is None:
        import torch
        from transformers import (WhisperForConditionalGeneration, WhisperProcessor,
                                  pipeline)
        proc = WhisperProcessor.from_pretrained(WHISPER)
        mod = WhisperForConditionalGeneration.from_pretrained(
            WHISPER, dtype=torch.float16).to('cuda')
        _ASR = pipeline('automatic-speech-recognition', model=mod,
                        tokenizer=proc.tokenizer,
                        feature_extractor=proc.feature_extractor, device='cuda',
                        dtype=torch.float16)
    return _ASR


# COMO SE DECODIFICA, Y POR QUE. La primera version troceaba en ventanas de 30 s (`chunk_length_s=30`). Contra las 20
# canciones reales de Jam-ALT dio un WER de conjunto de 0,438, el doble del 0,224 publicado. No era el modelo: eran
# BUCLES de Whisper —«musica» 163 veces, «oh, oh» 330, «coronavirus» 630—, igual en canciones reales que en las
# generadas.
#
# 'secuencial' es la decodificacion larga de Whisper con sus filtros contra la repeticion: umbral de compresion, caida
# de temperatura y umbral de no-voz, sin arrastrar el texto anterior. 'trozos' queda para comparar.
DECODIFICA = {
    'secuencial': {'condition_on_prev_tokens': False, 'compression_ratio_threshold': 1.35,
                   'temperature': (0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
                   'logprob_threshold': -1.0, 'no_speech_threshold': 0.6},
    'trozos': None,
}


# LA RECETA VA CON CADA MEDIDA. Quien guarde medidas de letra guarda tambien esta receta, y rehace las que lleven
# otra: si la decodificacion cambia, las medidas viejas no se pueden comparar con las nuevas.
RECETA = 'whisper-large-v3-turbo/secuencial/sin-eco-final/v3'


def bucle(t):
    """La racha mas larga de un mismo grupo de 1 a 4 palabras repetido seguido.

    Una letra real repite «oh, oh» cuatro o seis veces; un bucle de Whisper, cientos.
    """
    w = re.findall(r"\w+", (t or '').lower())
    mejor = (0, '')
    for n in (1, 2, 3, 4):
        i = 0
        while i + n <= len(w):
            g, k = w[i:i + n], 1
            while w[i + k * n:i + (k + 1) * n] == g:
                k += 1
            if k > mejor[0]:
                mejor = (k, ' '.join(g))
            i += n * k if k > 1 else 1
    return mejor


def _audio16k(f):
    """El audio de `f` en mono a 16 kHz, como lo pide Whisper."""
    import numpy as np
    pcm = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', f, '-ac', '1',
                          '-ar', '16000', '-f', 'f32le', '-'],
                         capture_output=True, timeout=600).stdout
    return np.frombuffer(pcm, dtype=np.float32).copy()


def _oye(f, idioma, modo):
    """La salida de Whisper sobre `f`, tal cual: texto y, en modo secuencial, sus trozos."""
    audio = _audio16k(f)
    base = {'language': idioma, 'task': 'transcribe'}
    if DECODIFICA[modo] is None:
        return _asr()({'raw': audio, 'sampling_rate': 16000}, chunk_length_s=30,
                      batch_size=8, generate_kwargs=base)
    return _asr()({'raw': audio, 'sampling_rate': 16000}, return_timestamps=True,
                  generate_kwargs=dict(base, **DECODIFICA[modo]))


def transcribe(f, idioma='spanish', modo='secuencial'):
    out = _oye(f, idioma, modo)
    if DECODIFICA[modo] is not None:
        tr = out.get('chunks') or []
        if tr:
            return ' '.join(c.get('text', '').strip() for c in sin_eco_final(tr)).strip()
    return (out.get('text') or '').strip()


def sin_eco_final(trozos):
    """Quita el ULTIMO trozo si es un eco del anterior: dura 1,5 s o menos y su texto ya esta dentro del trozo
    anterior.

    Tras la voz quedan unos segundos de musica, y la decodificacion secuencial puede escribir ahi otra vez la ultima
    frase. Son palabras de error en una transcripcion perfecta. La regla es estrecha a proposito: solo el ultimo
    trozo y solo si es corto, para no quitar un estribillo repetido de verdad.
    """
    if len(trozos) < 2:
        return trozos
    ult, ant = trozos[-1], trozos[-2]
    t0, t1 = (ult.get('timestamp') or (None, None))
    corto = t0 is not None and t1 is not None and (t1 - t0) <= 1.5
    eco = normaliza(ult.get('text', '')) and normaliza(ult.get('text', '')) in normaliza(
        ant.get('text', ''))
    return trozos[:-1] if (corto and eco) else trozos


def letra(f, pedida, idioma='spanish', modo='secuencial'):
    oida = transcribe(f, idioma, modo)
    d = compara(pedida, oida)
    d['transcripcion'] = oida
    d['bucle'] = bucle(oida)
    d['alucina'] = alucina(oida)
    d['modo'] = modo
    return d


# ---------------------------------------------------------------- controles

LETRA_CONTROL = (u'[Verse]\nEl tren se aleja de la estación\nla luz del sol se apaga en el '
                 u'cristal\nguardo tu nombre en el corazón\ny el viento canta un viejo '
                 u'final\n\n[Chorus]\nCorre conmigo hasta el amanecer\nno mires atrás, no '
                 u'hay nada que perder')
OTRA_LETRA = (u'Las montañas duermen bajo la nieve\ny los barcos vuelven al puerto gris\n'
              u'nadie sabe cuándo llega la primavera')


def _spearman(x, y):
    """Correlacion de rangos, sin dependencias. Empates con el rango medio."""
    def rangos(v):
        orden = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[orden[j + 1]] == v[orden[i]]:
                j += 1
            for k in range(i, j + 1):
                r[orden[k]] = (i + j) / 2.0 + 1
            i = j + 1
        return r
    rx, ry = rangos(x), rangos(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else 0.0


# FRASES QUE WHISPER SE INVENTA SOBRE MUSICA SIN VOZ, vistas en instrumentales generadas y en canciones reales. No se
# borran de la transcripcion —una cancion puede decir «gracias»—: se marcan, para no leerlas como voz.
ALUCINACIONES = ('suscribete al canal', 'sincronizacion', 'gracias por ver el video',
                 'subtitulos realizados', 'amara org')


def alucina(t):
    n = normaliza(t)
    return [a for a in ALUCINACIONES if a in n]


def habla(texto, wav):
    """Voz sintetica de Windows (por defecto, Microsoft Helena, es-ES) a un WAV. Otra voz: MUSIC_JUDGES_TTS_VOZ."""
    txt = wav + '.txt'
    # sin [secciones], pero CON tildes y signos: la voz tiene que leerla como se escribe
    io.open(txt, 'w', encoding='utf-8').write(re.sub(r'\[[^\]]*\]', '', texto).strip())
    ps = ("Add-Type -AssemblyName System.Speech; "
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.SelectVoice('%s'); "
          "$s.SetOutputToWaveFile('%s'); "
          "$s.Speak([IO.File]::ReadAllText('%s', [Text.Encoding]::UTF8)); "
          "$s.Dispose()" % (VOZ_SINTETICA, wav, txt))
    subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True,
                   timeout=180)
    return os.path.exists(wav)


def prueba(instrumental):
    """Los controles del medidor de letra. `instrumental`: una pista sin voz, de unos 30 s o mas."""
    if not instrumental or not os.path.exists(instrumental):
        print('uso: mide.py --prueba <pista instrumental sin voz>')
        return 2
    d = rutas.resultado('controles_letra')
    os.makedirs(d, exist_ok=True)
    voz = os.path.join(d, 'voz_sintetica.wav')
    casos, res = [], {}
    if not habla(LETRA_CONTROL, voz):
        print('FALLA  no pude sintetizar la voz de control')
        return 1
    # UNA ESCALERA, NO UNA PAREJA. Con una sola mezcla (musica a -4 dB) Whisper la transcribia entera: no podia
    # ensenar si el medidor se degrada. Con dos (-4 y +10), la facil llego a salir PEOR que la dificil por una frase
    # repetida. Una pareja se da la vuelta por un error suelto. Seis escalones: lo que se exige es la TENDENCIA.
    escalones = (-10, -4, 0, 4, 8, 12)
    for db in escalones:
        salida = os.path.join(d, 'voz_musica_%+ddB.wav' % db)
        _ff(['-y', '-i', voz, '-i', instrumental, '-filter_complex',
             '[1:a]volume=%ddB[m];[0:a][m]amix=inputs=2:duration=first:normalize=0'
             % db, '-ar', '44100', salida])
        res['2_musica_%+ddB' % db] = letra(salida, LETRA_CONTROL)
    res['1_voz'] = letra(voz, LETRA_CONTROL)
    res['3_solo_musica'] = letra(instrumental, LETRA_CONTROL)
    res['4_otra_letra'] = compara(OTRA_LETRA, res['1_voz']['transcripcion'])
    for k, v in sorted(res.items()):
        print('%-18s WER %.3f  CER %.3f  palabras %.3f  «%s»'
              % (k, v['wer'], v['cer'], v['palabras_letra'],
                 (v.get('transcripcion') or '')[:90]))
    w = {k: v['wer'] for k, v in res.items()}
    p = {k: v['palabras_letra'] for k, v in res.items()}
    serie = [w['2_musica_%+ddB' % db] for db in escalones]
    rho = _spearman(list(escalones), serie)
    # SE AFIRMA UN ORDEN, NO UN UMBRAL: los dos escalones con mas musica se entienden peor que los dos con menos. La
    # Spearman se imprime para leerla; no decide.
    casos.append(('el WER sube con la musica: arriba %.3f > abajo %.3f (Spearman %.2f)'
                  % ((serie[-1] + serie[-2]) / 2, (serie[0] + serie[1]) / 2, rho),
                  (serie[-1] + serie[-2]) > (serie[0] + serie[1])))
    casos.append(('con la musica 12 dB encima se entiende peor que la voz sola',
                  serie[-1] > w['1_voz']))
    casos.append(('aun asi se entiende mas que la musica sola',
                  serie[-1] < w['3_solo_musica']
                  or p['2_musica_+12dB'] > p['3_solo_musica']))
    casos.append(('la musica sola no «contiene» la letra',
                  p['3_solo_musica'] < p['2_musica_-10dB']))
    casos.append(('contra otra letra el WER sube', w['1_voz'] < w['4_otra_letra']))
    guarda(os.path.join(d, 'controles.json'), res)
    for t, ok in casos:
        print('%s  %s' % ('OK   ' if ok else 'FALLA', t))
    bien = sum(1 for _, ok in casos if ok)
    print('%d de %d' % (bien, len(casos)))
    return 0 if bien == len(casos) else 1


def _metronomo(ruta, bpm, segundos=30, sr=22050):
    """Un WAV con un golpe corto en cada pulso. El tempo de verdad es `bpm`."""
    import wave
    import numpy as np
    x = np.zeros(int(segundos * sr), np.float32)
    golpe = (np.exp(-np.arange(int(0.03 * sr)) / (0.005 * sr)) * np.sin(2 * np.pi * 1000 * np.arange(int(0.03 * sr)) / sr))
    for t in np.arange(0, segundos - 0.05, 60.0 / bpm):
        i = int(t * sr)
        x[i:i + len(golpe)] += golpe.astype(np.float32)
    with wave.open(ruta, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767 * 0.5).astype('<i2').tobytes())


def prueba_cuentas():
    """Las cuentas que no necesitan modelo: WER, normalizacion, bucles, eco final, alucinaciones y tempo."""
    import shutil
    import tempfile
    casos = []

    def mira(t, ok, sale=''):
        casos.append(bool(ok))
        print('%s  %s%s' % ('OK   ' if ok else 'FALLA', t, '' if ok else '   sale: %s' % (sale,)))

    mira('normaliza: sin secciones, tildes ni signos', normaliza('[Verse]\nCanción (coro) ¡Ñandú!') == 'cancion coro nandu',
         normaliza('[Verse]\nCanción (coro) ¡Ñandú!'))
    mira('WER 0 con la misma letra, aunque cambien tildes y mayusculas',
         compara('El tren se aleja', 'el tren se aléja')['wer'] == 0.0)
    c = compara('el tren se aleja', 'el tren se va')
    mira('una palabra cambiada de cuatro: WER 0,25', c['wer'] == 0.25, c)
    c = compara('el tren se aleja', '')
    mira('nada oido: WER 1 y ninguna palabra de la letra', c['wer'] == 1.0 and c['palabras_letra'] == 0.0, c)
    mira('bucle: la racha mas larga', bucle('oh ' * 8)[0] == 8 and bucle('la vida es bella')[0] == 1,
         (bucle('oh ' * 8), bucle('la vida es bella')))
    eco = [{'timestamp': (0.0, 5.0), 'text': 'no hay nada que perder'}, {'timestamp': (5.0, 6.0), 'text': 'nada que perder'}]
    mira('el eco corto del final se quita', len(sin_eco_final(eco)) == 1)
    largo = [eco[0], {'timestamp': (5.0, 9.0), 'text': 'nada que perder'}]
    mira('un estribillo largo repetido se queda', len(sin_eco_final(largo)) == 2)
    mira('las frases que Whisper se inventa se marcan', alucina('¡Suscríbete al canal!') == ['suscribete al canal'])
    mira('tempo_casa: exacto, octava, fuera y sin dato',
         [tempo_casa(121, 120), tempo_casa(240, 120), tempo_casa(150, 120), tempo_casa(None, 120)]
         == ['exacto', 'octava', 'fuera', None])
    tmp = tempfile.mkdtemp(prefix='mide_prueba_')
    try:
        for bpm in (90, 140):
            ruta = os.path.join(tmp, 'metronomo_%d.wav' % bpm)
            _metronomo(ruta, bpm)
            medido, _ = tempo(ruta)
            mira('el tempo clasico encuentra un metronomo a %d BPM' % bpm, tempo_casa(medido, bpm) == 'exacto', medido)
        t = tecnico(os.path.join(tmp, 'metronomo_90.wav'))
        mira('tecnico: dura 30 s y tiene sonoridad', abs(t['segundos'] - 30.0) < 0.1 and t['lufs'] is not None, t)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('%d de %d' % (sum(casos), len(casos)))
    return 0 if all(casos) else 1


def real():
    """El medidor contra MUSICA REAL con la letra conocida: las 20 canciones en español de Jam-ALT, revisadas a mano.

    Dos cosas salen de aqui. Una: si este medidor da lo mismo que lo publicado sobre las mismas canciones, mide lo
    que dice medir. Otra: cuanto WER tiene una cancion REAL bien cantada; esa es la vara para leer el WER de una
    cancion generada, en vez de un umbral inventado.
    """
    meta = os.path.join(JAM_ALT_ES, 'metadata.jsonl')
    if not os.path.exists(meta):
        print('falta %s (mira MUSIC_JUDGES_DATA)' % meta)
        return 1
    filas = [json.loads(ln) for ln in io.open(meta, encoding='utf-8') if ln.strip()]
    out = {}
    for fila in filas:
        f = os.path.join(JAM_ALT_ES, 'audio', fila['name'] + '.mp3')
        if not os.path.exists(f):
            print('falta el audio de', fila['name'])
            continue
        d = {'tecnico': tecnico(f), 'letra': letra(f, fila['text']), 'receta': RECETA}
        out[fila['name']] = d
        print('%-46s WER %.3f  palabras %.3f  bucle %3d  %5.1f LUFS'
              % (fila['name'][:46], d['letra']['wer'], d['letra']['palabras_letra'],
                 d['letra']['bucle'][0], d['tecnico']['lufs'] or 0), flush=True)
    guarda(REAL_SALIDA, out)
    w = sorted(v['letra']['wer'] for v in out.values())
    if w:
        # el WER «del conjunto» de los papers suma errores y palabras de todas las canciones; la media de WER por
        # cancion pesa igual una cancion corta que una larga
        err = sum(v['letra']['wer'] * v['letra']['n_pedidas'] for v in out.values())
        pal = sum(v['letra']['n_pedidas'] for v in out.values())
        import statistics
        print('canciones %d; WER del conjunto %.3f (publicado con large-v3: %.3f); '
              'mediana por cancion %.3f; de %.3f a %.3f'
              % (len(w), err / pal, WER_PUBLICADO, statistics.median(w), w[0], w[-1]))
    return 0


def real_de(ruta):
    """El WER contra Jam-ALT de transcripciones hechas FUERA de aqui —otro reconocedor, otro entorno—, con la misma
    normalizacion y la misma cuenta que `real()`, y Whisper al lado cancion a cancion. `ruta`: JSON
    {modo: {cancion: texto}}. Una sola cuenta del WER para todos los oidos: si cada uno calculara la suya, los
    numeros se separarian solos."""
    import statistics
    trans = json.load(io.open(ruta, encoding='utf-8'))
    filas = [json.loads(ln) for ln in io.open(os.path.join(JAM_ALT_ES, 'metadata.jsonl'),
                                               encoding='utf-8') if ln.strip()]
    whisper = json.load(io.open(REAL_SALIDA, encoding='utf-8')) if os.path.exists(
        REAL_SALIDA) else {}
    resumen = {}
    for modo, textos in trans.items():
        err = pal = 0
        wers = []
        print('\n=== %s' % modo)
        for fila in filas:
            if fila['name'] not in textos:
                continue
            d = compara(fila['text'], textos[fila['name']])
            err += d['wer'] * d['n_pedidas']
            pal += d['n_pedidas']
            wers.append(d['wer'])
            w = ((whisper.get(fila['name']) or {}).get('letra') or {}).get('wer')
            print('  %-44s WER %.3f  (Whisper %s)  bucle %d'
                  % (fila['name'][:44], d['wer'], '%.3f' % w if w is not None else '-',
                     bucle(textos[fila['name']])[0]))
        if wers:
            resumen[modo] = {'canciones': len(wers), 'wer_conjunto': round(err / pal, 3),
                             'mediana': round(statistics.median(wers), 3)}
            print('  %s: %d canciones; WER del conjunto %.3f; mediana %.3f'
                  % (modo, len(wers), err / pal, statistics.median(wers)))
    ww = [v['letra'] for v in whisper.values() if v.get('letra')]
    if ww:
        e = sum(v['wer'] * v['n_pedidas'] for v in ww)
        p = sum(v['n_pedidas'] for v in ww)
        print('\nWhisper (de %s): WER del conjunto %.3f; mediana %.3f'
              % (os.path.basename(REAL_SALIDA), e / p, statistics.median(v['wer'] for v in ww)))
    guarda(ruta.replace('.json', '_wer.json'), resumen)
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    if '--prueba-cuentas' in sys.argv:
        sys.exit(prueba_cuentas())
    if '--prueba' in sys.argv:
        resto = [a for a in sys.argv[1:] if not a.startswith('--')]
        sys.exit(prueba(resto[0] if resto else None))
    if '--real' in sys.argv:
        sys.exit(real())
    de = next((a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--real-de=')), None)
    if de:
        sys.exit(real_de(de))
    if '--real-tempo' in sys.argv:
        sys.exit(real_tempo())
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        out = {'tecnico': tecnico(sys.argv[1])}
        if '--letra' in sys.argv:
            ref = io.open(sys.argv[sys.argv.index('--letra') + 1], encoding='utf-8').read()
            out['letra'] = letra(sys.argv[1], ref)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        sys.exit(0)
    print(__doc__)
