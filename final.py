# -*- coding: utf-8 -*-
r"""¿El final se corta con la musica sonando?

POR QUE. En las escuchas a ciegas de canciones generadas, la queja mas repetida fue el final que se corta en seco:
«corta el final a medias», «se corta sin un final real». Una pieza cortada pasa cualquier medida de volumen o de
duracion, asi que hace falta un juez propio.

QUE MIDE, por pista (mono a 22,05 kHz):
    final_db      el ultimo segundo con sonido, en dB sobre la mediana de los segundos de la pieza. Un final de
                  verdad decae: un acorde que se apaga, un fundido. Un corte deja el ultimo segundo tan fuerte
                  como el resto.
    cola_muda_s   el silencio que queda detras: lo que esta 40 dB por debajo de la mediana.
    caida_db      cuanto baja del segundo que esta 5 s antes del final a ese ultimo segundo. Es un dato, no un
                  criterio.
    apaga_s       lo que tarda la musica en pasar de 12 a 40 dB por debajo de la mediana, al final. Un corte
                  pasa en un tramo de 50 ms; un final que acaba con un golpe fuerte tarda algo mas.

CUANDO ES UN CORTE (`cortado`): el ultimo segundo llega al corte de volumen Y la musica no tarda APAGA_MIN_S en
apagarse. Solo con el volumen, los finales reales que acaban con un golpe fuerte salian cortados.

COMO SE VALIDA (--valida), porque un juez no se cree sin musica real: las 20 canciones en español de Jam-ALT,
enteras. Su final de verdad tiene que salir «no cortado», y la misma cancion cortada al 35 % y al 65 % de su
duracion, «cortado». El corte de volumen sale de esos datos (`corte_de`) y se guarda en `final_jamalt.json`:
`--mide` y `--fichero` lo leen de alli. Despues se contrasta con votos de escucha (`calibra.py`).

    python -P final.py --valida
    python -P final.py --mide <resultados.json>      escribe final.json al lado
    python -P final.py --fichero <audio>             el parte de un solo fichero
    python -P final.py --prueba                      con señales hechas aqui, sin datos ni modelos
"""
import glob
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rutas                                                        # noqa: E402
from json_seguro import guarda                                      # noqa: E402

SR = 22050
JAMALT = os.path.join(rutas.JAMALT_ES, 'audio')
VALIDA = rutas.resultado('final_jamalt.json')
PUNTOS_DE_CORTE = (0.35, 0.65)
# APAGA_MIN_S. Con las 20 canciones de Jam-ALT, las 40 versiones cortadas tardan 0 o 0,05 s en apagarse. Las tres
# canciones que acaban de verdad con un golpe fuerte, y que solo por volumen se daban por cortadas, tardan de 0,2 a
# 0,4 s. El umbral va en el hueco, y se eligio con esas mismas canciones: no es una validacion aparte. El tramo de
# medida es de 50 ms, asi que el umbral queda a un tramo de las tres.
APAGA_MIN_S = 0.15
CLAVES = ('final_db', 'cola_muda_s', 'caida_db', 'apaga_s')


def _pcm(f):
    from pcm import pcm
    return pcm(f, SR)


def _db(x):
    import numpy as np
    r = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    return 20 * np.log10(max(r, 1e-9))


def mide_senal(x):
    """{'final_db', 'cola_muda_s', 'caida_db', 'apaga_s'} de una senal ya decodificada."""
    import numpy as np
    seg = [_db(x[i:i + SR]) for i in range(0, len(x) - SR + 1, SR)]
    if not seg:
        return {k: None for k in CLAVES}
    med = float(np.median(seg))
    tr = int(0.05 * SR)
    nivel = np.array([_db(x[i:i + tr]) for i in range(0, len(x) - tr + 1, tr)])
    vivo = np.where(nivel > med - 40)[0]
    fin = (vivo[-1] + 1) * 0.05 if len(vivo) else len(x) / SR
    fuerte = np.where(nivel > med - 12)[0]
    ultimo = x[int(max(0.0, fin - 1.0) * SR):int(fin * SR)]
    antes = x[int(max(0.0, fin - 6.0) * SR):int(max(0.0, fin - 5.0) * SR)]
    # float() a mano: numpy devuelve np.float64, y su comparacion un np.bool_ que json no sabe escribir. La cola se
    # acota en 0: el ultimo tramo de 50 ms puede pasarse del final.
    return {'final_db': round(float(_db(ultimo) - med), 1),
            'cola_muda_s': round(max(0.0, len(x) / SR - fin), 2),
            'caida_db': round(float(_db(antes) - _db(ultimo)), 1),
            'apaga_s': round(float(vivo[-1] - fuerte[-1]) * 0.05, 2) if len(vivo) and len(fuerte) else None}


def cortado(m, corte):
    """¿Acaba de golpe? Fuerte hasta el ultimo segundo, y sin tiempo de apagarse. None si no se puede saber.
    Sin `apaga_s` (una medida de antes de esta regla) decide solo el volumen."""
    if corte is None or m.get('final_db') is None:
        return None
    return bool(m['final_db'] >= corte and (m.get('apaga_s') is None or m['apaga_s'] < APAGA_MIN_S))


def cuenta_fallos(filas, corte):
    """(enteras dadas por cortadas, cortadas dadas por enteras), con la regla entera de `cortado`."""
    return (sum(1 for r in filas if cortado(r['entera'], corte)),
            sum(1 for r in filas for p in PUNTOS_DE_CORTE if not cortado(r['cortada_%d' % int(p * 100)], corte)))


def corte_de(enteras, cortadas):
    """(corte, enteras dadas por cortadas, cortadas dadas por enteras), SOLO POR VOLUMEN: el `final_db` de cada
    final. EL CORTE SALE DE LOS DATOS. Los fallos con la regla entera los cuenta `cuenta_fallos`.

    Se prueba el punto medio entre cada par de valores vecinos y gana el que menos falla; si varios fallan lo mismo,
    el del hueco mas ancho. Asi el corte cae en el centro del hueco y no pegado al primer valor que lo cumple."""
    vals = sorted(set(enteras + cortadas))
    cands = [((a + b) / 2.0, b - a) for a, b in zip(vals, vals[1:])]
    if not cands:
        return None, None, None

    def errores(c):
        return sum(x >= c for x in enteras) + sum(x < c for x in cortadas)

    corte = min(cands, key=lambda cb: (errores(cb[0]), -cb[1]))[0]
    return corte, sum(1 for x in enteras if x >= corte), sum(1 for x in cortadas if x < corte)


def valida():
    filas = []
    for f in sorted(glob.glob(os.path.join(JAMALT, '*.mp3'))):
        x = _pcm(f)
        fila = {'cancion': os.path.basename(f), 'segundos': round(len(x) / SR, 1),
                'entera': mide_senal(x)}
        for p in PUNTOS_DE_CORTE:
            fila['cortada_%d' % int(p * 100)] = mide_senal(x[:int(len(x) * p)])
        filas.append(fila)
        print('%-44s entera %+6.1f dB   cortada al 35 %% %+6.1f   al 65 %% %+6.1f'
              % (fila['cancion'][:44], fila['entera']['final_db'],
                 fila['cortada_35']['final_db'], fila['cortada_65']['final_db']), flush=True)
    if not filas:
        print('no hay canciones de Jam-ALT en %s (mira MUSIC_JUDGES_DATA)' % JAMALT)
        return 1
    enteras = [r['entera']['final_db'] for r in filas]
    cortadas = [r['cortada_%d' % int(p * 100)]['final_db'] for r in filas
                for p in PUNTOS_DE_CORTE]
    res = {'filas': filas, 'enteras': sorted(enteras), 'cortadas': sorted(cortadas)}
    corte, solo_e, solo_c = corte_de(enteras, cortadas)
    res['corte_db'] = round(corte, 1)
    res['fallos_enteras'], res['fallos_cortadas'] = cuenta_fallos(filas, corte)
    guarda(VALIDA, res)
    print('enteras: %d, la mas fuerte %+.1f dB · cortadas: %d, la mas floja %+.1f dB · corte '
          '%+.1f dB · fallos: %d enteras dadas por cortadas y %d cortadas dadas por enteras '
          '(solo por volumen: %d y %d)'
          % (len(enteras), max(enteras), len(cortadas), min(cortadas), corte,
             res['fallos_enteras'], res['fallos_cortadas'], solo_e, solo_c))
    return 0


def corte_guardado():
    """El corte de la ultima validacion, o None si no se ha validado."""
    if os.path.exists(VALIDA):
        return json.load(io.open(VALIDA, encoding='utf-8')).get('corte_db')
    return None


def mide_resultados(ruta):
    """final.json al lado de resultados.json; no toca resultados.json: un fichero, un escritor."""
    r = json.load(io.open(ruta, encoding='utf-8'))
    corte = corte_guardado()
    destino = os.path.join(os.path.dirname(os.path.abspath(ruta)), 'final.json')
    viejo = json.load(io.open(destino, encoding='utf-8')) if os.path.exists(destino) else {}
    out = {}
    for clave, e in sorted(r['pistas'].items()):
        f = e.get('fichero')
        if not e.get('ok') or not f or not os.path.exists(f):
            continue
        # la firma lleva el audio y este fichero: si cambia el codigo, se vuelve a medir. El corte no va dentro: se
        # aplica despues y se recalcula siempre
        firma = '%s|%d|%s' % (os.path.getmtime(f), os.path.getsize(f),
                              os.path.getmtime(os.path.abspath(__file__)))
        antes = viejo.get(clave) or {}
        m = ({k: antes[k] for k in CLAVES}
             if antes.get('firma') == firma and all(k in antes for k in CLAVES) else mide_senal(_pcm(f)))
        m['firma'], m['corte_db'] = firma, corte
        m['cortado'] = cortado(m, corte)
        out[clave] = m
        print('%-40s final %s  cola %s  %s'
              % (clave[:40], '%+6.1f dB' % m['final_db'] if m['final_db'] is not None else '   sin medida',
                 '%4.1f s' % m['cola_muda_s'] if m['cola_muda_s'] is not None else '-',
                 {True: 'CORTADO', False: 'acaba', None: '?'}[m['cortado']]), flush=True)
    guarda(destino, out)
    print(destino, len(out), 'pistas')
    return 0


def mide_fichero(f):
    m = mide_senal(_pcm(f))
    m['corte_db'] = corte_guardado()
    m['cortado'] = cortado(m, m['corte_db'])
    print(json.dumps(m, ensure_ascii=False, indent=1))
    return 0


def prueba():
    """Con señales hechas aqui: un final que se apaga, uno con un golpe fuerte, el mismo cortado, el silencio de
    detras, el corte y la cuenta de fallos."""
    import numpy as np
    r = np.random.default_rng(17)
    casos = []

    def mira(t, ok, sale=''):
        casos.append(bool(ok))
        print('%s  %s%s' % ('OK   ' if ok else 'FALLA', t, '' if ok else '   sale: %s' % (sale,)))

    t = np.arange(30 * SR) / float(SR)
    musica = (0.2 * np.sin(2 * np.pi * 220 * t) + 0.05 * r.standard_normal(len(t))).astype(np.float32)
    apaga = musica.copy()
    n = 4 * SR
    apaga[-n:] *= np.logspace(0, -3, n).astype(np.float32)          # de 0 a -60 dB en los ultimos 4 s
    cortada, decae = mide_senal(musica), mide_senal(apaga)
    mira('el corte en seco deja el ultimo segundo como el resto (%+.1f dB)' % cortada['final_db'],
         abs(cortada['final_db']) < 3, cortada)
    mira('un final que se apaga queda muy por debajo (%+.1f dB)' % decae['final_db'], decae['final_db'] < -20, decae)
    mira('y el corte queda por encima del final que se apaga', decae['final_db'] < cortada['final_db'])
    detras = mide_senal(np.concatenate([musica, np.zeros(3 * SR, np.float32)]))
    mira('el silencio de detras se cuenta aparte: 3 s, y no cambia el final',
         abs(detras['cola_muda_s'] - 3.0) < 0.1 and abs(detras['final_db']) < 3, detras)
    mira('sin un segundo entero de audio no hay medida', mide_senal(np.zeros(SR // 2, np.float32))['final_db'] is None)
    c, fe, fc = corte_de([-40.0, -30.0, -22.0], [-2.0, -1.0, 0.5])
    mira('el corte cae en el centro del hueco: -12,0 dB', c == -12.0 and fe == 0 and fc == 0, (c, fe, fc))
    c, fe, fc = corte_de([-40.0, -30.0, -1.5], [-2.0, -1.0, 0.5])
    mira('con solape, el corte que menos falla, y cuenta el fallo', c == -16.0 and (fe, fc) == (1, 0), (c, fe, fc))
    # la regla del golpe fuerte: la misma musica, que se apaga en 0,6 s
    golpe = musica.copy()
    n = int(0.6 * SR)
    golpe[-n:] *= np.logspace(0, -3, n).astype(np.float32)
    golpe = mide_senal(golpe)
    mira('el corte en seco se apaga en menos de %.2f s (%s s) y sale cortado' % (APAGA_MIN_S, cortada['apaga_s']),
         cortada['apaga_s'] < APAGA_MIN_S and cortado(cortada, -11.2) is True, cortada)
    mira('el golpe fuerte llega al corte por volumen (%+.1f dB), tarda %s s en apagarse y no sale cortado'
         % (golpe['final_db'], golpe['apaga_s']),
         golpe['final_db'] >= -11.2 and golpe['apaga_s'] >= APAGA_MIN_S and cortado(golpe, -11.2) is False, golpe)
    mira('el que se apaga no sale cortado', cortado(decae, -11.2) is False, decae)
    mira('sin apaga_s decide solo el volumen, y sin corte no se sabe',
         cortado({'final_db': -3.0, 'apaga_s': None}, -11.2) is True and cortado({'final_db': -3.0}, None) is None)
    filas = [{'entera': {'final_db': -3.0, 'apaga_s': 0.3},                # golpe fuerte: no es un fallo
              'cortada_35': {'final_db': 0.5, 'apaga_s': 0.0}, 'cortada_65': {'final_db': -1.0, 'apaga_s': 0.05}},
             {'entera': {'final_db': -2.0, 'apaga_s': 0.05},               # fuerte y sin apagarse: un fallo
              'cortada_35': {'final_db': 0.0, 'apaga_s': 0.0}, 'cortada_65': {'final_db': -20.0, 'apaga_s': 0.0}}]
    mira('la cuenta de fallos usa la regla entera: 1 entera y 1 cortada',
         cuenta_fallos(filas, -11.2) == (1, 1), cuenta_fallos(filas, -11.2))
    print('%d de %d' % (sum(casos), len(casos)))
    return 0 if all(casos) else 1


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    if '--prueba' in sys.argv:
        sys.exit(prueba())
    if '--valida' in sys.argv:
        sys.exit(valida())
    if '--mide' in sys.argv:
        sys.exit(mide_resultados(sys.argv[sys.argv.index('--mide') + 1]))
    if '--fichero' in sys.argv:
        sys.exit(mide_fichero(sys.argv[sys.argv.index('--fichero') + 1]))
    print(__doc__)
