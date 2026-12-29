# -*- coding: utf-8 -*-
r"""La tabla de aciertos de cada juez, sacada de los ficheros que escriben sus validaciones.

Lee MUSIC_JUDGES_RESULTS, o la carpeta de --resultados, y escribe la tabla en Markdown y en ingles, para el README.
Un fichero que falta sale como «not measured»: no se rellena con un numero de memoria.

    python -P resumen.py [--resultados CARPETA]
"""
import io
import json
import os
import statistics
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import cola                                                         # noqa: E402
import final                                                        # noqa: E402
import mide                                                         # noqa: E402
import pulso                                                        # noqa: E402
import rutas                                                        # noqa: E402
import voz                                                          # noqa: E402

FALTA = 'not measured'
# los nombres salen de quien escribe cada fichero: una sola copia de cada nombre
F_PULSO, F_TEMPO = os.path.basename(pulso.VALIDA), os.path.basename(mide.TEMPO_SALIDA)
F_VOZ, F_FINAL = os.path.basename(voz.VALIDA), os.path.basename(final.VALIDA)
F_LETRA, F_COLAS, F_COLA = (os.path.basename(mide.REAL_SALIDA), os.path.basename(cola.COLAS),
                            os.path.basename(cola.VALIDA))


def _lee(carpeta, nombre):
    p = os.path.join(carpeta, nombre)
    return json.load(io.open(p, encoding='utf-8')) if os.path.exists(p) else None


def _tempo(t):
    ex = sum(1 for e in t if e['casa'] == 'exacto')
    oc = sum(1 for e in t if e['casa'] in ('exacto', 'octava'))
    return ('%d/%d within 4 %%; %d/%d counting double, half, triple or third (MIREX Acc2)'
            % (ex, len(t), oc, len(t)))


def filas(carpeta):
    """[(juez, material, resultado, fichero)]."""
    out = []
    t = _lee(carpeta, F_PULSO)
    out.append(('Tempo (`pulso.py`, beat_this)', 'GuitarSet: %d guitar pieces with human tempo annotations' % len(t)
                if t else 'GuitarSet', _tempo(t) if t else FALTA, F_PULSO))
    t = _lee(carpeta, F_TEMPO)
    out.append(('Tempo baseline (`mide.tempo`, no model)', 'the same %d pieces' % len(t) if t else 'GuitarSet',
                _tempo(t) if t else FALTA, F_TEMPO))
    v = _lee(carpeta, F_VOZ)
    if v and v.get('corte') is not None:
        out.append(('Vocals present (`voz.py`)',
                    'MUSDB18, 7-second excerpts: %d mixtures with audible vocals, and %d accompaniments without vocals'
                    % (len(v['con_voz']), len(v['sin_voz'])),
                    'cut %.4f (vocal share of the worst 5 s window); misses %d/%d with vocals; flags %d/%d without vocals'
                    % (v['corte'], v['fallos_con_voz'], len(v['con_voz']), v['fallos_sin_voz'], len(v['sin_voz'])),
                    F_VOZ))
    else:
        out.append(('Vocals present (`voz.py`)', 'MUSDB18', FALTA, F_VOZ))
    f = _lee(carpeta, F_FINAL)
    if f and f.get('corte_db') is not None:
        ne, nc, k = len(f['enteras']), len(f['cortadas']), f['corte_db']
        # el volumen solo, desde las listas del propio fichero: asi se ve lo que aporta la regla del golpe fuerte
        solo_e, solo_c = sum(x >= k for x in f['enteras']), sum(x < k for x in f['cortadas'])
        con_apaga = all('apaga_s' in r['entera'] for r in f.get('filas') or [{'entera': {}}])
        regla = ('cut %+.1f dB and under %.2f s to fade' % (k, final.APAGA_MIN_S) if con_apaga
                 else 'cut %+.1f dB (file made before the fade rule: loudness only)' % k)
        extra = ('; by loudness alone: detects %d/%d and flags %d/%d. The fade threshold was chosen on these same songs'
                 % (nc - solo_c, nc, solo_e, ne) if con_apaga else '')
        out.append(('Ending cut while music plays (`final.py`)',
                    'Jam-ALT, Spanish: %d real endings, and the same songs cut at 35 %% and 65 %% (%d cuts)' % (ne, nc),
                    '%s; detects %d/%d cuts; flags %d/%d real endings as cut%s'
                    % (regla, nc - f['fallos_cortadas'], nc, f['fallos_enteras'], ne, extra),
                    F_FINAL))
    else:
        out.append(('Ending cut while music plays (`final.py`)', 'Jam-ALT', FALTA, F_FINAL))
    j = _lee(carpeta, F_LETRA)
    if j:
        ls = [x['letra'] for x in j.values() if x.get('letra')]
        err = sum(x['wer'] * x['n_pedidas'] for x in ls)
        pal = sum(x['n_pedidas'] for x in ls)
        recetas = sorted({str(x.get('receta')) for x in j.values()})
        aviso = '' if recetas == [mide.RECETA] else '; recipe %s, not %s' % (', '.join(recetas), mide.RECETA)
        out.append(('Lyrics WER (`mide.py`, Whisper large-v3-turbo)',
                    'Jam-ALT, Spanish: %d songs with hand-checked lyrics' % len(ls),
                    'corpus WER %.3f (published for Whisper large-v3 on the same songs: %.3f); median per song %.3f%s'
                    % (err / pal, mide.WER_PUBLICADO, statistics.median(x['wer'] for x in ls), aviso),
                    F_LETRA))
    else:
        out.append(('Lyrics WER (`mide.py`, Whisper large-v3-turbo)', 'Jam-ALT', FALTA, F_LETRA))
    c = _lee(carpeta, F_COLAS)
    if c:
        p = [100 * x['cola'] / (x['dura'] - x['muda']) for x in c.values()]
        k = cola.corte(os.path.join(carpeta, F_COLAS))
        out.append(('Music after the last vocal (`cola.py`)',
                    'Jam-ALT: %d songs in %d languages with line timings' % (len(c), len({x['lengua'] for x in c.values()})),
                    'cut %.1f %% of the song (the %dth percentile of real songs); %d/%d real songs are above it'
                    % (k, int(round(cola.CUANTIL * 100)), sum(x > k for x in p), len(p)),
                    F_COLAS))
    else:
        out.append(('Music after the last vocal (`cola.py`)', 'Jam-ALT', FALTA, F_COLAS))
    cv = _lee(carpeta, F_COLA)
    if cv:
        out.append(('Last vocal detector (`cola.py --valida`)',
                    'MUSDB18 vocal stems and Jam-ALT line timings',
                    '%.1f %% of 50 ms frames wrong on %d MUSDB18 excerpts; last vocal within 3 s in %d/%d Jam-ALT songs (median error %.1f s)'
                    % (100 * cv['musdb']['tramos_mal'], cv['musdb']['extractos'], cv['jamalt']['a_menos_de_3_s'],
                       cv['jamalt']['canciones'], cv['jamalt']['error_mediano_s']),
                    F_COLA))
    else:
        out.append(('Last vocal detector (`cola.py --valida`)', 'MUSDB18 and Jam-ALT', FALTA, F_COLA))
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                              # noqa: BLE001
        pass
    carpeta = rutas.RESULTADOS
    if '--resultados' in sys.argv:
        carpeta = sys.argv[sys.argv.index('--resultados') + 1]
    print('| judge | annotated material | result | file |')
    print('|---|---|---|---|')
    for fila in filas(carpeta):
        print('| %s |' % ' | '.join(fila))
    return 0


if __name__ == '__main__':
    sys.exit(main())
