# -*- coding: utf-8 -*-
r"""Las rutas de los jueces, escritas UNA vez. Salen de variables de entorno, con un valor por defecto dentro de
esta carpeta. Dos copias de la misma ruta no dan error el dia que se separan: el juez busca en un sitio y la
validacion escribe en otro.

    MUSIC_JUDGES_DATA         los conjuntos de datos (por defecto ./data):
                                jam-alt/subsets/<lengua>/audio/*.mp3 y metadata.jsonl   Jam-ALT
                                musdb7/**/*.stem.mp4                                       MUSDB18, extractos de 7 s
                                guitarset/00_*_comp.jams y 00_*_comp_mic.wav               GuitarSet
    MUSIC_JUDGES_RESULTS      lo que escriben las validaciones, y de donde leen los jueces su corte (./results)
    MUSIC_JUDGES_MODELS       los modelos que se bajan solos, como el del separador de voz (./models)
    MUSIC_JUDGES_WHISPER      el Whisper de la letra en la tarjeta (openai/whisper-large-v3-turbo)
    MUSIC_JUDGES_WHISPER_CPU  el Whisper de la letra en el procesador, para faster-whisper (large-v3-turbo)
"""
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.environ.get('MUSIC_JUDGES_DATA') or os.path.join(AQUI, 'data')
RESULTADOS = os.environ.get('MUSIC_JUDGES_RESULTS') or os.path.join(AQUI, 'results')
MODELOS = os.environ.get('MUSIC_JUDGES_MODELS') or os.path.join(AQUI, 'models')
WHISPER = os.environ.get('MUSIC_JUDGES_WHISPER') or 'openai/whisper-large-v3-turbo'
WHISPER_CPU = os.environ.get('MUSIC_JUDGES_WHISPER_CPU') or 'large-v3-turbo'

JAMALT = os.path.join(DATOS, 'jam-alt')
JAMALT_ES = os.path.join(JAMALT, 'subsets', 'es')
MUSDB = os.path.join(DATOS, 'musdb7')
GUITARSET = os.path.join(DATOS, 'guitarset')


def resultado(nombre):
    """La ruta de un fichero de `MUSIC_JUDGES_RESULTS`. No crea nada: crea la carpeta quien escribe."""
    return os.path.join(RESULTADOS, nombre)
