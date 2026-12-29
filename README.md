# music-judges

Judges that review an AI-generated song without anyone listening to it. They answer five questions about each take:

- Is the tempo the one that was asked for?
- Is there a voice where the song has lyrics, and no voice in an instrumental?
- Does the song stop while the music is still playing?
- How much of the requested lyrics can be heard (word error rate)?
- Does the music go on too long after the last sung line?

Each judge was run on real music annotated by people before it was allowed to decide anything. Its threshold comes
from that data, and the table below says how often it is wrong there.

## Why

Generated songs fail in a few recurring ways: the ending stops in the middle of a bar, a voice leaks into an
instrumental, the tempo is not the requested one, the lyrics are not sung, or the song ends with a minute of the same
chords. A listener notices these at once, but a batch of dozens of takes is too long to listen to. These judges reject
or flag those takes first, so that a person only listens to the takes that can be delivered.

A judge is not trusted because its idea sounds reasonable. The classic tempo estimator in `mide.py` is a good
example: it looks fine on paper and gets 16 of 30 real pieces right, because it confuses the beat with its
subdivision. It stays in the repository as the baseline; the tempo judge is `pulso.py`.

## Accuracy on real annotated music

| judge | annotated material | result | file |
|---|---|---|---|
| Tempo (`pulso.py`, beat_this) | GuitarSet: 30 guitar pieces with human tempo annotations | 27/30 within 4 %; 30/30 counting double, half, triple or third (MIREX Acc2) | tempo_guitarset_beatthis.json |
| Tempo baseline (`mide.tempo`, no model) | the same 30 pieces | 16/30 within 4 %; 17/30 counting double, half, triple or third (MIREX Acc2) | tempo_guitarset.json |
| Vocals present (`voz.py`) | MUSDB18, 7-second excerpts: 40 mixtures with audible vocals, and 40 accompaniments without vocals | cut 0.0031 (vocal share of the worst 5 s window); misses 1/40 with vocals; flags 1/40 without vocals | voz_musdb.json |
| Ending cut while music plays (`final.py`) | Jam-ALT, Spanish: 20 real endings, and the same songs cut at 35 % and 65 % (40 cuts) | cut -11.2 dB and under 0.15 s to fade; detects 40/40 cuts; flags 0/20 real endings as cut; by loudness alone: detects 40/40 and flags 3/20. The fade threshold was chosen on these same songs | final_jamalt.json |
| Lyrics WER (`mide.py`, Whisper large-v3-turbo) | Jam-ALT, Spanish: 20 songs with hand-checked lyrics | corpus WER 0.152 (published for Whisper large-v3 on the same songs: 0.224); median per song 0.132 | jam_alt_es.json |
| Music after the last vocal (`cola.py`) | Jam-ALT: 79 songs in 4 languages with line timings | cut 15.2 % of the song (the 90th percentile of real songs); 8/79 real songs are above it | cola_jamalt.json |
| Last vocal detector (`cola.py --valida`) | MUSDB18 and Jam-ALT | not measured | cola_valida.json |

The table is the output of `python -P resumen.py`, run on the validation files of the original runs. A missing file
prints "not measured"; the script never fills a cell from memory. Those validation files are in `results/`, so the
ending, vocal and tail judges work right after cloning, without the datasets. They name the songs of the datasets, and
`jam_alt_es.json` also holds the Whisper transcription of each Spanish song. That text comes from Jam-ALT songs, and
each song keeps its own license (see "Data"). Run the validations to make your own files.

How to read it:

- **Endings.** The 0/20 is an in-sample number: the fade threshold was chosen on these 20 songs. With loudness alone,
  the judge flags 3 of 20 real endings, songs that really end on a hard hit. Those three take 0.2 to 0.4 s to fade;
  the 40 cut versions take 0 or 0.05 s.
- **Vocals.** `voz_musdb.json` was written by an earlier version of `voz.py`, before it measured the tail after the
  last vocal.
- **Lyrics.** The WER is measured on the full mix, without separating the voice first, so it is meant to compare
  engines under the same conditions. `mide.compara` removes case, accents, punctuation and `[section]` tags before
  counting. That normalization may differ from the paper's (arXiv 2408.06370), so the published number is a
  reference, not a strict comparison.
- **Tail.** By construction, 1 real song in 10 is above the cut. A song that fails only this check gets another take,
  so the cost of that error is one more generation.
- **Last vocal.** The validation code exists (`cola.py --separa-validacion` and `--valida`), but it was not run.

## Requirements

- Python 3.11 or later, because the commands use `python -P`. Tested with Python 3.12.
- numpy.
- `ffmpeg` and `ffprobe` on the PATH. The self-test of `cola.py` writes an MP3, so ffmpeg needs libmp3lame (most builds
  include it).

Optional, depending on the judge:

| judge | needs | runs on |
|---|---|---|
| `final.py`, `revision.py`, `calibra.py`, `tanda.py`, `resumen.py`, `cola.py --anota` and `--corte` | nothing more | CPU |
| `voz.py`, `cola.py --separa-validacion` | audio-separator and torch. The BS-RoFormer checkpoint `model_bs_roformer_ep_317_sdr_12.9755.ckpt` is downloaded by audio-separator into `MUSIC_JUDGES_MODELS/separacion` on first use | GPU recommended |
| `pulso.py` | beat_this and torch | CPU (`--cuda` for the GPU) |
| `mide.py --real`, `tanda.py --letra` | torch and transformers. Downloads `openai/whisper-large-v3-turbo` | CUDA GPU (float16) |
| `oido_cpu.py`, `tanda.py --letra-cpu` | faster-whisper | CPU |
| `mide.py --prueba` (the lyrics controls) | the lyrics judge, plus Windows speech synthesis (System.Speech) with a Spanish voice | Windows and a CUDA GPU |

The vocal and tempo rows of the table were made with Python 3.12.10, numpy 2.5.4, audio-separator 0.47.0, beat-this
1.1.0 and torch 2.14.1 (CUDA 13.0). The environment of the lyrics run is not known.

## Installation

```
git clone <this repository>
cd music-judges
python -m pip install -r requirements.txt
python -I pruebas.py
```

Then install the optional packages of the judges you need, following each project's instructions: audio-separator,
beat_this (CPJKU), transformers, faster-whisper, and a torch build for your hardware.

## Data

The datasets are not included. Download them and put them under `MUSIC_JUDGES_DATA` (default `./data`):

| dataset | used by | source | layout |
|---|---|---|---|
| Jam-ALT | `final.py --valida`, `mide.py --real`, `cola.py --anota`, `oido_cpu.py --compara-jamalt` | Hugging Face dataset `jamendolyrics/jam-alt` | `jam-alt/subsets/<language>/audio/*.mp3` and `jam-alt/subsets/<language>/metadata.jsonl`, as in the dataset repository |
| MUSDB18, 7-second excerpts | `voz.py --valida`, `cola.py --separa-validacion` | the `musdb` Python package downloads them with `musdb.DB(download=True)` | `musdb7/**/*.stem.mp4` |
| GuitarSet | `pulso.py --valida`, `mide.py --real-tempo` | GuitarSet (Xi et al., ISMIR 2018), on Zenodo: `annotation.zip` and `audio_mono-mic.zip` | `guitarset/00_*_comp.jams` and `guitarset/00_*_comp_mic.wav`, in one folder |

`final.py` and `mide.py --real` use the Spanish subset of Jam-ALT (20 songs); `cola.py --anota` uses the four
languages (79 songs). The line timings come from the `lines` field of `metadata.jsonl`. Each Jam-ALT song has its own
Creative Commons license in the `license_type` field. Check the licenses of MUSDB18 and GuitarSet on their pages before
you use or share their audio.

Environment variables, all optional:

| variable | default | what |
|---|---|---|
| `MUSIC_JUDGES_DATA` | `./data` | the datasets |
| `MUSIC_JUDGES_RESULTS` | `./results` | the validation files; the judges read their thresholds from here |
| `MUSIC_JUDGES_MODELS` | `./models` | the models that download themselves, such as the vocal separator |
| `MUSIC_JUDGES_WHISPER` | `openai/whisper-large-v3-turbo` | the Whisper of the lyrics judge on the GPU |
| `MUSIC_JUDGES_WHISPER_CPU` | `large-v3-turbo` | the faster-whisper model of `oido_cpu.py`, or the folder of a converted model |
| `MUSIC_JUDGES_TTS_VOZ` | `Microsoft Helena Desktop` | the Windows voice of the lyrics controls |

## Usage

### 1. Validate the judges

Each validation writes its file in `MUSIC_JUDGES_RESULTS`. The ending, vocal and tail judges read their thresholds
from there. Without that file they answer "unknown" (`None`), and the review counts that as a failure instead of
guessing.

```
python -P final.py --valida        # endings, Jam-ALT, CPU
python -P cola.py --anota          # tail after the last vocal, Jam-ALT line timings, CPU
python -P voz.py --valida          # vocals, MUSDB18, separator (GPU recommended)
python -P pulso.py --valida        # tempo, GuitarSet, beat_this
python -P mide.py --real-tempo     # tempo baseline, GuitarSet, CPU
python -P mide.py --real           # lyrics WER, Jam-ALT, CUDA GPU
python -P resumen.py               # the accuracy table
```

### 2. Judge a batch

A batch is a folder with the audio files, and a `fichas/` folder with what was asked of each song (the "song sheet").
The key of a take is its file name without the extension. If the name has the form `<sheet>__<engine>__s<seed>`, the
review compares the takes of the same sheet and engine, and asks for a new seed when none of them passes.

```
BATCH/
  fichas/sea.json                 {"duracion": 90, "bpm": 120, "idioma": "es",
                                   "encargo": "a cumbia at 120 bpm about the sea",
                                   "letra": "[Verse]\nthe tide comes in ..."}
  sea__engineA__s1.mp3
  sea__engineA__s2.mp3
```

A sheet without `letra`, or with lyrics made only of `[section]` tags, is an instrumental. The tempo is a hard
requirement only when the request text itself asks for it (for example "120 bpm"); otherwise a wrong tempo is a
warning.

```
python -P tanda.py BATCH                          # technical measures -> BATCH/resultados.json
python -P final.py --mide BATCH/resultados.json   # -> BATCH/final.json
python -P voz.py --mide BATCH/resultados.json     # -> BATCH/voz.json (vocals and tail)
python -P pulso.py --mide BATCH/resultados.json   # -> BATCH/pulso.json
python -P revision.py BATCH                       # -> BATCH/revision.json
```

`revision.json` says which takes pass and why the others fail, which take to deliver for each sheet and engine, and
which seeds to try next. Every file has one writer: a judge never rewrites another judge's file.

One file at a time: `final.py --fichero song.mp3`, `voz.py --fichero song.mp3`, `pulso.py --fichero song.mp3`.

### 3. Compare the judges with blind listening

`calibra.py` puts three things side by side for each take: the votes of a blind listening test, the key that says
which take was behind each letter, and what the judges measured.

```
python -P calibra.py --votos=VOTES.json --clave=KEY.json --carpeta=BATCH
```

The formats are in the docstring of `calibra.py`. The key can also be read from an HTML listening page that carries
it in base64 inside an `atob("...")` call. The complaint phrases about endings are matched in Spanish
(`QUEJA_FINAL`); change that expression for notes in another language.

## Tests

```
python -I pruebas.py
```

It runs, each in its own process, the self-tests that need no model, no GPU and no dataset: `final.py --prueba`,
`cola.py --prueba`, `mide.py --prueba-cuentas`, `revision.py --prueba`, `calibra.py --prueba` and
`tanda.py --prueba`. That is 67 cases on synthetic signals and fake batches. It also checks three more things: the 13
modules import without loading torch, transformers, faster-whisper, audio-separator or beat_this; `resumen.py` prints
"not measured" when there are no validation files; and no test leaves files in the repository folder. Expected
output: `9 de 9`.

The validations (`--valida`, `--real`, `--real-tempo`, `--anota`) are not tests: they need the datasets and, for some
judges, a GPU.

## Limits

- The judges look for failures. They do not say whether a song is good, or whether it sounds like the requested style.
  A person decides that.
- The material is small: 30 guitar pieces for tempo, 40 and 40 seven-second excerpts for vocals, 20 Spanish songs for
  endings and lyrics, 79 songs for the tail. A threshold from 20 songs can move with more data.
- The fade threshold of the ending judge was chosen on the same songs that score it.
- The tempo judge was validated on solo guitar only.
- The lyrics judge was validated on Spanish only.
- The duration and silence limits of `revision.py` are fixed by hand, not validated with real music, and
  `revision.json` says so.
- The rule that a cut ending only warns, and does not reject, comes from 51 listening votes. That is few.
- The lyrics controls (`mide.py --prueba`) use Windows speech synthesis.
- The comments and the messages of the code are in Spanish.

## En español

Jueces que revisan una canción generada sin oírla. Miden el tempo, la voz, el final cortado, la letra y la música que
sigue después de la última voz. Cada juez se probó antes con música real anotada por personas. Su corte sale de esos
datos, y la tabla de arriba dice cuánto falla con ellos.

- Pruebas: `python -I pruebas.py`. No necesitan modelos, tarjeta ni conjuntos de datos.
- Los conjuntos de datos no van en el repositorio. La sección «Data» dice de dónde se bajan y dónde van.
- Los ficheros de la validación sí van, en `results/`. Con ellos, los jueces de final, voz y cola funcionan nada más
  bajarlos.
- La revisión de una tanda: `tanda.py`, los tres jueces con `--mide` y `revision.py`.
- El contraste con una escucha a ciegas: `calibra.py`.
- Los comentarios del código están en español.

## License

MIT. See `LICENSE`.
