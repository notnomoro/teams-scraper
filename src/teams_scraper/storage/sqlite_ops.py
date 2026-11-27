from ..paths import data_dir, workspace_root
from ..errors import TeamsScraperError
from ..i18n import text
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from ..activity import clasificar_accion
from ..subjects import _normalizar_texto, cargar_materias, docente_de

CAMPOS_AUDITABLES_TAREA = (
    "titulo",
    "materia",
    "pestana_vista",
    "fecha_entrega_texto",
    "estado_lista",
    "estado_entrega",
    "puntos_posibles",
    "instrucciones",
)

def ruta_base_datos():
    return data_dir() / "teams.db"

def conectar_bd(ruta=None):
    if ruta is None:
        ruta = ruta_base_datos()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON")
    _crear_tablas(conexion)
    return conexion

def _ahora_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")

def _crear_tablas(conexion):
    with conexion:
        conexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS ejecuciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                iniciada_en TEXT NOT NULL,
                finalizada_en TEXT,
                modo TEXT NOT NULL,
                resultado TEXT NOT NULL,
                tareas_procesadas INTEGER DEFAULT 0,
                notas TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS tareas (
                id_origen TEXT PRIMARY KEY,
                titulo TEXT NOT NULL,
                materia TEXT DEFAULT '',
                docente TEXT DEFAULT 'desconocido',
                pestana_vista TEXT DEFAULT '',
                grupo_fecha TEXT DEFAULT '',
                fecha_entrega_texto TEXT DEFAULT '',
                etiqueta TEXT DEFAULT '',
                puntos_posibles TEXT DEFAULT '',
                estado_lista TEXT DEFAULT '',
                estado_entrega TEXT DEFAULT '',
                permite_varios_envios TEXT DEFAULT 'desconocido',
                instrucciones TEXT DEFAULT '',
                metadatos_json TEXT DEFAULT '[]',
                detalle_completo INTEGER DEFAULT 0,
                requiere_relectura INTEGER DEFAULT 0,
                primera_vez_vista_en TEXT NOT NULL,
                ultima_vez_vista_en TEXT NOT NULL,
                ultima_ejecucion_id INTEGER
            );

            CREATE TABLE IF NOT EXISTS archivos (
                id_recurso TEXT PRIMARY KEY,
                nombre_original TEXT NOT NULL,
                descargado_ok INTEGER DEFAULT 0,
                ruta_local TEXT DEFAULT '',
                hash_contenido TEXT DEFAULT '',
                actualizado_en TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tarea_archivos (
                id_tarea TEXT NOT NULL,
                id_recurso TEXT NOT NULL,
                seccion TEXT DEFAULT '',
                rol TEXT DEFAULT 'no_confirmado',
                PRIMARY KEY (id_tarea, id_recurso)
            );

            CREATE TABLE IF NOT EXISTS historial_cambios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entidad TEXT NOT NULL,
                entidad_id TEXT NOT NULL,
                campo TEXT NOT NULL,
                valor_anterior TEXT,
                valor_nuevo TEXT,
                detectado_en TEXT NOT NULL,
                ejecucion_id INTEGER
            );

            CREATE TABLE IF NOT EXISTS notificaciones (
                id_notificacion TEXT PRIMARY KEY,
                actor TEXT DEFAULT '',
                accion TEXT DEFAULT '',
                tipo_accion TEXT DEFAULT '',
                fecha_notificacion TEXT DEFAULT '',
                fecha_vencimiento TEXT DEFAULT '',
                materia TEXT DEFAULT '',
                titulo_tarea TEXT DEFAULT '',
                texto_completo TEXT DEFAULT '',
                primera_vez_vista_en TEXT NOT NULL,
                ultima_vez_vista_en TEXT NOT NULL,
                ejecucion_id INTEGER
            );

            CREATE TABLE IF NOT EXISTS avisos_canal (
                id_notificacion TEXT PRIMARY KEY,
                materia TEXT DEFAULT '',
                canal TEXT DEFAULT '',
                autor TEXT DEFAULT '',
                mensaje TEXT DEFAULT '',
                fecha_notificacion TEXT DEFAULT '',
                detectado_en TEXT NOT NULL,
                ejecucion_id INTEGER
            );

            CREATE TABLE IF NOT EXISTS archivos_canal (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                materia TEXT NOT NULL,
                canal TEXT NOT NULL,
                carpeta TEXT NOT NULL,
                nombre_archivo TEXT NOT NULL,
                modificado_texto TEXT DEFAULT '',
                autor TEXT DEFAULT '',
                descargado_ok INTEGER DEFAULT 0,
                ruta_local TEXT DEFAULT '',
                hash_contenido TEXT DEFAULT '',
                detectado_en TEXT NOT NULL,
                ejecucion_id INTEGER,
                UNIQUE(materia, canal, carpeta, nombre_archivo)
            );

            CREATE TABLE IF NOT EXISTS carpetas_canal (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                materia TEXT NOT NULL,
                canal TEXT NOT NULL,
                ruta TEXT NOT NULL,
                vacia INTEGER NOT NULL,
                detectado_en TEXT NOT NULL,
                ejecucion_id INTEGER,
                UNIQUE(materia, ruta)
            );

            CREATE TABLE IF NOT EXISTS canales_equipo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                materia TEXT NOT NULL,
                nombre TEXT NOT NULL,
                oculto INTEGER NOT NULL,
                id_canal TEXT NOT NULL,
                detectado_en TEXT NOT NULL,
                ejecucion_id INTEGER,
                UNIQUE(materia, id_canal)
            );

            CREATE INDEX IF NOT EXISTS idx_archivos_canal_nombre
                ON archivos_canal(nombre_archivo);
            CREATE INDEX IF NOT EXISTS idx_archivos_canal_hash
                ON archivos_canal(hash_contenido);
            CREATE INDEX IF NOT EXISTS idx_archivos_nombre
                ON archivos(nombre_original);
            """
        )
    _migrar_columnas_si_faltan(conexion)

def _migrar_columnas_si_faltan(conexion):
    cols_tareas = {
        f["name"] for f in conexion.execute("PRAGMA table_info(tareas)").fetchall()
    }
    if "requiere_relectura" not in cols_tareas:
        with conexion:
            conexion.execute(
                "ALTER TABLE tareas ADD COLUMN requiere_relectura INTEGER DEFAULT 0"
            )

    cols_notif = {
        f["name"]
        for f in conexion.execute("PRAGMA table_info(notificaciones)").fetchall()
    }
    if "tipo_accion" not in cols_notif:
        with conexion:
            conexion.execute(
                "ALTER TABLE notificaciones ADD COLUMN tipo_accion TEXT DEFAULT ''"
            )

    cols_tareas = {
        f["name"] for f in conexion.execute("PRAGMA table_info(tareas)").fetchall()
    }
    with conexion:
        if "calificacion_texto" not in cols_tareas:
            conexion.execute(
                "ALTER TABLE tareas ADD COLUMN calificacion_texto TEXT DEFAULT ''"
            )
        if "comentario" not in cols_tareas:
            conexion.execute(
                "ALTER TABLE tareas ADD COLUMN comentario TEXT DEFAULT ''"
            )

def iniciar_ejecucion(conexion, modo):
    ahora = _ahora_iso()
    with conexion:
        cursor = conexion.execute(
            """
            INSERT INTO ejecuciones (iniciada_en, modo, resultado)
            VALUES (?, ?, 'en_curso')
            """,
            (ahora, modo),
        )
        return cursor.lastrowid

def finalizar_ejecucion(conexion, ejecucion_id, resultado, tareas_procesadas, notas=""):
    if ejecucion_id is None:
        return
    ahora = _ahora_iso()
    with conexion:
        conexion.execute(
            """
            UPDATE ejecuciones
               SET finalizada_en = ?,
                   resultado = ?,
                   tareas_procesadas = ?,
                   notas = ?
             WHERE id = ?
            """,
            (ahora, resultado, tareas_procesadas, notas, ejecucion_id),
        )

def _conservar_si_vacio(nuevo, anterior, valor_por_defecto=""):
    # A partial read must not replace a stored value with an empty one, or with a shorter prefix of it.
    nuevo_texto = "" if nuevo is None else str(nuevo).strip()
    anterior_texto = "" if anterior is None else str(anterior).strip()
    vacio = {"", (valor_por_defecto or "").strip()}
    if nuevo_texto not in vacio:
        if anterior_texto.startswith(nuevo_texto) and len(anterior_texto) > len(nuevo_texto):
            return anterior_texto
        return nuevo_texto
    if anterior_texto not in vacio:
        return anterior_texto
    if anterior_texto:
        return anterior_texto
    return valor_por_defecto

def _registrar_cambios_tarea(conexion, id_origen, fila_anterior, nuevos_valores, ejecucion_id):
    ahora = _ahora_iso()
    for campo in CAMPOS_AUDITABLES_TAREA:
        anterior = (fila_anterior[campo] or "").strip()
        nuevo = (nuevos_valores.get(campo) or "").strip()
        if anterior and nuevo and anterior != nuevo:
            conexion.execute(
                """
                INSERT INTO historial_cambios (
                    entidad, entidad_id, campo, valor_anterior, valor_nuevo, detectado_en, ejecucion_id
                )
                VALUES ('tarea', ?, ?, ?, ?, ?, ?)
                """,
                (id_origen, campo, anterior, nuevo, ahora, ejecucion_id),
            )

def tarea_requiere_relectura(conexion, id_origen):
    fila = conexion.execute(
        "SELECT requiere_relectura FROM tareas WHERE id_origen = ?",
        ((id_origen or "").strip(),),
    ).fetchone()
    return bool(fila and int(fila["requiere_relectura"] or 0) == 1)

def guardar_tarea_bd(conexion, tarea, pestana, ejecucion_id=None, limpiar_relectura=False):
    id_origen = (tarea.get("id_en_html") or tarea.get("id_tarea") or "").strip()
    if not id_origen:
        raise TeamsScraperError("storage.missing_id", text("storage.missing_id"))

    detalle = tarea.get("detalle") or {}
    tiene_detalle = 1 if detalle else 0
    ahora = _ahora_iso()

    puntos_lista = tarea.get("puntos") or ""
    puntos_detalle = detalle.get("puntos") or ""
    puntos_final = puntos_detalle or puntos_lista

    estado_lista = tarea.get("estado_lista") or ""
    if not estado_lista and pestana == "Upcoming":
        estado_lista = "Upcoming"
    elif not estado_lista and pestana == "Past due":
        estado_lista = "Past due"

    metadatos_lista = detalle.get("metadatos")
    metadatos_json = (
        json.dumps(metadatos_lista, ensure_ascii=False)
        if isinstance(metadatos_lista, list)
        else ""
    )

    varios_envios = (detalle.get("varios_envios") or "desconocido").strip()
    if varios_envios == "desconocido" and isinstance(metadatos_lista, list):
        if "Multiple submissions allowed" in metadatos_lista:
            varios_envios = "si"
        elif "1 submission allowed" in metadatos_lista:
            varios_envios = "no"

    with conexion:
        previa = conexion.execute(
            "SELECT * FROM tareas WHERE id_origen = ?", (id_origen,)
        ).fetchone()

        if previa is None:
            conexion.execute(
                """
                INSERT INTO tareas (
                    id_origen, titulo, materia, docente, pestana_vista,
                    grupo_fecha, fecha_entrega_texto, etiqueta, puntos_posibles,
                    estado_lista, estado_entrega, permite_varios_envios,
                    instrucciones, metadatos_json, detalle_completo, requiere_relectura,
                    primera_vez_vista_en, ultima_vez_vista_en, ultima_ejecucion_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    id_origen,
                    (tarea.get("titulo") or "").strip(),
                    (tarea.get("materia") or "").strip(),
                    (tarea.get("docente") or tarea.get("docente_materia") or "desconocido").strip(),
                    pestana,
                    (tarea.get("grupo_fecha") or "").strip(),
                    (tarea.get("fecha") or "").strip(),
                    (tarea.get("etiqueta") or "").strip(),
                    puntos_final.strip(),
                    estado_lista.strip(),
                    (detalle.get("estado_entrega") or "").strip(),
                    varios_envios,
                    (detalle.get("instrucciones") or "").strip(),
                    metadatos_json or "[]",
                    tiene_detalle,
                    ahora,
                    ahora,
                    ejecucion_id,
                ),
            )
        else:
            requiere_relectura = (
                0
                if limpiar_relectura
                else int(previa["requiere_relectura"] or 0)
            )
            nuevos = {
                "titulo": _conservar_si_vacio(tarea.get("titulo"), previa["titulo"]),
                "materia": _conservar_si_vacio(tarea.get("materia"), previa["materia"]),
                "docente": _conservar_si_vacio(
                    tarea.get("docente") or tarea.get("docente_materia"),
                    previa["docente"],
                    "desconocido",
                ),
                "pestana_vista": _conservar_si_vacio(pestana, previa["pestana_vista"]),
                "grupo_fecha": _conservar_si_vacio(tarea.get("grupo_fecha"), previa["grupo_fecha"]),
                "fecha_entrega_texto": _conservar_si_vacio(
                    tarea.get("fecha"), previa["fecha_entrega_texto"]
                ),
                "etiqueta": _conservar_si_vacio(tarea.get("etiqueta"), previa["etiqueta"]),
                "puntos_posibles": _conservar_si_vacio(puntos_final, previa["puntos_posibles"]),
                "estado_lista": _conservar_si_vacio(estado_lista, previa["estado_lista"]),
                "estado_entrega": _conservar_si_vacio(
                    detalle.get("estado_entrega"), previa["estado_entrega"]
                ),
                "permite_varios_envios": _conservar_si_vacio(
                    varios_envios,
                    previa["permite_varios_envios"],
                    "desconocido",
                ),
                "instrucciones": _conservar_si_vacio(
                    detalle.get("instrucciones"), previa["instrucciones"]
                ),
                "metadatos_json": _conservar_si_vacio(
                    metadatos_json, previa["metadatos_json"], "[]"
                ),
                "detalle_completo": max(tiene_detalle, int(previa["detalle_completo"] or 0)),
            }

            _registrar_cambios_tarea(conexion, id_origen, previa, nuevos, ejecucion_id)

            conexion.execute(
                """
                UPDATE tareas
                   SET titulo = ?,
                       materia = ?,
                       docente = ?,
                       pestana_vista = ?,
                       grupo_fecha = ?,
                       fecha_entrega_texto = ?,
                       etiqueta = ?,
                       puntos_posibles = ?,
                       estado_lista = ?,
                       estado_entrega = ?,
                       permite_varios_envios = ?,
                       instrucciones = ?,
                       metadatos_json = ?,
                       detalle_completo = ?,
                       requiere_relectura = ?,
                       ultima_vez_vista_en = ?,
                       ultima_ejecucion_id = ?
                 WHERE id_origen = ?
                """,
                (
                    nuevos["titulo"],
                    nuevos["materia"],
                    nuevos["docente"],
                    nuevos["pestana_vista"],
                    nuevos["grupo_fecha"],
                    nuevos["fecha_entrega_texto"],
                    nuevos["etiqueta"],
                    nuevos["puntos_posibles"],
                    nuevos["estado_lista"],
                    nuevos["estado_entrega"],
                    nuevos["permite_varios_envios"],
                    nuevos["instrucciones"],
                    nuevos["metadatos_json"],
                    nuevos["detalle_completo"],
                    requiere_relectura,
                    ahora,
                    ejecucion_id,
                    id_origen,
                ),
            )

        for archivo in detalle.get("archivos", []):
            _guardar_archivo_bd(conexion, id_origen, archivo)

def guardar_calificacion_bd(conexion, registro, ejecucion_id=None):
    id_origen = (registro.get("id_en_html") or "").strip()
    if not id_origen:
        return "sin_id"
    ahora = _ahora_iso()
    calificacion = (registro.get("calificacion") or "").strip()
    comentario = (registro.get("comentario") or "").strip()
    estado = (registro.get("estado") or "").strip()

    previa = conexion.execute(
        "SELECT * FROM tareas WHERE id_origen = ?", (id_origen,)
    ).fetchone()
    ya_existia = previa is not None
    if previa is None:
        guardar_tarea_bd(
            conexion,
            {
                "id_en_html": id_origen,
                "titulo": registro.get("titulo") or "",
                "materia": registro.get("materia") or "",
                "docente": registro.get("docente") or "desconocido",
                "fecha": registro.get("fecha") or "",
                "estado_lista": estado,
            },
            pestana="Grades",
            ejecucion_id=ejecucion_id,
        )
        previa = conexion.execute(
            "SELECT * FROM tareas WHERE id_origen = ?", (id_origen,)
        ).fetchone()

    cambios = []
    if calificacion and calificacion != (previa["calificacion_texto"] or "").strip():
        cambios.append(("calificacion_texto", previa["calificacion_texto"] or "", calificacion))
    if comentario and comentario != (previa["comentario"] or "").strip():
        cambios.append(("comentario", previa["comentario"] or "", comentario))
    if estado and estado != (previa["estado_entrega"] or "").strip():
        cambios.append(("estado_entrega", previa["estado_entrega"] or "", estado))

    if not cambios:
        return "igual" if ya_existia else "nueva"

    with conexion:
        for campo, anterior, nuevo in cambios:
            if anterior:
                conexion.execute(
                    """
                    INSERT INTO historial_cambios (
                        entidad, entidad_id, campo, valor_anterior,
                        valor_nuevo, detectado_en, ejecucion_id
                    )
                    VALUES ('tarea', ?, ?, ?, ?, ?, ?)
                    """,
                    (id_origen, campo, anterior, nuevo, ahora, ejecucion_id),
                )
        conexion.execute(
            """
            UPDATE tareas
               SET calificacion_texto = ?,
                   comentario = ?,
                   estado_entrega = ?,
                   ultima_vez_vista_en = ?,
                   ultima_ejecucion_id = COALESCE(?, ultima_ejecucion_id)
             WHERE id_origen = ?
            """,
            (
                calificacion or (previa["calificacion_texto"] or ""),
                comentario or (previa["comentario"] or ""),
                estado or (previa["estado_entrega"] or ""),
                ahora,
                ejecucion_id,
                id_origen,
            ),
        )
    return "nueva" if not ya_existia else "cambio"

def _guardar_archivo_bd(conexion, id_tarea, archivo):
    id_recurso = (archivo.get("id_recurso") or "").strip()
    if not id_recurso:
        return
    ahora = _ahora_iso()

    previo = conexion.execute(
        "SELECT * FROM archivos WHERE id_recurso = ?", (id_recurso,)
    ).fetchone()

    nombre = _conservar_si_vacio(
        archivo.get("nombre") or archivo.get("nombre_original"),
        previo["nombre_original"] if previo else "",
    )
    descargado_nuevo = 1 if archivo.get("descargado_ok") else 0
    descargado_previo = int(previo["descargado_ok"] or 0) if previo else 0
    descargado_ok = max(descargado_nuevo, descargado_previo)

    ruta_local = _conservar_si_vacio(
        archivo.get("ruta_local"),
        previo["ruta_local"] if previo else "",
    )
    hash_contenido = _conservar_si_vacio(
        archivo.get("hash_contenido"),
        previo["hash_contenido"] if previo else "",
    )

    if previo is None:
        conexion.execute(
            """
            INSERT INTO archivos (
                id_recurso, nombre_original, descargado_ok, ruta_local, hash_contenido, actualizado_en
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (id_recurso, nombre, descargado_ok, ruta_local, hash_contenido, ahora),
        )
    else:
        conexion.execute(
            """
            UPDATE archivos
               SET nombre_original = ?,
                   descargado_ok = ?,
                   ruta_local = ?,
                   hash_contenido = ?,
                   actualizado_en = ?
             WHERE id_recurso = ?
            """,
            (nombre, descargado_ok, ruta_local, hash_contenido, ahora, id_recurso),
        )

    conexion.execute(
        """
        INSERT INTO tarea_archivos (id_tarea, id_recurso, seccion, rol)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(id_tarea, id_recurso) DO UPDATE SET
            seccion = excluded.seccion,
            rol = excluded.rol
        """,
        (
            id_tarea,
            id_recurso,
            (archivo.get("seccion") or "").strip(),
            (archivo.get("rol") or "no_confirmado").strip(),
        ),
    )

def sincronizar_catalogo_a_bd(conexion):
    raiz_datos = data_dir()
    raiz_catalogo = raiz_datos / "catalogo"
    carpeta_tareas = raiz_catalogo / "tareas"
    carpeta_archivos = raiz_catalogo / "archivos"
    materias = cargar_materias()

    tareas_importadas = 0
    completadas_catalogo = []
    upcoming_catalogo = []
    if carpeta_tareas.is_dir():
        for ruta_json in sorted(carpeta_tareas.glob("*.json")):
            datos = json.loads(ruta_json.read_text(encoding="utf-8"))
            docente_actual = (datos.get("docente_materia") or datos.get("docente") or "").strip()
            if not docente_actual or docente_actual == "desconocido":
                nuevo_docente = docente_de(datos.get("materia", ""), materias)
                if nuevo_docente != "desconocido":
                    datos["docente_materia"] = nuevo_docente
                    ruta_json.write_text(
                        json.dumps(datos, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
            pestana = datos.get("pestana") or "Upcoming"
            guardar_tarea_bd(conexion, datos, pestana=pestana, ejecucion_id=None)
            if pestana == "Completed":
                completadas_catalogo.append(datos)
            elif pestana == "Upcoming":
                upcoming_catalogo.append(datos)
            tareas_importadas += 1

    for nombre_json, nombre_pestana, lista_cat in (
        ("completed.json", "Completed", completadas_catalogo),
        ("upcoming.json", "Upcoming", upcoming_catalogo),
    ):
        ruta_json_pestana = raiz_datos / nombre_json
        if lista_cat:
            actuales = []
            if ruta_json_pestana.is_file():
                actuales = json.loads(
                    ruta_json_pestana.read_text(encoding="utf-8")
                ).get("tareas", [])
            if len(actuales) < len(lista_cat):
                ruta_json_pestana.write_text(
                    json.dumps(
                        {
                            "pestana": nombre_pestana,
                            "capturado_en": _ahora_iso(),
                            "total_tareas": len(lista_cat),
                            "tareas": lista_cat,
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )

    archivos_importados = 0
    if carpeta_archivos.is_dir():
        with conexion:
            for subcarpeta in sorted(p for p in carpeta_archivos.iterdir() if p.is_dir()):
                ruta_meta = subcarpeta / "meta.json"
                if not ruta_meta.is_file():
                    continue
                meta = json.loads(ruta_meta.read_text(encoding="utf-8"))
                if not meta.get("descargado_ok") and not meta.get("ruta_local") and not meta.get("no_descargable"):
                    meta["no_descargable"] = True
                    ruta_meta.write_text(
                        json.dumps(meta, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                for vinculo in meta.get("tareas", []):
                    id_tarea = vinculo.get("id_tarea")
                    if id_tarea:
                        _guardar_archivo_bd(
                            conexion,
                            id_tarea,
                            {
                                "id_recurso": meta.get("id_recurso"),
                                "nombre_original": meta.get("nombre_original"),
                                "descargado_ok": meta.get("descargado_ok"),
                                "ruta_local": meta.get("ruta_local"),
                                "hash_contenido": meta.get("hash_contenido"),
                                "seccion": vinculo.get("seccion"),
                                "rol": vinculo.get("rol"),
                            },
                        )
                archivos_importados += 1

    ruta_activity = raiz_datos / "activity.json"
    if ruta_activity.is_file():
        datos_act = json.loads(ruta_activity.read_text(encoding="utf-8"))
        notificaciones_json = datos_act.get("tareas", [])
        guardar_notificaciones_bd(conexion, notificaciones_json, ejecucion_id=None)

    notificaciones_bd = listar_notificaciones_bd(conexion)
    if notificaciones_bd:
        guardar_notificaciones_bd(conexion, notificaciones_bd, ejecucion_id=None)
        aplicar_acciones_notificaciones(conexion, notificaciones_bd, ejecucion_id=None)

    return tareas_importadas, archivos_importados

def listar_notificaciones_bd(conexion):
    filas = conexion.execute(
        "SELECT * FROM notificaciones ORDER BY primera_vez_vista_en ASC, rowid ASC"
    ).fetchall()
    resultado = []
    for pos, f in enumerate(filas, start=1):
        encabezado = (f["texto_completo"] or "").strip()
        actor = (f["actor"] or "").strip()
        accion = (f["accion"] or "").strip()
        if not accion and "reacted to your message" in encabezado.lower():
            idx = encabezado.lower().find("reacted to your message")
            actor = encabezado[:idx].strip(" —-\t")
            accion = encabezado[idx:].strip()
        tipo_accion = (f["tipo_accion"] or clasificar_accion(actor, accion)).strip()
        resultado.append(
            {
                "id_notificacion": f["id_notificacion"],
                "posicion": str(pos),
                "actor": actor,
                "accion": accion,
                "tipo_accion": tipo_accion,
                "encabezado_original": encabezado,
                "vista_previa": f["fecha_vencimiento"],
                "fecha_notificacion": f["fecha_notificacion"],
                "materia": f["materia"],
                "titulo_o_canal": f["titulo_tarea"],
                "es_nueva": False,
            }
        )
    return resultado

def ids_notificaciones_en_bd(conexion):
    filas = conexion.execute("SELECT id_notificacion FROM notificaciones").fetchall()
    return {fila["id_notificacion"] for fila in filas if fila["id_notificacion"]}

def mensajes_avisos_en_bd(conexion):
    filas = conexion.execute(
        "SELECT id_notificacion, mensaje FROM avisos_canal"
    ).fetchall()
    return {
        fila["id_notificacion"]: fila["mensaje"] or ""
        for fila in filas
        if fila["id_notificacion"]
    }

def guardar_notificaciones_bd(conexion, notificaciones, ejecucion_id=None):
    ahora = _ahora_iso()
    nuevas_insertadas = 0
    with conexion:
        for notif in notificaciones:
            id_notif = (notif.get("id_notificacion") or "").strip()
            if not id_notif:
                continue

            actor = (notif.get("actor") or "").strip()
            accion = (notif.get("accion") or "").strip()
            tipo_accion = (
                notif.get("tipo_accion") or clasificar_accion(actor, accion)
            ).strip()

            previa = conexion.execute(
                "SELECT id_notificacion FROM notificaciones WHERE id_notificacion = ?",
                (id_notif,),
            ).fetchone()

            if previa is None:
                conexion.execute(
                    """
                    INSERT INTO notificaciones (
                        id_notificacion, actor, accion, tipo_accion, fecha_notificacion,
                        fecha_vencimiento, materia, titulo_tarea, texto_completo,
                        primera_vez_vista_en, ultima_vez_vista_en, ejecucion_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        id_notif,
                        actor,
                        accion,
                        tipo_accion,
                        (notif.get("fecha_notificacion") or "").strip(),
                        (notif.get("vista_previa") or "").strip(),
                        (notif.get("materia") or "").strip(),
                        (notif.get("titulo_o_canal") or "").strip(),
                        (notif.get("encabezado_original") or "").strip(),
                        ahora,
                        ahora,
                        ejecucion_id,
                    ),
                )
                nuevas_insertadas += 1
            else:
                conexion.execute(
                    """
                    UPDATE notificaciones
                       SET actor = ?,
                           accion = ?,
                           tipo_accion = ?,
                           ultima_vez_vista_en = ?,
                           ejecucion_id = COALESCE(?, ejecucion_id)
                     WHERE id_notificacion = ?
                    """,
                    (actor, accion, tipo_accion, ahora, ejecucion_id, id_notif),
                )
    return nuevas_insertadas

def _buscar_tareas_por_materia_y_titulo(conexion, materia, titulo):
    mat_norm = _normalizar_texto(materia)
    tit_norm = _normalizar_texto(titulo)
    if not mat_norm or not tit_norm:
        return []
    filas = conexion.execute("SELECT * FROM tareas").fetchall()
    return [
        f
        for f in filas
        if _normalizar_texto(f["materia"]) == mat_norm
        and _normalizar_texto(f["titulo"]) == tit_norm
    ]

def aplicar_acciones_notificaciones(conexion, notificaciones, ejecucion_id=None):
    ahora = _ahora_iso()
    avisos_guardados = 0
    marcadas_relectura = []
    nuevas_sin_detalle = []

    with conexion:
        for notif in notificaciones:
            id_notif = (notif.get("id_notificacion") or "").strip()
            actor = (notif.get("actor") or "").strip()
            accion = (notif.get("accion") or "").strip()
            tipo = (notif.get("tipo_accion") or clasificar_accion(actor, accion)).strip()
            materia = (notif.get("materia") or "").strip()
            destino = (notif.get("titulo_o_canal") or "").strip()
            vista_previa = (notif.get("vista_previa") or "").strip()
            fecha_notif = (notif.get("fecha_notificacion") or "").strip()
            es_nueva = bool(notif.get("es_nueva", False))

            if tipo == "aviso_canal" and id_notif:
                conexion.execute(
                    """
                    INSERT INTO avisos_canal (
                        id_notificacion, materia, canal, autor, mensaje,
                        fecha_notificacion, detectado_en, ejecucion_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id_notificacion) DO UPDATE SET
                        materia = excluded.materia,
                        canal = excluded.canal,
                        autor = excluded.autor,
                        mensaje = excluded.mensaje,
                        fecha_notificacion = excluded.fecha_notificacion
                    """,
                    (
                        id_notif,
                        materia,
                        destino,
                        actor,
                        vista_previa,
                        fecha_notif,
                        ahora,
                        ejecucion_id,
                    ),
                )
                avisos_guardados += 1

            elif tipo == "tarea_actualizada":
                coincidencias = _buscar_tareas_por_materia_y_titulo(
                    conexion, materia, destino
                )
                for tarea_bd in coincidencias:
                    if es_nueva:
                        fecha_ant = (tarea_bd["fecha_entrega_texto"] or "").strip()
                        if vista_previa and vista_previa != fecha_ant:
                            conexion.execute(
                                """
                                INSERT INTO historial_cambios (
                                    entidad, entidad_id, campo, valor_anterior,
                                    valor_nuevo, detectado_en, ejecucion_id
                                )
                                VALUES ('tarea', ?, 'notificacion_actualizacion', ?, ?, ?, ?)
                                """,
                                (
                                    tarea_bd["id_origen"],
                                    fecha_ant,
                                    vista_previa,
                                    ahora,
                                    ejecucion_id,
                                ),
                            )
                            if tarea_bd["pestana_vista"] in ("Upcoming", "Past due"):
                                conexion.execute(
                                    """
                                    UPDATE tareas
                                       SET fecha_entrega_texto = ?,
                                           requiere_relectura = 1,
                                           ultima_vez_vista_en = ?
                                     WHERE id_origen = ?
                                    """,
                                    (vista_previa, ahora, tarea_bd["id_origen"]),
                                )
                            else:
                                conexion.execute(
                                    """
                                    UPDATE tareas
                                       SET requiere_relectura = 1
                                     WHERE id_origen = ?
                                    """,
                                    (tarea_bd["id_origen"],),
                                )
                        else:
                            conexion.execute(
                                "UPDATE tareas SET requiere_relectura = 1 WHERE id_origen = ?",
                                (tarea_bd["id_origen"],),
                            )
                        marcadas_relectura.append(
                            f"{destino} ({materia}) [actualizada]"
                        )

            elif tipo == "tarea_devuelta":
                coincidencias = _buscar_tareas_por_materia_y_titulo(
                    conexion, materia, destino
                )
                for tarea_bd in coincidencias:
                    estado_entrega = (tarea_bd["estado_entrega"] or "").lower()
                    ya_tiene_returned = "returned" in estado_entrega
                    if es_nueva or not ya_tiene_returned:
                        if int(tarea_bd["requiere_relectura"] or 0) == 0:
                            conexion.execute(
                                "UPDATE tareas SET requiere_relectura = 1 WHERE id_origen = ?",
                                (tarea_bd["id_origen"],),
                            )
                        marcadas_relectura.append(
                            f"{destino} ({materia}) [calificada/devuelta]"
                        )

            elif tipo == "tarea_creada":
                coincidencias = _buscar_tareas_por_materia_y_titulo(
                    conexion, materia, destino
                )
                if not coincidencias or all(
                    int(t["detalle_completo"] or 0) == 0 for t in coincidencias
                ):
                    etiqueta_pend = f"{destino} ({materia})"
                    if etiqueta_pend not in nuevas_sin_detalle:
                        nuevas_sin_detalle.append(etiqueta_pend)

    return {
        "avisos_canal": avisos_guardados,
        "marcadas_relectura": marcadas_relectura,
        "nuevas_sin_detalle": nuevas_sin_detalle,
    }

def guardar_posts_canal_bd(conexion, publicaciones, ejecucion_id=None):
    ahora = _ahora_iso()
    nuevas = 0
    ya_en_bd = 0
    cambiaron = 0
    with conexion:
        for pub in publicaciones:
            id_notif = (pub.get("id_notificacion") or "").strip()
            mensaje = (pub.get("mensaje") or "").strip()
            if not id_notif or not mensaje:
                continue

            previa = conexion.execute(
                "SELECT mensaje FROM avisos_canal WHERE id_notificacion = ?",
                (id_notif,),
            ).fetchone()

            if previa is None:
                conexion.execute(
                    """
                    INSERT INTO avisos_canal (
                        id_notificacion, materia, canal, autor, mensaje,
                        fecha_notificacion, detectado_en, ejecucion_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        id_notif,
                        (pub.get("materia") or "").strip(),
                        (pub.get("canal") or "").strip(),
                        (pub.get("autor") or "").strip(),
                        mensaje,
                        (pub.get("fecha_notificacion") or "").strip(),
                        ahora,
                        ejecucion_id,
                    ),
                )
                nuevas += 1
                continue

            mensaje_anterior = (previa["mensaje"] or "").strip()
            if mensaje_anterior == mensaje:
                conexion.execute(
                    """
                    UPDATE avisos_canal
                       SET ejecucion_id = COALESCE(?, ejecucion_id)
                     WHERE id_notificacion = ?
                    """,
                    (ejecucion_id, id_notif),
                )
                ya_en_bd += 1
                continue

            conexion.execute(
                """
                INSERT INTO historial_cambios (
                    entidad, entidad_id, campo, valor_anterior,
                    valor_nuevo, detectado_en, ejecucion_id
                )
                VALUES ('aviso_canal', ?, 'mensaje', ?, ?, ?, ?)
                """,
                (id_notif, mensaje_anterior, mensaje, ahora, ejecucion_id),
            )
            conexion.execute(
                """
                UPDATE avisos_canal
                   SET materia = ?,
                       canal = ?,
                       autor = ?,
                       mensaje = ?,
                       fecha_notificacion = ?,
                       ejecucion_id = COALESCE(?, ejecucion_id)
                 WHERE id_notificacion = ?
                """,
                (
                    (pub.get("materia") or "").strip(),
                    (pub.get("canal") or "").strip(),
                    (pub.get("autor") or "").strip(),
                    mensaje,
                    (pub.get("fecha_notificacion") or "").strip(),
                    ejecucion_id,
                    id_notif,
                ),
            )
            cambiaron += 1

    return {"nuevas": nuevas, "ya_en_bd": ya_en_bd, "cambiaron": cambiaron}

def guardar_carpeta_canal_bd(conexion, registro, ejecucion_id=None):
    ahora = _ahora_iso()
    materia = (registro.get("materia") or "").strip()
    ruta = (registro.get("ruta") or "").strip()
    vacia = 1 if registro.get("vacia") else 0
    with conexion:
        previa = conexion.execute(
            "SELECT vacia FROM carpetas_canal WHERE materia = ? AND ruta = ?",
            (materia, ruta),
        ).fetchone()
        if previa is not None and int(previa["vacia"]) != vacia:
            conexion.execute(
                """
                INSERT INTO historial_cambios (
                    entidad, entidad_id, campo, valor_anterior,
                    valor_nuevo, detectado_en, ejecucion_id
                )
                VALUES ('carpeta_canal', ?, 'vacia', ?, ?, ?, ?)
                """,
                (ruta, str(int(previa["vacia"])), str(vacia), ahora, ejecucion_id),
            )
        conexion.execute(
            """
            INSERT INTO carpetas_canal (
                materia, canal, ruta, vacia, detectado_en, ejecucion_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(materia, ruta) DO UPDATE SET
                canal = excluded.canal,
                vacia = excluded.vacia,
                ejecucion_id = COALESCE(excluded.ejecucion_id, carpetas_canal.ejecucion_id)
            """,
            (
                materia,
                (registro.get("canal") or "").strip(),
                ruta,
                vacia,
                ahora,
                ejecucion_id,
            ),
        )
    return previa is None

def guardar_canal_equipo_bd(conexion, registro, ejecucion_id=None):
    ahora = _ahora_iso()
    materia = (registro.get("materia") or "").strip()
    id_canal = (registro.get("id_canal") or "").strip()
    oculto = 1 if registro.get("oculto") else 0
    with conexion:
        previa = conexion.execute(
            "SELECT oculto, nombre FROM canales_equipo WHERE materia = ? AND id_canal = ?",
            (materia, id_canal),
        ).fetchone()
        if previa is not None and int(previa["oculto"]) != oculto:
            conexion.execute(
                """
                INSERT INTO historial_cambios (
                    entidad, entidad_id, campo, valor_anterior,
                    valor_nuevo, detectado_en, ejecucion_id
                )
                VALUES ('canal_equipo', ?, 'oculto', ?, ?, ?, ?)
                """,
                (
                    id_canal,
                    str(int(previa["oculto"])),
                    str(oculto),
                    ahora,
                    ejecucion_id,
                ),
            )
        conexion.execute(
            """
            INSERT INTO canales_equipo (
                materia, nombre, oculto, id_canal, detectado_en, ejecucion_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(materia, id_canal) DO UPDATE SET
                nombre = excluded.nombre,
                oculto = excluded.oculto,
                ejecucion_id = COALESCE(excluded.ejecucion_id, canales_equipo.ejecucion_id)
            """,
            (
                materia,
                (registro.get("nombre") or "").strip(),
                oculto,
                id_canal,
                ahora,
                ejecucion_id,
            ),
        )
    return previa is None

def archivo_canal_ya_descargado(conexion, materia, canal, carpeta, nombre_archivo):
    raiz_proyecto = workspace_root()
    fila = conexion.execute(
        """
        SELECT descargado_ok, ruta_local, hash_contenido
          FROM archivos_canal
         WHERE materia = ? AND canal = ? AND carpeta = ? AND nombre_archivo = ?
        """,
        (
            (materia or "").strip(),
            (canal or "").strip(),
            (carpeta or "").strip(),
            (nombre_archivo or "").strip(),
        ),
    ).fetchone()
    if fila is None or int(fila["descargado_ok"] or 0) == 0:
        return None
    ruta_rel = (fila["ruta_local"] or "").strip()
    if not ruta_rel or not (raiz_proyecto / ruta_rel).is_file():
        return None
    return {
        "ruta_local": ruta_rel,
        "hash_contenido": fila["hash_contenido"] or "",
    }

def guardar_archivo_canal_bd(conexion, registro, ejecucion_id=None):
    ahora = _ahora_iso()
    with conexion:
        conexion.execute(
            """
            INSERT INTO archivos_canal (
                materia, canal, carpeta, nombre_archivo, modificado_texto,
                autor, descargado_ok, ruta_local, hash_contenido, detectado_en, ejecucion_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(materia, canal, carpeta, nombre_archivo) DO UPDATE SET
                modificado_texto = excluded.modificado_texto,
                autor = excluded.autor,
                descargado_ok = MAX(archivos_canal.descargado_ok, excluded.descargado_ok),
                ruta_local = CASE
                    WHEN excluded.ruta_local != '' THEN excluded.ruta_local
                    ELSE archivos_canal.ruta_local
                END,
                hash_contenido = CASE
                    WHEN excluded.hash_contenido != '' THEN excluded.hash_contenido
                    ELSE archivos_canal.hash_contenido
                END,
                detectado_en = excluded.detectado_en,
                ejecucion_id = COALESCE(excluded.ejecucion_id, archivos_canal.ejecucion_id)
            """,
            (
                (registro.get("materia") or "").strip(),
                (registro.get("canal") or "").strip(),
                (registro.get("carpeta") or "").strip(),
                (registro.get("nombre") or "").strip(),
                (registro.get("modificado") or "").strip(),
                (registro.get("autor") or "").strip(),
                1 if registro.get("descargado_ok") else 0,
                (registro.get("ruta_local") or "").strip(),
                (registro.get("hash_contenido") or "").strip(),
                ahora,
                ejecucion_id,
            ),
        )

def estadisticas_bd(conexion):
    total_tareas = conexion.execute("SELECT COUNT(*) FROM tareas").fetchone()[0]
    total_completadas = conexion.execute(
        "SELECT COUNT(*) FROM tareas WHERE pestana_vista = 'Completed'"
    ).fetchone()[0]
    total_upcoming = conexion.execute(
        "SELECT COUNT(*) FROM tareas WHERE pestana_vista = 'Upcoming'"
    ).fetchone()[0]
    total_past_due = conexion.execute(
        "SELECT COUNT(*) FROM tareas WHERE pestana_vista = 'Past due'"
    ).fetchone()[0]
    total_archivos = conexion.execute(
        "SELECT COUNT(*) FROM archivos WHERE descargado_ok = 1"
    ).fetchone()[0]
    total_archivos_canal = conexion.execute(
        "SELECT COUNT(*) FROM archivos_canal WHERE descargado_ok = 1"
    ).fetchone()[0]
    total_notificaciones = conexion.execute(
        "SELECT COUNT(*) FROM notificaciones"
    ).fetchone()[0]
    total_avisos = conexion.execute(
        "SELECT COUNT(*) FROM avisos_canal"
    ).fetchone()[0]
    total_carpetas = conexion.execute(
        "SELECT COUNT(*) FROM carpetas_canal"
    ).fetchone()[0]
    total_carpetas_vacias = conexion.execute(
        "SELECT COUNT(*) FROM carpetas_canal WHERE vacia = 1"
    ).fetchone()[0]
    total_relectura = conexion.execute(
        "SELECT COUNT(*) FROM tareas WHERE requiere_relectura = 1"
    ).fetchone()[0]
    return {
        "tareas": total_tareas,
        "upcoming": total_upcoming,
        "past_due": total_past_due,
        "completed": total_completadas,
        "archivos_descargados": total_archivos,
        "archivos_canal_descargados": total_archivos_canal,
        "notificaciones": total_notificaciones,
        "avisos_canal": total_avisos,
        "carpetas_canal": total_carpetas,
        "carpetas_vacias": total_carpetas_vacias,
        "requiere_relectura": total_relectura,
    }
