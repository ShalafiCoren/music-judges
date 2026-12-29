# -*- coding: utf-8 -*-
r"""La revision automatica de una tanda: que pistas pasan, cual se entrega de cada pareja ficha x motor y cuales se
repiten con otra semilla.

Lee lo que escribieron los jueces —`resultados.json` (tanda.py: lo tecnico), `voz.json` (voz.py), `pulso.json`
(pulso.py) y `final.json` (final.py)— y escribe SOLO `revision.json`, al lado: un fichero, un escritor. Lo que se
pidio de cada cancion sale de `fichas/<ficha>.json` (ver tanda.py). Una pista sin ficha no se revisa.

QUE SE EXIGE A UNA PISTA, y de donde sale cada corte:

    voz       en una pieza sin voz, la voz separada no llega al corte de MUSDB18: 40 canciones reales con voz y las
              mismas 40 sin ella. En una cancion con letra, lo contrario: tiene que llegar. El corte sale de esos datos
    tempo     SOLO SI EL ENCARGO LO PIDE («a 120 BPM»): beat_this a un 4 % de lo pedido, o del doble o la mitad (Acc2
              de MIREX). Validado con 30 piezas de GuitarSet: 27 exactas. Si el encargo no lo pide, el numero de la
              ficha lo puso quien la escribio: es un aviso
    cola      en una cancion, la musica no sigue mucho rato despues de la ultima voz. El corte es de Jam-ALT: 79
              canciones reales con sus versos anotados. Una de cada diez buenas lo pasa, y se quedaria fuera (cola.py)
    duracion  entre el 75 % y el 125 % de lo pedido                 <- cortes propios; el de arriba, con votos de
              escucha: molestaron +37 % y +50 %, y +18 % no
    silencio  no empieza con mas de 3 s mudos ni pasa del 30 % mudo   <- cortes propios, sin validar

LO QUE AVISA Y NO ECHA ATRAS, por votos de escucha a ciegas sobre tomas que esta revision habia echado atras:

    el final se corta sonando   7 tomas: 4 «vale», 3 «casi», ningun «no». Con otras oidas tal cual son 18 cortadas:
              5 «vale», 7 «casi» y 6 «no»; las que acaban bien, 28: 15, 5 y 8. Hay una diferencia, pero cabe en el
              azar (p 0,13), y en las cuatro quejas de final que hubo siempre habia ademas otra cosa. O sea: un final
              cortado resta, y no hunde una cancion. Por eso se busca otra toma mientras queden intentos, y si ninguna
              acaba bien se entrega la que hay, con su aviso
    el tempo no es el de la ficha   9 tomas de 5 canciones: 3 «vale», 2 «casi» y 4 «no». Ensanchar el margen no lo
              arregla: las cuatro que no valian se iban un 9, 11, 11 y 14 %, y las cinco que si, un 14, 15, 28, 37 y
              39 %

Son pocos votos, 51. Si vuelven las quejas de final, se mira aqui primero.

Los cortes propios no estan validados con musica real, y `revision.json` lo dice (`criterios`). Un dato que falta es
un fallo: sin medida no se certifica nada. El pico por encima de 0 dBTP es un aviso y no un fallo: una copia de
escucha a volumen igualado lo corrige.

QUE NO SE EXIGE, porque no hay medidor validado: que suene al estilo pedido. Eso lo juzga quien escucha.

    python -P revision.py CARPETA_DE_LA_TANDA
    python -P revision.py --prueba            que echa atras, de que avisa y que toma entrega
"""
import io
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from json_seguro import guarda                                      # noqa: E402
from tanda import es_instrumental, lee_fichas                       # noqa: E402

DURACION_MIN = 0.75
DURACION_MAX = 1.25
SILENCIO_INICIO_MAX = 3.0
SILENCIO_PCT_MAX = 30.0
INTENTOS = 3            # semillas por pareja ficha x motor antes de darla por perdida
SE_CORTA = u'el final se corta sonando'

CRITERIOS = [
    {'id': 'voz', 'que': u'sin voz colada en lo instrumental, y con voz en las canciones',
     'corte': u'corte de MUSDB18, sacado de 40 canciones reales con voz y sin ella',
     'validado': True},
    {'id': 'tempo', 'que': u'si el encargo pide un tempo, ese, o su doble o su mitad, a un 4 %; si no lo pide, solo avisa',
     'corte': u'Acc2 de MIREX; beat_this acierta 27 de 30 piezas de GuitarSet', 'validado': True},
    {'id': 'final', 'que': u'si el final se corta con la música sonando, prueba otra toma; si no hay mejor, avisa',
     'corte': u'Jam-ALT: los finales de 20 canciones reales y las mismas canciones cortadas; '
              u'no echa atrás, porque de 7 así valieron 4 en la escucha y ninguna fue un no', 'validado': True},
    {'id': 'cola', 'que': u'en una canción, el final sin voz no se hace largo',
     'corte': u'Jam-ALT: más largo, en proporción, que el de 9 de cada 10 canciones reales; '
              u'contrastado con una queja de escucha por acordes repetidos al final', 'validado': True},
    {'id': 'duracion', 'que': u'entre el 75 % y el 125 % de la duración pedida',
     'corte': u'cortes propios; el de arriba, con votos de escucha: molestaron +37 % y +50 %',
     'validado': False},
    {'id': 'silencio', 'que': u'no empieza con más de 3 s mudos ni pasa del 30 % mudo',
     'corte': u'cortes propios, sin validar', 'validado': False},
]


def _c(x, fmt='%.1f'):
    """Un numero con coma decimal."""
    return (fmt % x).replace('.', ',') if isinstance(x, (int, float)) else u'—'


def _lee(carpeta, nombre):
    p = os.path.join(carpeta, nombre + '.json')
    return json.load(io.open(p, encoding='utf-8')) if os.path.exists(p) else {}


def pide_tempo(ficha):
    """¿El tempo lo pidio el encargo, o lo puso quien escribio la ficha? Solo cuenta si el encargo lleva el numero."""
    return bool(re.search(r'\b\d{2,3}\s*(bpm|pulsaciones|golpes por minuto)', ficha.get('encargo') or '', re.I))


def juzga(e, ficha, vz, pu, fn):
    """(pasa, fallos, avisos) de una pista. `vz`, `pu` y `fn` son su entrada en voz.json, pulso.json y final.json."""
    fallos, avisos = [], []
    if not e.get('ok') or not e.get('fichero') or not os.path.exists(e['fichero']):
        return False, [u'no se generó: %s' % (e.get('error') or 'sin fichero')[:120]], avisos
    t = (e.get('medidas') or {}).get('tecnico') or {}
    if not t:
        fallos.append(u'sin medida técnica')
    # UNA CANCION CON LETRA TIENE QUE TENER VOZ. Si este criterio solo conociera piezas sin voz, una tanda de
    # canciones saldria entera suspendida por llevar la voz que se pidio: el criterio daria el fallo al reves.
    canta = not es_instrumental(ficha)
    if not vz:
        fallos.append(u'voz sin medir')
    elif vz.get('hay_voz') is None:
        fallos.append(u'voz sin corte validado')
    elif vz['hay_voz'] and not canta:
        fallos.append(u'voz colada: %s, con el corte en %s' % (_c(vz['cuota_max'], '%.3f'),
                                                              _c(vz['corte'], '%.3f')))
    elif canta and not vz['hay_voz']:
        fallos.append(u'sin voz y la cancion tiene letra: %s, con el corte en %s'
                      % (_c(vz['cuota_max'], '%.3f'), _c(vz['corte'], '%.3f')))
    if canta and vz and vz.get('hay_voz'):
        if vz.get('cola_pct') is None or vz.get('corte_cola_pct') is None:
            fallos.append(u'final sin voz, sin medir')
        elif vz['cola_pct'] > vz['corte_cola_pct']:
            fallos.append(u'los últimos %s s son música sin voz: el %s %% de la canción, con el corte en el %s %%'
                          % (_c(vz['cola_s'], '%.0f'), _c(vz['cola_pct'], '%.0f'), _c(vz['corte_cola_pct'], '%.0f')))
    pedido = ficha.get('bpm')
    if pedido:
        if not pu:
            fallos.append(u'tempo sin medir')
        elif pu.get('casa') in ('fuera', None):
            que = (u'sin pulso medible (pedido %s BPM)' % pedido if pu.get('casa') is None else
                   u'tempo %s BPM, pedido %s' % (_c(pu.get('medido'), '%.0f'), pedido))
            (fallos if pide_tempo(ficha) else avisos).append(que)
        elif pu.get('casa') == 'octava':
            avisos.append(u'tempo al doble o la mitad: %s BPM, pedido %s'
                          % (_c(pu.get('medido'), '%.0f'), pedido))
    if not fn:
        fallos.append(u'final sin medir')
    elif fn.get('cortado') is None:
        fallos.append(u'final sin corte validado')
    elif fn['cortado']:
        avisos.append(u'%s: %s dB, con el corte en %s' % (SE_CORTA, _c(fn['final_db']), _c(fn['corte_db'])))
    dur, seg = ficha.get('duracion'), t.get('segundos')
    if dur and seg is not None and seg < DURACION_MIN * float(dur):
        fallos.append(u'corta: %s s de %s pedidos' % (_c(seg, '%.0f'), dur))
    if dur and seg is not None and seg > DURACION_MAX * float(dur):
        fallos.append(u'larga: %s s de %s pedidos' % (_c(seg, '%.0f'), dur))
    if (t.get('silencio_inicio_s') or 0) > SILENCIO_INICIO_MAX:
        fallos.append(u'empieza con %s s mudos' % _c(t['silencio_inicio_s']))
    if (t.get('silencio_pct') or 0) > SILENCIO_PCT_MAX:
        fallos.append(u'%s %% mudo' % _c(t['silencio_pct'], '%.0f'))
    if t.get('recorta'):
        avisos.append(u'pico %s dBTP: una copia a volumen igualado lo corrige'
                      % _c(t['pico_dbtp'], '%+.1f'))
    return not fallos, fallos, avisos


def elige(claves, pistas):
    """(la que se entrega o None, ¿pedir otra toma?). Entre las que pasan, antes una que acaba bien; y si la mejor se
    corta sonando, se prueba con otra mientras queden intentos."""
    corta = lambda k: any(x.startswith(SE_CORTA) for x in pistas[k]['avisos'])                        # noqa: E731
    buena = min((k for k in claves if pistas[k]['pasa']), key=corta, default=None)                    # a igualdad, la primera
    return buena, (buena is None or corta(buena)) and len(claves) < INTENTOS


def revisa(carpeta):
    carpeta = os.path.abspath(carpeta)
    r = _lee(carpeta, 'resultados')
    vozj, pulsoj, finalj = _lee(carpeta, 'voz'), _lee(carpeta, 'pulso'), _lee(carpeta, 'final')
    fichas = lee_fichas(carpeta)
    pistas, parejas, sin_ficha = {}, {}, []
    for clave, e in sorted((r.get('pistas') or {}).items()):
        fid, m = e.get('ficha'), e.get('motor')
        if fid not in fichas:
            sin_ficha.append(clave)
            continue
        pasa, fallos, avisos = juzga(e, fichas[fid], vozj.get(clave) or {},
                                     pulsoj.get(clave) or {}, finalj.get(clave) or {})
        pistas[clave] = {'ficha': fid, 'motor': m, 'semilla': e.get('semilla'), 'pasa': pasa,
                         'fallos': fallos, 'avisos': avisos}
        parejas.setdefault((fid, m), []).append(clave)
    elegidas, repetir, perdidas = [], [], []
    for (fid, m), claves in sorted(parejas.items()):
        claves.sort(key=lambda k: pistas[k]['semilla'] or 0)
        buena, otra = elige(claves, pistas)
        elegidas.append({'ficha': fid, 'motor': m, 'clave': buena, 'intentos': len(claves)})
        if otra:
            repetir.append({'ficha': fid, 'motor': m,
                            'semilla': max(pistas[k]['semilla'] or 0 for k in claves) + 1})
        elif buena is None:
            perdidas.append({'ficha': fid, 'motor': m})
    out = {'tanda': os.path.basename(carpeta), 'criterios': CRITERIOS, 'intentos_max': INTENTOS,
           'pistas': pistas, 'elegidas': elegidas, 'repetir': repetir, 'perdidas': perdidas,
           'sin_ficha': sin_ficha}
    destino = os.path.join(carpeta, 'revision.json')
    guarda(destino, out)
    return out, destino


def prueba():
    """El criterio del final sin voz, el del tempo y la eleccion de toma: lo que tiene que echar atras y lo que no."""
    import tempfile
    with tempfile.NamedTemporaryFile(suffix='.flac', delete=False) as t:
        t.write(b'x')
    e = {'ok': True, 'fichero': t.name, 'medidas': {'tecnico': {'segundos': 120}}}
    cancion, sin_letra = {'duracion': 120, 'letra': 'la la'}, {'duracion': 120, 'instrumental': True}
    fn = {'cortado': False}
    voz = {'hay_voz': True, 'cuota_max': 0.5, 'corte': 0.1, 'cola_s': 12.0, 'cola_pct': 10.0, 'corte_cola_pct': 20.0}
    nada = {'hay_voz': False, 'cuota_max': 0.01, 'corte': 0.1, 'cola_s': None, 'cola_pct': None, 'corte_cola_pct': 20.0}
    casos = [
        (u'una canción que acaba pronto tras la última voz, pasa', juzga(e, cancion, voz, {}, fn)[0]),
        (u'una con un final largo sin voz, no',
         [u'música sin voz' in x for x in juzga(e, cancion, dict(voz, cola_s=28.0, cola_pct=20.1), {}, fn)[1]] == [True]),
        (u'sin ese dato no se certifica nada', not juzga(e, cancion, {k: v for k, v in voz.items() if 'cola' not in k}, {}, fn)[0]),
        (u'a una pieza sin letra no se le pide voz', juzga(e, sin_letra, nada, {}, fn)[0]),
    ]
    # el tempo: el que pide el encargo, y el que pone quien escribe la ficha
    lento, rapido = dict(cancion, bpm=120, encargo=u'una de baile'), {'casa': 'fuera', 'medido': 143.0}
    r = juzga(e, lento, voz, rapido, fn)
    casos.append((u'un tempo que el encargo no pidió avisa y no echa atrás', r[0] and u'tempo 143 BPM, pedido 120' in r[2]))
    for encargo, pide in ((u'una de baile a 120 BPM', True), (u'a 120 pulsaciones', True), (u'una de los 80, para 2 personas', False), (None, False)):
        casos.append((u'«%s» %s un tempo' % (encargo, u'pide' if pide else u'no pide'), pide_tempo({'encargo': encargo}) == pide))
    casos.append((u'el que sí lo pidió, echa atrás', not juzga(e, dict(lento, encargo=u'una de baile a 120 bpm'), voz, rapido, fn)[0]))
    casos.append((u'y sin medir no se certifica', not juzga(e, lento, voz, {}, fn)[0]))
    # el final cortado: avisa, y se elige antes la que acaba bien
    r = juzga(e, cancion, voz, {}, {'cortado': True, 'final_db': 0.6, 'corte_db': -11.2})
    casos.append((u'un final cortado avisa y no echa atrás', r[0] and r[2] and r[2][0].startswith(SE_CORTA)))
    p = {'a': {'pasa': True, 'avisos': r[2]}, 'b': {'pasa': True, 'avisos': []}, 'c': {'pasa': False, 'avisos': []},
         'd': {'pasa': True, 'avisos': r[2]}, 'e': {'pasa': True, 'avisos': []}}
    for claves, sale in (('ab', ('b', False)), ('a', ('a', True)), ('ac', ('a', True)), ('acd', ('a', False)), ('c', (None, True)),
                         ('be', ('b', False)), ('ccc', (None, False))):
        casos.append((u'%s: entrega %s%s' % ('+'.join(claves), sale[0] or 'ninguna', u' y prueba otra' if sale[1] else ''),
                      elige(list(claves), p) == sale))
    os.remove(t.name)
    for que, ok in casos:
        print('%s  %s' % ('OK   ' if ok else 'FALLA', que))
    print('%d de %d' % (sum(ok for _, ok in casos), len(casos)))
    return 0 if all(ok for _, ok in casos) else 1


def main():
    if '--prueba' in sys.argv:
        return prueba()
    resto = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not resto or not os.path.isdir(resto[0]):
        print(__doc__)
        return 1
    out, destino = revisa(resto[0])
    for clave, p in sorted(out['pistas'].items()):
        print('%-34s %s  %s' % (clave, 'pasa ' if p['pasa'] else 'FALLA',
                                '; '.join(p['fallos'] + p['avisos'])))
    if out['sin_ficha']:
        print('%d pistas sin ficha, sin revisar: %s' % (len(out['sin_ficha']), ', '.join(out['sin_ficha'][:10])))
    buenas = sum(1 for e in out['elegidas'] if e['clave'])
    print('%d de %d parejas con una pista que pasa; %d por repetir; %d perdidas tras %d intentos'
          % (buenas, len(out['elegidas']), len(out['repetir']), len(out['perdidas']),
             INTENTOS))
    por_semilla = {}
    for x in out['repetir']:
        por_semilla.setdefault(x['semilla'], []).append('%s:%s' % (x['ficha'], x['motor']))
    for s, pares in sorted(por_semilla.items()):
        print('repetir con la semilla %d: %s' % (s, ', '.join(pares)))
    print(destino)
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    sys.exit(main())
