# -*- coding: utf-8 -*-
r"""El audio de un fichero como numpy, con ffmpeg. El lector comun de los jueces.

`voz.py` y la validacion de `cola.py` todavia leen con su propia llamada a ffmpeg: sus validaciones se hicieron
asi, y cambiar el lector cambiaria lo validado.
"""
import subprocess


def pcm(f, sr, canales=1, desde=None, dura=None, filtro=None):
    """float32 de `f` a `sr` Hz. Con `canales=2` devuelve (n, 2).

    `desde` y `dura` van en segundos. `filtro` es una cadena `-af` de ffmpeg.
    Si ffmpeg no saca audio, LEVANTA ValueError: cero muestras no es silencio, es no haber podido leer.
    """
    import numpy as np
    orden = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin']
    if desde:
        orden += ['-ss', '%.3f' % desde]
    if dura:
        orden += ['-t', '%.3f' % dura]
    orden += ['-i', f]
    if filtro:
        orden += ['-af', filtro]
    orden += ['-ac', str(canales), '-ar', str(sr), '-f', 'f32le', '-']
    r = subprocess.run(orden, capture_output=True, timeout=600)
    x = np.frombuffer(r.stdout, dtype=np.float32)
    if x.size == 0:
        raise ValueError('ffmpeg no saco audio de %s: %s'
                         % (f, r.stderr.decode('utf-8', 'replace')[-300:]))
    if canales > 1:
        x = x.reshape(-1, canales)
    return x
