# -*- coding: utf-8 -*-
r"""Los jueces contra el oido de quien escucha.

Junta por pista tres cosas: lo que marco el oyente en una escucha a ciegas (el JSON de votos), que pista habia detras
de cada letra (la clave de esa escucha) y lo que midieron los jueces en la tanda (resultados.json, voz.json,
pulso.json, final.json y, si la hay, revision.json). Escribe `calibracion_<votos>.json` en la carpeta de la tanda y
pinta el resumen. Las notas del oyente se copian tal cual: son el dato.

QUE CONTESTA:
    voz       ¿el detector de voz y el oido dicen lo mismo?    «se cuela voz» contra voz.py
    final     ¿el juez de finales ve lo que se oye?            la nota contra final.py
    revision  ¿lo que pasa la revision le vale al oyente?       su veredicto, por revision
    motores   ¿que motor prefiere?                              veredictos y «la mejor»

LOS VOTOS, como los exporta la pagina de escucha:
    {"votos": {"<ficha>": {"<letra>": {"general": "vale" | "casi" | "no", "cuela": "si" | "no", "nota": "..."}}},
     "mejor": {"<ficha>": "<letra>"}}

LA CLAVE, en un JSON o dentro de la propia pagina HTML (base64 en un atob("...")):
    {"<ficha>": {"<letra>": {"clave": "<pista de resultados.json>", "motor": "...", "semilla": 1, "copia_s": 90.0}}}
    Sin "clave", la pista es "<ficha>__<motor>__s<semilla>". "copia_s" es opcional: la duracion de la copia que se
    oyo. Si es mas corta que la pista, el final que se oyo era el de la copia, y no cuenta para el juez de finales.

La queja de final se busca en la nota con frases en español (QUEJA_FINAL). Para notas en otro idioma, hay que
cambiar esa expresion.

    python -P calibra.py --votos=VOTOS.json --clave=CLAVE.json --carpeta=TANDA
    python -P calibra.py --prueba
"""
import base64
import io
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from json_seguro import guarda                                      # noqa: E402

# las frases con las que el oyente dice que un final no vale: «acaba muy abrupto», «el final corta en seco», «corta el
# final a medias», «se corta al final», «sin un final real». Se buscan en su nota tal cual.
QUEJA_FINAL = re.compile(r'abrupt|corta (en seco|el final|al final)|final corta|sin (un )?final real',
                         re.I)


def _lee(carpeta, nombre):
    p = os.path.join(carpeta, nombre + '.json')
    return json.load(io.open(p, encoding='utf-8')) if os.path.exists(p) else {}


def clave_de(ruta):
    """{ficha: {letra: {...}}}: de un JSON, o tal cual va cifrada en una pagina de escucha HTML."""
    t = io.open(ruta, encoding='utf-8').read()
    if ruta.lower().endswith('.json'):
        return json.loads(t)
    m = re.search(r'atob\("([^"]+)"\)', t)
    if not m:
        raise SystemExit('la pagina no lleva la clave cifrada: %s' % ruta)
    return json.loads(base64.b64decode(m.group(1)).decode('utf-8'))


def duracion_de_copia(ruta):
    """{ficha: {letra: segundos}} de las copias que se oyeron, si la clave viene de una pagina que las describe en
    `const DATOS=[...]`. Con una clave JSON, la duracion va en `copia_s` de cada letra."""
    if ruta.lower().endswith('.json'):
        return {}
    t = io.open(ruta, encoding='utf-8').read()
    m = re.search(r'const DATOS=(\[.*?\]);const CLAVE_JSON', t, re.S)
    if not m:
        return {}
    return {b['id']: {p['l']: p.get('seg') for p in b['pistas']} for b in json.loads(m.group(1))}


def cruza(votos, carpeta, ruta_clave):
    voz, pulso, rev = _lee(carpeta, 'voz'), _lee(carpeta, 'pulso'), _lee(carpeta, 'revision')
    final, res = _lee(carpeta, 'final'), _lee(carpeta, 'resultados')
    clave = clave_de(ruta_clave)
    oidas = duracion_de_copia(ruta_clave)
    filas = []
    for fid, letras in sorted((votos.get('votos') or {}).items()):
        for letra, v in sorted(letras.items()):
            k = (clave.get(fid) or {}).get(letra)
            if not k:
                filas.append({'ficha': fid, 'letra': letra, 'error': 'letra sin clave'})
                continue
            pista = k.get('clave') or '%s__%s__s%s' % (fid, k.get('motor'), k.get('semilla'))
            vz, pu, fn = voz.get(pista) or {}, pulso.get(pista) or {}, final.get(pista) or {}
            rv = (rev.get('pistas') or {}).get(pista)
            seg = ((((res.get('pistas') or {}).get(pista) or {}).get('medidas') or {})
                   .get('tecnico') or {}).get('segundos')
            oida = k.get('copia_s') or (oidas.get(fid) or {}).get(letra)
            filas.append({
                'ficha': fid, 'letra': letra, 'pista': pista,
                'motor': k.get('motor'), 'semilla': k.get('semilla'),
                'oido': {x: v.get(x) for x in v if x != 'nota'}, 'nota': v.get('nota', ''),
                'mejor': (votos.get('mejor') or {}).get(fid) == letra,
                'voz_max': vz.get('cuota_max'), 'hay_voz': vz.get('hay_voz'),
                'tempo': pu.get('casa'), 'revision': None if rv is None else rv['pasa'],
                'final_db': fn.get('final_db'), 'cortado': fn.get('cortado'),
                'queja_final': bool(QUEJA_FINAL.search(v.get('nota', ''))),
                'copia_cortada': bool(seg and oida and oida < seg - 0.5)})
    return filas


def resumen(filas):
    ok = [f for f in filas if 'error' not in f]
    con_voto = [f for f in ok if f['oido'].get('cuela') and f['hay_voz'] is not None]
    voz = {'con_voto': len(con_voto),
           'coinciden': sum(1 for f in con_voto if (f['oido']['cuela'] == 'si') == f['hay_voz']),
           'distintas': [f['pista'] for f in con_voto
                         if (f['oido']['cuela'] == 'si') != f['hay_voz']]}
    motores_ = {}
    for f in ok:
        m = motores_.setdefault(f['motor'], {'vale': 0, 'casi': 0, 'no': 0, 'mejor': 0})
        g = f['oido'].get('general')
        if g in m:
            m[g] += 1
        m['mejor'] += 1 if f['mejor'] else 0
    revision = {}
    for f in ok:
        if f['revision'] is None:
            continue
        r = revision.setdefault('pasa' if f['revision'] else 'no pasa',
                                {'vale': 0, 'casi': 0, 'no': 0})
        g = f['oido'].get('general')
        if g in r:
            r[g] += 1
    # el final, solo en las copias enteras: en una copia cortada se oyo el final de la copia
    enteras = [f for f in ok if f['cortado'] is not None and not f['copia_cortada']]
    final = {'oidas_enteras': len(enteras),
             'queja_y_cortado': sum(1 for f in enteras if f['queja_final'] and f['cortado']),
             'queja_sin_cortado': [f['pista'] for f in enteras
                                   if f['queja_final'] and not f['cortado']],
             'cortado_sin_queja': [f['pista'] for f in enteras
                                   if f['cortado'] and not f['queja_final']],
             'copias_cortadas_con_queja': sum(1 for f in ok if f['copia_cortada']
                                              and f['queja_final']),
             'copias_cortadas': sum(1 for f in ok if f['copia_cortada'])}
    return {'voz': voz, 'motores': motores_, 'revision': revision, 'final': final,
            'sin_clave': [f['ficha'] + f['letra'] for f in filas if 'error' in f]}


def calibra(ruta_votos, ruta_clave, carpeta):
    votos = json.load(io.open(ruta_votos, encoding='utf-8'))
    filas = cruza(votos, carpeta, ruta_clave)
    res = resumen(filas)
    destino = os.path.join(carpeta, 'calibracion_%s.json' % os.path.splitext(os.path.basename(ruta_votos))[0])
    guarda(destino, {'votos': os.path.basename(ruta_votos), 'filas': filas, 'resumen': res})
    return filas, res, destino


def prueba():
    """Una tanda de mentira con tres pistas votadas y una letra sin clave. Lo que tiene que salir es conocido."""
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix='calibra_prueba_')
    casos = []

    def mira(t, ok, sale=''):
        casos.append(bool(ok))
        print('%s  %s%s' % ('OK   ' if ok else 'FALLA', t, '' if ok else '   sale: %s' % (sale,)))

    try:
        def escribe(nombre, obj):
            guarda(os.path.join(tmp, nombre), obj)
        escribe('resultados.json', {'pistas': {
            'f1__m1__s1': {'medidas': {'tecnico': {'segundos': 120.0}}},
            'f1__m2__s1': {'medidas': {'tecnico': {'segundos': 120.0}}},
            'f2__m1__s1': {'medidas': {'tecnico': {'segundos': 90.0}}}}})
        escribe('voz.json', {'f1__m1__s1': {'hay_voz': False, 'cuota_max': 0.001},
                             'f1__m2__s1': {'hay_voz': True, 'cuota_max': 0.3},
                             'f2__m1__s1': {'hay_voz': True, 'cuota_max': 0.2}})       # el oido dice que no
        escribe('pulso.json', {k: {'casa': 'exacto'} for k in ('f1__m1__s1', 'f1__m2__s1', 'f2__m1__s1')})
        escribe('final.json', {'f1__m1__s1': {'final_db': 0.5, 'cortado': True},
                               'f1__m2__s1': {'final_db': -30.0, 'cortado': False},
                               'f2__m1__s1': {'final_db': 0.2, 'cortado': True}})
        escribe('revision.json', {'pistas': {'f1__m1__s1': {'pasa': True}, 'f1__m2__s1': {'pasa': False},
                                             'f2__m1__s1': {'pasa': True}}})
        escribe('clave.json', {'f1': {'A': {'clave': 'f1__m1__s1', 'motor': 'm1', 'semilla': 1},
                                      'B': {'clave': 'f1__m2__s1', 'motor': 'm2', 'semilla': 1}},
                               'f2': {'A': {'motor': 'm1', 'semilla': 1, 'copia_s': 60.0}}})
        escribe('votos.json', {'votos': {'f1': {'A': {'general': 'vale', 'cuela': 'no', 'nota': 'el final corta en seco'},
                                                'B': {'general': 'no', 'cuela': 'si', 'nota': ''}},
                                         'f2': {'A': {'general': 'casi', 'cuela': 'no', 'nota': 'acaba muy abrupto'},
                                                'C': {'general': 'vale'}}},
                               'mejor': {'f1': 'A'}})
        filas, r, destino = calibra(os.path.join(tmp, 'votos.json'), os.path.join(tmp, 'clave.json'), tmp)
        mira('voz: el detector y el oido coinciden en 2 de 3, y dice cual no',
             (r['voz']['con_voto'], r['voz']['coinciden'], r['voz']['distintas']) == (3, 2, ['f2__m1__s1']), r['voz'])
        mira('motores: m1 un vale, un casi y la mejor; m2 un no',
             r['motores'] == {'m1': {'vale': 1, 'casi': 1, 'no': 0, 'mejor': 1}, 'm2': {'vale': 0, 'casi': 0, 'no': 1, 'mejor': 0}},
             r['motores'])
        mira('revision: lo que pasa le vale o casi; lo que no pasa, no',
             r['revision'] == {'pasa': {'vale': 1, 'casi': 1, 'no': 0}, 'no pasa': {'vale': 0, 'casi': 0, 'no': 1}}, r['revision'])
        mira('final: la queja coincide con el corte en la copia entera',
             (r['final']['oidas_enteras'], r['final']['queja_y_cortado'], r['final']['queja_sin_cortado'],
              r['final']['cortado_sin_queja']) == (2, 1, [], []), r['final'])
        mira('final: la copia mas corta que la pista no cuenta para el juez, y se dice',
             (r['final']['copias_cortadas'], r['final']['copias_cortadas_con_queja']) == (1, 1), r['final'])
        mira('la letra sin clave se dice y no se inventa', r['sin_clave'] == ['f2C'], r['sin_clave'])
        frases = {'se corta al final': True, 'corta el final a medias': True, 'sin un final real': True,
                  'el final es bonito': False, 'la voz corta las frases': False}
        sale = {t: bool(QUEJA_FINAL.search(t)) for t in frases}
        mira('la queja de final se reconoce en sus formas, y una nota sin queja no cuenta', sale == frases, sale)
        mira('sin "clave", la pista sale de ficha, motor y semilla',
             any(f.get('pista') == 'f2__m1__s1' for f in filas), [f.get('pista') for f in filas])
        mira('escribe calibracion_votos.json en la tanda', os.path.basename(destino) == 'calibracion_votos.json'
             and os.path.exists(destino), destino)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('%d de %d' % (sum(casos), len(casos)))
    return 0 if all(casos) else 1


def main():
    if '--prueba' in sys.argv:
        return prueba()
    a = dict(x.split('=', 1) for x in sys.argv[1:] if x.startswith('--') and '=' in x)
    if not (a.get('--votos') and a.get('--clave') and a.get('--carpeta')):
        print(__doc__)
        return 1
    filas, res, destino = calibra(a['--votos'], a['--clave'], a['--carpeta'])
    for f in filas:
        if 'error' in f:
            print('%-11s %s  %s' % (f['ficha'], f['letra'], f['error']))
            continue
        print('%-11s %s  %-9s s%-5s %-5s %s  voz %-7s %-6s tempo %-7s rev %s'
              % (f['ficha'], f['letra'], f['motor'], f['semilla'], f['oido'].get('general'),
                 '*' if f['mejor'] else ' ', f['voz_max'], f['oido'].get('cuela') or '-',
                 f['tempo'], {True: 'pasa', False: 'no', None: '-'}[f['revision']]))
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print(destino)
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    sys.exit(main())
