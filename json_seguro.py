# -*- coding: utf-8 -*-
r"""Escribir un JSON sin dejarlo a medias.

POR QUE. Un medidor que se cae dentro de `json.dump` (por ejemplo, con un booleano de numpy, que json no sabe
escribir) deja su fichero cortado, y la pasada siguiente ya no puede leerlo. Aqui se escribe un temporal y
`os.replace` lo cambia de un golpe. Si algo falla a medias, el fichero bueno de antes sigue entero.

    from json_seguro import guarda
    guarda(ruta, objeto)

UN LECTOR NO DEBE TUMBAR AL ESCRITOR. En Windows, `os.replace` falla con PermissionError si otro proceso tiene el
fichero abierto en ese instante. Con una pagina que pregunta el estado cada pocos segundos, el choque llega tarde o
temprano. Se reintenta 2 segundos.
"""
import io
import json
import os
import time


def guarda(ruta, obj):
    carpeta = os.path.dirname(os.path.abspath(ruta))
    os.makedirs(carpeta, exist_ok=True)
    tmp = ruta + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    for intento in range(10):
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            if intento == 9:
                raise
            time.sleep(0.2)
