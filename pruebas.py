# -*- coding: utf-8 -*-
r"""Las pruebas que corren sin modelos, sin tarjeta grafica y sin conjuntos de datos, una detras de otra.

Cada prueba va en su propio proceso, con este mismo Python y `-I -B`. Necesitan numpy, y ffmpeg y ffprobe en el
PATH (con libmp3lame, para la cancion de mentira de `cola.py`). Al acabar se comprueba que ninguna ha dejado ficheros
en esta carpeta.

    python -I pruebas.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
PLAZO_S = 600
PRUEBAS = (('final.py', '--prueba'), ('cola.py', '--prueba'), ('mide.py', '--prueba-cuentas'),
           ('revision.py', '--prueba'), ('calibra.py', '--prueba'), ('tanda.py', '--prueba'))
# se importan sin cargar ningun modelo: cada juez los carga dentro de la funcion que los usa
MODULOS = ('rutas', 'json_seguro', 'pcm', 'final', 'cola', 'voz', 'pulso', 'mide', 'oido_cpu', 'revision', 'tanda',
           'calibra', 'resumen')
PESADOS = ('torch', 'transformers', 'faster_whisper', 'audio_separator', 'beat_this')
FILAS_DE_LA_TABLA = 7


def _corre(args):
    """(codigo, salida, segundos) de este Python con -I -B -X utf8 y `args`, desde esta carpeta."""
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8'] + list(args), cwd=AQUI, capture_output=True,
                           text=True, encoding='utf-8', errors='replace', timeout=PLAZO_S)
        return p.returncode, (p.stdout or '') + (p.stderr or ''), time.time() - t0
    except subprocess.TimeoutExpired:
        return None, 'no termino en %d s' % PLAZO_S, time.time() - t0


def _ficheros():
    out = set()
    for raiz, dirs, nombres in os.walk(AQUI):
        dirs[:] = [d for d in dirs if d != '.git']
        out.update(os.path.relpath(os.path.join(raiz, n), AQUI) for n in nombres)
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    falta = [h for h in ('ffmpeg', 'ffprobe') if not shutil.which(h)]
    if falta:
        print('falta en el PATH: %s' % ', '.join(falta))
        return 2
    antes = _ficheros()
    casos = []

    def apunta(nombre, ok, segundos, detalle):
        casos.append(bool(ok))
        print('%s  %-28s %6.1f s  %s' % ('OK   ' if ok else 'FALLA', nombre, segundos, detalle), flush=True)

    for fichero, arg in PRUEBAS:
        cod, salida, s = _corre([fichero, arg])
        lineas = [x for x in salida.strip().splitlines() if x.strip()]
        ultima = lineas[-1] if lineas else '(sin salida)'
        apunta('%s %s' % (fichero, arg), cod == 0, s, ultima)
        if cod != 0:
            print('\n'.join('      ' + x for x in lineas[-15:]))
    codigo = ('import sys; sys.path.insert(0, %r); import %s; '
              'p = [m for m in %r if m in sys.modules]; print("cargados:", p or "ninguno"); sys.exit(1 if p else 0)'
              % (AQUI, ', '.join(MODULOS), PESADOS))
    cod, salida, s = _corre(['-c', codigo])
    apunta('importar los %d modulos' % len(MODULOS), cod == 0, s, salida.strip().splitlines()[-1] if salida.strip() else '')
    vacia = tempfile.mkdtemp(prefix='resumen_vacio_')
    try:
        cod, salida, s = _corre(['resumen.py', '--resultados', vacia])
        filas = [x for x in salida.splitlines() if x.startswith('| ') and not x.startswith('| judge')]
        ok = cod == 0 and len(filas) == FILAS_DE_LA_TABLA and all('not measured' in x for x in filas)
        apunta('resumen.py sin resultados', ok, s, '%d filas, %d con «not measured»'
               % (len(filas), sum('not measured' in x for x in filas)))
    finally:
        shutil.rmtree(vacia, ignore_errors=True)
    nuevos = sorted(_ficheros() - antes)
    apunta('ningun fichero nuevo aqui', not nuevos, 0.0, ', '.join(nuevos[:5]) or 'ninguno')
    print('%d de %d' % (sum(casos), len(casos)))
    return 0 if all(casos) else 1


if __name__ == '__main__':
    sys.exit(main())
