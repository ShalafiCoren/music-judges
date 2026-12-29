# NOTAS de music-judges

Copia limpia de los jueces de música, preparada para publicarla más tarde. No se ha publicado nada. Los originales no
se han modificado.

## Qué versión del original sigue

| fichero del original | modificado el | en la copia |
|---|---|---|
| `final.py` | 29-dic, 11:00 | `final.py` |
| `revision.py`, `calibra.py` | 29-dic, 10:58 | `revision.py`, `calibra.py` |
| `cola.py`, `voz.py`, `oido_cpu.py` | 27-dic | los mismos |
| `motores.py` (solo `es_instrumental`) | 26-dic | dentro de `tanda.py` |
| `mide.py` | 30-oct | `mide.py` |
| `json_seguro.py`, `pcm.py` | 29-oct | los mismos |
| `pulso.py` | 17-oct | `pulso.py` |

**El original cambió durante la copia.** Leí `final.py`, `revision.py` y `calibra.py` a las 10:48. Los tres cambiaron
entre las 10:58 y las 11:00. La validación de finales se volvió a escribir a las 10:59. Comparé cada fichero con mi
lectura anterior, que está en el registro de la sesión:

- `final.py` trae una regla nueva, `apaga_s`. Un final fuerte solo cuenta como corte si la música tarda menos de
  0,15 s en apagarse. La copia sigue esta regla. Con la regla vieja salían cortados 3 de 20 finales reales; con la
  nueva, 0 de 20.
- `calibra.py` cuenta también «corta al final» como queja de final. La copia lo sigue, con un caso de prueba más.
- `revision.py` añade al aviso de final cortado «en la entrega, la música baja poco a poco». La copia no lo sigue.
  Esa bajada la hace `master.py`, que se queda fuera.

Comprobé que la validación nueva cuadra con la regla nueva. Recalculé el corte y los fallos desde las filas del
fichero, con el código de la copia. Salen un corte de −11,20 dB y 0 y 0 fallos, igual que lo guardado. Solo por
volumen salen 3 y 0.

## Ficheros incluidos (25)

| fichero | qué es | origen |
|---|---|---|
| `final.py` | el final cortado con la música sonando | copiado y adaptado |
| `voz.py` | si hay voz: separa la voz y mide su parte de la energía | copiado y adaptado |
| `cola.py` | la música que sigue después de la última voz | copiado y adaptado |
| `pulso.py` | el tempo con beat_this | copiado y adaptado |
| `mide.py` | lo técnico, la letra (WER) y el tempo clásico de referencia | copiado y adaptado |
| `oido_cpu.py` | la letra con Whisper en el procesador | copiado y adaptado |
| `revision.py` | la revisión de una tanda: qué pasa, qué toma se entrega, qué semilla se repite | copiado y adaptado |
| `calibra.py` | los jueces contra los votos de una escucha a ciegas | copiado y adaptado |
| `json_seguro.py`, `pcm.py` | escribir JSON sin dejarlo a medias; leer audio con ffmpeg | copiados |
| `rutas.py` | las rutas, con variables de entorno y valores por defecto dentro de la carpeta | nuevo |
| `tanda.py` | hace `resultados.json` desde una carpeta de audios; lee las fichas | nuevo |
| `resumen.py` | la tabla de aciertos del README, desde los ficheros de validación | nuevo |
| `pruebas.py` | corre todas las pruebas que no necesitan modelos ni datos | nuevo |
| `README.md`, `NOTAS.md`, `LICENSE`, `requirements.txt`, `.gitignore` | | nuevos |
| `results/`: `cola_jamalt`, `final_jamalt`, `jam_alt_es`, `tempo_guitarset`, `tempo_guitarset_beatthis` y `voz_musdb` (`.json`) | los ficheros de la validación | copiados byte a byte, por decisión del dueño |

## Ficheros que se quedan fuera (50 de los 60 del original)

| ficheros | motivo |
|---|---|
| `ace_api.py`, `acemusic.py`, `heartmula.py`, `motores.py`, `piloto.py`, `pide.py`, `web_pedidos.py`, `web_pedidos.html`, `Musica.vbs`, `revisa_tanda.sh`, `revisa_y_repite.sh` | lanzan los motores de música de esta máquina o su cola de pedidos |
| `letrista.py` | escribe la ficha con el motor de texto local de esta máquina |
| `master.py` | prepara las copias de entrega; no es un juez |
| `referencia.py` | prepara una canción de referencia para un motor; sus modelos ya no están |
| `tiempos.py` | corta un vídeo a la canción; no es un juez |
| `tarjeta.py` | reparte la tarjeta gráfica de esta máquina entre herramientas |
| `inventario.py`, `traslado.py` | la lista y las pruebas para llevar la música a otra máquina de casa |
| `convierte_voz.py`, `ajustes_rvc.py`, `parecido_voz.py`, `entrena_voz.vbs`, `tanda_voz_casa.sh` | cambian una voz por otra; sus modelos ya no están |
| `simbolica.py`, `acompana.py`, `canta.py`, `diffsinger.py`, `letra_es.py`, `silabas.py` | componen música o generan voz cantada; no son jueces |
| `estetico.py`, `estetico_informe.py`, `jueces.py`, `juez_oido.py`, `parejas.py`, `parejas_plantilla.html`, `parejas_solucion.html`, `prueba_parejas.py` | bancos de gusto y el juez entrenado con votos por parejas; no están en el encargo |
| `oido_flamingo.py`, `estructura.py`, `asr_qwen.py` | otros oídos y otro reconocedor, a prueba; no los usa la revisión |
| `tonalidad.py`, `tonalidad_essentia.py` | la tonalidad: no está en el encargo, no la usa la revisión y essentia corre aquí en WSL |
| `escucha.py`, `escucha_motores.py`, `estudio.py`, `estudio_plantilla.html`, `estilos.py`, `estilos_catalogo.json`, `estilos_plantilla.html` | páginas de esta máquina: la escucha a ciegas, el estudio y el catálogo de estilos |
| `LEEME.md` | la guía de la máquina; la sustituyen el README y estas notas |

Tampoco van los conjuntos de datos ni las canciones de la carpeta de trabajo de música. `.gitignore` deja fuera
`data/`, `models/` y lo que se escriba en `results/`, salvo los seis ficheros de la validación.

## Cambios

En todos los ficheros copiados:

- Fuera los nombres de personas, las fechas, las anécdotas y las rutas absolutas de la máquina.
- Las rutas salen de `rutas.py`: `MUSIC_JUDGES_DATA`, `MUSIC_JUDGES_RESULTS`, `MUSIC_JUDGES_MODELS`,
  `MUSIC_JUDGES_WHISPER` y `MUSIC_JUDGES_WHISPER_CPU`. Por defecto, `data/`, `results/` y `models/` dentro de la
  carpeta.
- Los comentarios siguen en español.

Por fichero:

| fichero | cambio |
|---|---|
| `json_seguro.py` | `guarda()` crea la carpeta de destino |
| `final.py` | la regla `apaga_s` del original nuevo; `cortado()` y `cuenta_fallos()`; el corte por volumen sale a `corte_de()`, que se puede probar; `corte_guardado()`; `--fichero`; `--prueba` con 12 casos; la caché exige las cuatro medidas |
| `cola.py` | `anota()`, nueva: escribe `cola_jamalt.json`, que en el original no tiene programa que lo escriba; `separa_para_validar()`; `corte()` acepta otro fichero; `--prueba` con 8 casos y una canción de mentira en MP3 |
| `voz.py` | `corte_guardado()` y `--fichero`; conserva su propio lector de audio, porque la validación se hizo con él |
| `pulso.py` | usa el criterio de `mide.tempo_casa` en vez de una copia; el tempo pedido sale de la ficha; `--fichero` |
| `mide.py` | `prueba()` recibe la pista instrumental como argumento; `prueba_cuentas()`, nueva, con 12 casos; la voz de Windows sale de `MUSIC_JUDGES_TTS_VOZ`; fuera `trozos()`, `palabras()`, `espectro()` y `a_mp3()`, que solo usan ficheros que se quedan fuera |
| `oido_cpu.py` | fuera la dependencia de `parejas.py` y `calma()`; `--compara-jamalt` sustituye a una prueba con tandas de esta máquina |
| `revision.py` | funciona solo: lee la tanda y sus `fichas/`; dice qué pistas no tienen ficha; los textos no se dirigen a una persona |
| `calibra.py` | funciona solo, con `--votos=`, `--clave=` y `--carpeta=`; la clave sale de un JSON o de la página HTML; `copia_s` opcional; `--prueba` con 9 casos |
| `tanda.py` | nuevo: en el original, `resultados.json` lo escribe `piloto.py`, que lanza los motores; el idioma de la ficha es un código de Whisper, igual para los dos reconocedores |

## Pruebas

`pruebas.py`, dentro de la carpeta, con `python -I`, prioridad baja y afinidad de 4 CPUs, dos veces seguidas. Estas
son las pasadas con el código final, después del último cambio de `tanda.py`:

| pasada | resultado | tiempo |
|---|---|---|
| 1 | 9 de 9 | 7,0 s |
| 2 | 9 de 9 | 5,0 s |

Antes de ese cambio, otras dos pasadas dieron también 9 de 9, en 3,2 s y 2,9 s. No he medido por qué tardaron menos.

Las 9 comprobaciones, iguales en las dos pasadas:

| comprobación | resultado |
|---|---|
| `final.py --prueba` | 12 de 12 |
| `cola.py --prueba` | 8 de 8 |
| `mide.py --prueba-cuentas` | 12 de 12 |
| `revision.py --prueba` | 19 de 19 |
| `calibra.py --prueba` | 9 de 9 |
| `tanda.py --prueba` | 7 de 7 |
| los 13 módulos se importan sin cargar torch ni ningún modelo | sí |
| `resumen.py` sin ficheros de validación | 7 filas, las 7 con «not measured» |
| ficheros nuevos en la carpeta al acabar | ninguno |

Controles positivos, para saber que las pruebas ven el fallo:

- Con `APAGA_MIN_S = 0`, `final.py --prueba` da 10 de 12. Con `APAGA_MIN_S = 99`, también 10 de 12, en otros dos casos.
- Rompí a propósito una copia aparte. Anulé la regla de finales e hice que se cargara torch al importar. Ahí
  `pruebas.py` da 6 de 9 y sale con código 1. Fallan `final.py`, `tanda.py` de principio a fin y la importación.

La tabla del README sale de `resumen.py` sobre los ficheros de validación del original.

Verificador: `verifica.py` dice LIMPIA, con su versión que lee todos los ficheros, también `LICENSE`.

## Lo que no se ha lanzado

Necesita modelos, la tarjeta gráfica o los conjuntos de datos:

- `final.py --valida`, `voz.py --valida`, `pulso.py --valida`, `cola.py --anota`.
- `mide.py --real`, `mide.py --real-tempo` y `mide.py --prueba` (voz de Windows y Whisper en la tarjeta).
- `oido_cpu.py --compara-jamalt`.
- `cola.py --separa-validacion` y `cola.py --valida`.
- Los `--mide` y `--fichero` de `voz.py` y `pulso.py`, y `tanda.py --letra`.

Leí `metadata.jsonl` de Jam-ALT y los ficheros de validación para comprobar los formatos y la tabla. No lancé ningún
juez sobre los conjuntos de datos. Comprobé `cola_jamalt.json` en las 20 canciones en español. Su última voz es el
final de la última línea anotada, como la calcula `anota()`.

Los enlaces de descarga del README no se han comprobado, porque la copia se hizo sin red.

## Dudas

1. **Los ficheros de validación van, en `results/`.** Lo decidió el dueño. Sabía que vienen de colecciones de otros y
   que dos líneas salen como adultas. Esas dos líneas están en `jam_alt_es.json`, dentro de lo que transcribió
   Whisper de las canciones. No las he leído. `verifica.py` da LIMPIA con `--permite-adulto jam_alt_es.json`. El
   README dice que cada canción de Jam-ALT conserva su licencia.
2. **La regla nueva de finales se eligió con las mismas 20 canciones que la puntúan.** El umbral queda a un tramo
   de 50 ms de los finales reales más cercanos. Haría falta otra tanda de canciones para validarlo aparte.
3. **Las cuentas de votos de `revision.py`** («7 tomas: 4 vale, 3 casi») se hicieron con la regla vieja de finales.
   Con la nueva, alguna de esas tomas puede dejar de contar como cortada.
4. **El LEEME del original no está al día.** Para el juez de finales sigue diciendo «3 de los 20», y el código ya da
   0 de 20. No lo toqué, porque los originales no se modifican.
5. **`voz_musdb.json` es de una versión anterior de `voz.py`**, de antes de medir la cola. No he comprobado si la
   cuenta de la voz cambió desde entonces.
6. **El detector de la última voz no tiene número**: `cola_valida.json` no existe en la máquina.
7. **GuitarSet ya no está en la máquina.** Para repetir la validación del tempo hay que bajarlo otra vez.
8. **`voz.py` y `final.py` usan dos lectores de audio distintos.** Unirlos pide repetir la validación de la voz.
9. **Falta un generador de la página de escucha.** `calibra.py` lee el formato que exporta `escucha.py`, que se queda
   fuera. El formato está escrito en el docstring de `calibra.py`.
10. **El juez de tonalidad** (essentia, 25 de 30 en GuitarSet) podría añadirse. No está en el encargo y aquí corre en
    WSL.
