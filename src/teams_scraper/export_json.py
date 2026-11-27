from .paths import data_dir, workspace_root
from .i18n import text
import json
from datetime import datetime
from pathlib import Path

def ruta_upcoming():
    return data_dir() / "upcoming.json"

def guardar_listado_pestana(tareas, nombre_archivo, pestana, destino=None):
    if destino is None:
        destino = data_dir() / nombre_archivo

    destino.parent.mkdir(parents=True, exist_ok=True)
    contenido = {
        "origen": "assignments",
        "pestana": pestana,
        "resultado": "completa",
        "guardado_en": datetime.now().astimezone().isoformat(timespec="seconds"),
        "cantidad": len(tareas),
        "tareas": tareas,
    }

    temporal = destino.with_suffix(".json.tmp")
    texto = json.dumps(contenido, ensure_ascii=False, indent=2)
    temporal.write_text(texto + "\n", encoding="utf-8")
    temporal.replace(destino)
    return destino

def guardar_upcoming(tareas, destino=None):
    return guardar_listado_pestana(tareas, "upcoming.json", "Upcoming", destino)
