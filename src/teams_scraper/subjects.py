import json
import unicodedata

from .config import load_config
from .paths import data_dir

def _normalizar_texto(texto):
    descompuesto = unicodedata.normalize("NFD", texto or "")
    sin_tildes = "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")
    return sin_tildes.casefold().strip()

def cargar_materias(ruta=None):
    if ruta is not None:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
        return contenido.get("materias", contenido.get("subjects", []))
    config = load_config(required=False) or {}
    materias = []
    for subject in config.get("subjects") or []:
        materias.append(
            {
                "atajo": subject.get("shortcut") or subject.get("atajo") or "",
                "nombre": subject.get("name") or subject.get("nombre") or "",
                "profesor": subject.get("teacher") or subject.get("profesor") or "",
            }
        )
    return materias

def resolver_nombre_materia(texto, materias):
    buscado = _normalizar_texto(texto)
    if not buscado:
        return texto
    for materia in materias:
        if _normalizar_texto(materia.get("atajo", "")) == buscado:
            return (materia.get("nombre") or texto).strip()
        if _normalizar_texto(materia.get("nombre", "")) == buscado:
            return (materia.get("nombre") or texto).strip()
    return texto

def docente_de(nombre_materia, materias):
    buscado = _normalizar_texto(nombre_materia)
    if not buscado:
        return "desconocido"
    coincidencias = []
    for materia in materias:
        if _normalizar_texto(materia.get("nombre", "")) == buscado:
            coincidencias.append(materia.get("profesor", ""))
    if len(coincidencias) == 1 and coincidencias[0]:
        return coincidencias[0]
    return "desconocido"

def asignar_docentes(tareas, materias):
    for tarea in tareas:
        tarea["docente"] = docente_de(tarea.get("materia", ""), materias)

def corregir_enie(texto, materias):
    # Teams sometimes replaces ñ with \ufffd. If that matches a saved teacher, use the saved name.
    if "\ufffd" not in (texto or ""):
        return texto
    vistos = []
    for materia in materias or []:
        profesor = (materia.get("profesor") or "").strip()
        if not profesor or profesor in vistos:
            continue
        vistos.append(profesor)
        corrupto = profesor.replace("ñ", "\ufffd").replace("Ñ", "\ufffd")
        if texto == corrupto:
            return profesor
    return texto

def chats_permitidos():
    config = load_config(required=False) or {}
    return [chat.strip() for chat in config.get("chats") or [] if str(chat).strip()]

def descargas_activas(override=None):
    if override is not None:
        return override
    config = load_config(required=False) or {}
    return bool(config.get("download_files", True))
