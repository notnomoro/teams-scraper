from .paths import data_dir, workspace_root
from .errors import TeamsScraperError
from .i18n import text
import json
import re
from datetime import datetime
from pathlib import Path

def carpeta_catalogo():
    return data_dir() / "catalogo"

def guardar_en_catalogo(tarea, pestana="Upcoming"):
    _guardar_tarea(tarea, pestana)
    for archivo in tarea.get("detalle", {}).get("archivos", []):
        _guardar_archivo(tarea, archivo)
    return _reconstruir_indice()

def info_archivo_en_catalogo(id_recurso):
    id_seguro = _id_de_carpeta(id_recurso)
    destino = carpeta_catalogo() / "archivos" / id_seguro / "meta.json"
    return _leer_json(destino)

def obtener_tarea_guardada_completa(id_en_html):
    id_tarea = _id_de_carpeta(id_en_html)
    ruta_tarea = carpeta_catalogo() / "tareas" / f"{id_tarea}.json"
    datos = _leer_json(ruta_tarea)
    detalle = datos.get("detalle")
    if not detalle or not isinstance(detalle, dict):
        return None

    for archivo in detalle.get("archivos", []):
        id_recurso = archivo.get("id_recurso")
        if not id_recurso:
            continue
        meta = info_archivo_en_catalogo(id_recurso)
        if meta.get("no_descargable"):
            continue
        ruta_local = meta.get("ruta_local")
        if not meta.get("descargado_ok") or not ruta_local:
            return None
        ruta_fisica = workspace_root() / ruta_local
        if not ruta_fisica.is_file():
            return None

    return datos

def _guardar_tarea(tarea, pestana="Upcoming"):
    id_tarea = _id_de_carpeta(tarea["id_en_html"])
    destino = carpeta_catalogo() / "tareas" / f"{id_tarea}.json"
    anterior = _leer_json(destino)
    _escribir_json(destino, {
        "id_tarea": id_tarea,
        "titulo": tarea.get("titulo") or anterior.get("titulo"),
        "materia": tarea.get("materia") or anterior.get("materia"),
        "docente_materia": tarea.get("docente") or anterior.get("docente_materia"),
        "grupo_fecha": tarea.get("grupo_fecha") or anterior.get("grupo_fecha", ""),
        "fecha": tarea.get("fecha") or anterior.get("fecha"),
        "etiqueta": tarea.get("etiqueta") if "etiqueta" in tarea else anterior.get("etiqueta", ""),
        "puntos": tarea.get("puntos") or anterior.get("puntos", ""),
        "estado_lista": tarea.get("estado_lista") or anterior.get("estado_lista", ""),
        "pestana": pestana,
        "detalle": tarea.get("detalle") or anterior.get("detalle"),
    })

def _guardar_archivo(tarea, archivo):
    id_recurso = _id_de_carpeta(archivo["id_recurso"])
    destino = carpeta_catalogo() / "archivos" / id_recurso / "meta.json"
    anterior = _leer_json(destino)
    vinculos = [
        vinculo for vinculo in anterior.get("tareas", [])
        if vinculo.get("id_tarea") != tarea["id_en_html"]
    ]
    vinculos.append({
        "id_tarea": tarea["id_en_html"],
        "titulo_tarea": tarea.get("titulo"),
        "materia": tarea.get("materia"),
        "docente_materia": tarea.get("docente"),
        "seccion": archivo.get("seccion"),
        "rol": archivo.get("rol"),
    })
    descargado_ok = bool(archivo.get("descargado_ok") or anterior.get("descargado_ok", False))
    no_descargable = bool(
        not descargado_ok
        and (archivo.get("no_descargable") or anterior.get("no_descargable", False))
    )
    ruta_local = archivo.get("ruta_local") or anterior.get("ruta_local")
    hash_contenido = archivo.get("hash_contenido") or anterior.get("hash_contenido")
    _escribir_json(destino, {
        "id_recurso": id_recurso,
        "nombre_original": archivo.get("nombre") or anterior.get("nombre_original"),
        "descargado_ok": descargado_ok,
        "no_descargable": no_descargable,
        "ruta_local": ruta_local,
        "hash_contenido": hash_contenido,
        "tareas": vinculos,
    })

def _reconstruir_indice():
    raiz = carpeta_catalogo()
    tareas = []
    for ruta in sorted((raiz / "tareas").glob("*.json")) if (raiz / "tareas").is_dir() else []:
        datos = _leer_json(ruta)
        tareas.append({
            "id_tarea": datos.get("id_tarea"),
            "titulo": datos.get("titulo"),
            "materia": datos.get("materia"),
            "docente_materia": datos.get("docente_materia"),
            "ruta_meta": f"tareas/{ruta.name}",
        })

    archivos = []
    carpeta_archivos = raiz / "archivos"
    if carpeta_archivos.is_dir():
        for carpeta in sorted(path for path in carpeta_archivos.iterdir() if path.is_dir()):
            datos = _leer_json(carpeta / "meta.json")
            archivos.append({
                "id_recurso": datos.get("id_recurso"),
                "nombre_original": datos.get("nombre_original"),
                "descargado_ok": bool(datos.get("descargado_ok", False)),
                "ruta_meta": f"archivos/{carpeta.name}/meta.json",
            })

    destino = raiz / "indice.json"
    _escribir_json(destino, {
        "actualizado_en": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tareas": tareas,
        "archivos": archivos,
    })
    return destino

def _id_de_carpeta(valor):
    if not isinstance(valor, str) or not re.fullmatch(r"[0-9a-fA-F-]{8,}", valor):
        raise TeamsScraperError("storage.bad_id", text("storage.bad_id"))
    return valor

def _leer_json(ruta):
    if not ruta.is_file():
        return {}
    return json.loads(ruta.read_text(encoding="utf-8"))

def _escribir_json(destino, contenido):
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(destino.suffix + ".tmp")
    temporal.write_text(
        json.dumps(contenido, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporal.replace(destino)
