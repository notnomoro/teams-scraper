from datetime import datetime
from pathlib import Path

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.support.ui import WebDriverWait

from .activity import imprimir_notificaciones, leer_notificaciones_activity
from .browser import (
    abrir_assignments,
    abrir_navegador,
    abrir_teams,
    entrar_iframe_assignments,
    obtener_config_navegador,
)
from .catalog import guardar_en_catalogo, obtener_tarea_guardada_completa
from .channels import (
    abrir_canal,
    abrir_teams_principal,
    entrar_a_materia,
    imprimir_materias_detectadas,
    leer_canales_en_pantalla,
    leer_posts_canal_actual,
    listar_materias_en_grid,
    recorrer_shared_desde_raiz,
    registrar_canales_equipo,
    revisar_assignments_materia,
    revisar_grades_materia,
)
from .chats import abrir_chat, descargar_archivos_visibles, imprimir_mensajes, leer_mensajes_visibles
from .checks import comprobar_conexion_con_teams, comprobar_navegador_instalado
from .console import (
    imprimir_aviso,
    imprimir_encabezado,
    imprimir_info,
    imprimir_ok,
    imprimir_paso,
    imprimir_resumen,
    imprimir_seccion,
    resumir_error,
    set_interactive,
)
from .detail import imprimir_detalle, leer_detalle_de_tarea
from .errors import TeamsScraperError
from .export_json import guardar_listado_pestana
from .i18n import set_language, text
from .lists import imprimir_tareas, leer_listado_completed, leer_listado_past_due, leer_listado_upcoming
from .storage import SqliteAlmacen
from .subjects import (
    _normalizar_texto,
    asignar_docentes,
    cargar_materias,
    chats_permitidos,
    descargas_activas,
    resolver_nombre_materia,
)

def _wrap(error):
    if isinstance(error, TeamsScraperError):
        return error
    if isinstance(error, TimeoutException):
        return TeamsScraperError("teams.timeout", text("teams.timeout"), error)
    if isinstance(error, FileNotFoundError):
        return TeamsScraperError("browser.not_found", text("browser.not_found", path=error), error)
    if isinstance(error, OSError):
        return TeamsScraperError("network.unreachable", text("network.unreachable"), error)
    detail = str(error).strip().splitlines()[0] if str(error).strip() else error.__class__.__name__
    return TeamsScraperError("teams.read_failed", text("teams.read_failed", detail=detail), error)

def _procesar_detalles(
    driver,
    espera,
    store,
    run_id,
    tareas,
    pestana,
    archivo_json,
    sin_detalle=False,
    limite=0,
    saltar_guardadas=False,
    descargar=True,
):
    for tarea in tareas:
        store.save_task(tarea, tab=pestana, run_id=run_id)

    if sin_detalle:
        imprimir_aviso(text("info.skip_detail", file=archivo_json))
        return len(tareas), "parcial"

    tareas_a_abrir = tareas[:limite] if limite > 0 else tareas
    for indice, tarea in enumerate(tareas_a_abrir, start=1):
        debe_releer = store.task_needs_reread(tarea["id_en_html"])
        if saltar_guardadas and not debe_releer:
            previa = obtener_tarea_guardada_completa(tarea["id_en_html"])
            if previa is not None:
                archivos_previos = previa.get("detalle", {}).get("archivos", [])
                if saltar_guardadas == "solo_con_archivos" and len(archivos_previos) == 0:
                    imprimir_info(
                        text(
                            "info.recheck_files",
                            index=indice,
                            total=len(tareas_a_abrir),
                            title=tarea["titulo"],
                        )
                    )
                else:
                    tarea["detalle"] = previa["detalle"]
                    guardar_en_catalogo(tarea, pestana=pestana)
                    store.save_task(tarea, tab=pestana, run_id=run_id)
                    imprimir_info(
                        text(
                            "info.skip_saved",
                            index=indice,
                            total=len(tareas_a_abrir),
                            title=tarea["titulo"],
                        )
                    )
                    continue

        if debe_releer:
            imprimir_aviso(
                text("note.reread", index=indice, total=len(tareas_a_abrir), title=tarea["titulo"])
            )
        else:
            imprimir_paso(
                text("step.open_task", index=indice, total=len(tareas_a_abrir), title=tarea["titulo"])
            )
        detalle = leer_detalle_de_tarea(driver, espera, tarea["id_en_html"], descargar=descargar)
        imprimir_detalle(detalle, text("detail.header", index=indice, total=len(tareas_a_abrir)))
        if detalle["titulo"] != tarea["titulo"]:
            raise TeamsScraperError("teams.card_mismatch", text("teams.card_mismatch"))
        tarea["detalle"] = detalle
        guardar_en_catalogo(tarea, pestana=pestana)
        store.save_task(tarea, tab=pestana, run_id=run_id, clear_reread=True)

    if limite > 0 and limite < len(tareas):
        imprimir_aviso(text("note.limit", limit=limite, total=len(tareas), file=archivo_json))
        return len(tareas_a_abrir), "parcial"

    destino = guardar_listado_pestana(tareas, archivo_json, pestana)
    imprimir_ok(text("ok.list_saved", path=destino))
    return len(tareas), "completa"

def _leer_pestana(driver, espera, store, run_id, materias, nombre, lector, archivo, saltar, sin_detalle, limite, descargar):
    imprimir_seccion(text(nombre))
    tareas = lector(driver, espera)
    asignar_docentes(tareas, materias)
    imprimir_tareas(tareas)
    pestana = {"section.upcoming": "Upcoming", "section.past_due": "Past due", "section.completed": "Completed"}[nombre]
    return _procesar_detalles(
        driver,
        espera,
        store,
        run_id,
        tareas,
        pestana,
        archivo,
        sin_detalle=sin_detalle,
        limite=limite,
        saltar_guardadas=saltar,
        descargar=descargar,
    )

def _nombres(subjects):
    catalogo = cargar_materias()
    if not subjects:
        subjects = [item.get("atajo") or item.get("nombre") for item in catalogo if item.get("atajo") or item.get("nombre")]
    if not subjects:
        raise TeamsScraperError("subjects.missing", text("subjects.missing"))
    return [resolver_nombre_materia(item, catalogo) for item in subjects]

def _chat_permitido(nombre):
    permitidos = chats_permitidos()
    buscado = _normalizar_texto(nombre)
    for chat in permitidos:
        if _normalizar_texto(chat) == buscado:
            return chat
    raise TeamsScraperError("chats.not_allowed", text("chats.not_allowed", name=nombre))

def _ejecutar_activity(driver, espera, store, run_id, materias):
    imprimir_seccion(text("section.activity"))
    conocidos = store.notification_ids()
    notificaciones = leer_notificaciones_activity(driver, espera, materias, conocidos)
    imprimir_notificaciones(notificaciones)
    nuevas = store.save_notifications(notificaciones, run_id=run_id)
    acciones = store.apply_notification_actions(notificaciones, run_id=run_id)
    todas = store.list_notifications()
    destino = guardar_listado_pestana(todas, "activity.json", "Activity")
    imprimir_ok(text("ok.activity_saved", count=nuevas, path=destino))
    if acciones["avisos_canal"] > 0:
        imprimir_info(text("info.channel_notices", count=acciones["avisos_canal"]))
    if acciones["marcadas_relectura"]:
        imprimir_aviso(
            text(
                "note.reread_list",
                count=len(acciones["marcadas_relectura"]),
                names=", ".join(acciones["marcadas_relectura"][:5]),
            )
        )
    if acciones["nuevas_sin_detalle"]:
        imprimir_aviso(
            text(
                "note.new_tasks",
                count=len(acciones["nuevas_sin_detalle"]),
                names=", ".join(acciones["nuevas_sin_detalle"][:5]),
            )
        )
    return len(notificaciones), "completa"

def _ejecutar_canales(driver, espera, store, run_id, materias, nombres, partes):
    imprimir_seccion(text("section.channels"))
    abrir_teams_principal(driver, espera)
    materias_grid = listar_materias_en_grid(driver, espera, materias)
    imprimir_materias_detectadas(materias_grid)
    imprimir_info(text("info.parts", parts=", ".join(partes)))
    total = 0
    for buscada in nombres:
        abrir_teams_principal(driver, espera)
        materia_objetivo = entrar_a_materia(driver, espera, buscada)
        imprimir_seccion(materia_objetivo)
        canales_materia = []
        if "posts" in partes or "channels" in partes:
            canales_materia = leer_canales_en_pantalla(driver, materia_objetivo)
        if "channels" in partes:
            total += registrar_canales_equipo(
                driver,
                materia_objetivo,
                store,
                ejecucion_id=run_id,
                canales=canales_materia,
            )
        if "posts" in partes:
            imprimir_info(text("info.posts_compare"))
            conocidos = store.channel_messages()
            for canal in canales_materia:
                abrir_canal(driver, espera, canal["nombre"])
                posts = leer_posts_canal_actual(
                    driver,
                    espera,
                    materia=materia_objetivo,
                    canal=canal["nombre"],
                    conocidos=conocidos,
                )
                if not posts:
                    imprimir_info(text("info.no_posts", name=canal["nombre"]))
                    continue
                resumen = store.save_channel_posts(posts, run_id=run_id)
                imprimir_ok(
                    text(
                        "ok.posts",
                        name=canal["nombre"],
                        count=len(posts),
                        new=resumen["nuevas"],
                        stored=resumen["ya_en_bd"],
                        changed=resumen["cambiaron"],
                    )
                )
                total += len(posts)
                conocidos = store.channel_messages()
        if "shared" in partes:
            descargados, carpetas = recorrer_shared_desde_raiz(
                driver,
                espera,
                materia_objetivo,
                store,
                ejecucion_id=run_id,
            )
            imprimir_ok(text("ok.shared", files=descargados, folders=carpetas))
            total += descargados
        if "assignments" in partes:
            total += revisar_assignments_materia(
                driver,
                espera,
                materia_objetivo,
                materias,
                store,
                ejecucion_id=run_id,
            )
        if "grades" in partes:
            total += revisar_grades_materia(
                driver,
                espera,
                materia_objetivo,
                materias,
                store,
                ejecucion_id=run_id,
            )
    return total, "completa"

def _imprimir_estado(store):
    stats = store.stats()
    extra_relectura = (
        f" | {stats['requiere_relectura']}"
        if stats.get("requiere_relectura", 0) > 0
        else ""
    )
    extra_canal = (
        f" (+{stats['archivos_canal_descargados']})"
        if stats.get("archivos_canal_descargados", 0) > 0
        else ""
    )
    extra_carpetas = (
        f" | {stats['carpetas_canal']} ({stats['carpetas_vacias']})"
        if stats.get("carpetas_canal", 0) > 0
        else ""
    )
    nombre = Path(store.path).name if getattr(store, "path", None) else store.__class__.__name__
    imprimir_ok(
        text(
            "ok.database",
            name=nombre,
            tasks=stats["tareas"],
            upcoming=stats["upcoming"],
            past_due=stats["past_due"],
            completed=stats["completed"],
            files=stats["archivos_descargados"],
            extra_files=extra_canal,
            notifications=stats["notificaciones"],
            notices=stats["avisos_canal"],
            extra_folders=extra_carpetas,
            extra_reread=extra_relectura,
        )
    )

def run(
    mode="upcoming",
    *,
    store=None,
    browser=None,
    subjects=None,
    parts=None,
    limit=0,
    no_detail=False,
    keep_open=False,
    chat="",
    download=None,
    interactive=False,
    language=None,
):
    """Read Teams. Pass store= to keep the result somewhere other than SQLite."""
    if language:
        set_language(language)
    set_interactive(interactive)
    from .config import load_config

    load_config(required=True)
    materias = cargar_materias()
    descargar = descargas_activas(download)
    nombres = _nombres(subjects) if mode in ("channels", "all") else [
        resolver_nombre_materia(item, materias) for item in (subjects or [])
    ]
    partes = tuple(parts) if parts else ("posts", "shared")
    iniciado = datetime.now()
    cfg = obtener_config_navegador(browser)
    imprimir_encabezado(
        mode,
        no_detail,
        limit,
        keep_open,
        cfg["nombre"],
        materias=nombres if mode in ("channels", "all") else subjects,
        partes=partes if mode in ("channels", "all") else None,
    )

    own_store = store is None
    if own_store:
        store = SqliteAlmacen()
    store.sync_catalog()
    total = 0
    driver = None
    run_id = None
    try:
        if mode == "sync":
            todas = store.list_notifications()
            if todas:
                guardar_listado_pestana(todas, "activity.json", "Activity")
            _imprimir_estado(store)
            imprimir_resumen(mode, "completa", iniciado, store.stats()["tareas"])
            return None
        if mode == "downloads":
            imprimir_aviso(text("run.downloads_note"))
            _imprimir_estado(store)
            imprimir_resumen(mode, "parcial", iniciado, 0, text("run.pending"))
            return None

        run_id = store.start_run(mode)
        imprimir_paso(text("step.check", name=cfg["nombre"]))
        comprobar_navegador_instalado(cfg["nombre"], cfg["ejecutable"])
        comprobar_conexion_con_teams()
        imprimir_paso(text("step.launch", name=cfg["nombre"]))
        driver = abrir_navegador(browser, dejar_abierto=keep_open or mode == "open")
        espera = WebDriverWait(driver, 60)
        imprimir_paso(text("step.open_teams"))
        abrir_teams(driver, espera)

        if mode == "open":
            keep_open = True
            store.finish_run(run_id, "completa", 0)
            imprimir_ok(text("info.opened_only"))
            imprimir_resumen(mode, "completa", iniciado, 0)
            return None

        if mode == "chats":
            pedido = (chat or "").strip()
            if not pedido:
                raise TeamsScraperError("chats.missing", text("chats.missing"))
            if pedido.casefold() in ("all", "todos"):
                nombres_chat = chats_permitidos()
                if not nombres_chat:
                    raise TeamsScraperError("chats.missing", text("chats.missing"))
                imprimir_paso(text("step.chat_all"))
                mensajes = []
                for nombre in nombres_chat:
                    abrir_chat(driver, espera, _chat_permitido(nombre), materias)
                    lote = leer_mensajes_visibles(driver, materias)
                    imprimir_mensajes(lote)
                    if descargar:
                        descargar_archivos_visibles(driver, lote)
                    mensajes.extend(lote)
            else:
                nombre = _chat_permitido(pedido)
                imprimir_paso(text("step.chat_one", name=nombre))
                abrir_chat(driver, espera, nombre, materias)
                mensajes = leer_mensajes_visibles(driver, materias)
                imprimir_mensajes(mensajes)
                if descargar:
                    descargar_archivos_visibles(driver, mensajes)
            store.finish_run(run_id, "completa", len(mensajes))
            imprimir_resumen(mode, "completa", iniciado, len(mensajes))
            return None

        estados = []
        if mode in ("activity", "all"):
            cantidad, estado = _ejecutar_activity(driver, espera, store, run_id, materias)
            total += cantidad
            estados.append(estado)
        if mode in ("upcoming", "past-due", "completed", "all"):
            imprimir_paso(text("step.assignments"))
            abrir_assignments(driver, espera)
            entrar_iframe_assignments(espera)
        if mode in ("upcoming", "all"):
            cantidad, estado = _leer_pestana(
                driver, espera, store, run_id, materias,
                "section.upcoming", leer_listado_upcoming, "upcoming.json",
                "solo_con_archivos", no_detail, limit, descargar,
            )
            total += cantidad
            estados.append(estado)
        if mode in ("past-due", "all"):
            cantidad, estado = _leer_pestana(
                driver, espera, store, run_id, materias,
                "section.past_due", leer_listado_past_due, "past_due.json",
                False, no_detail, limit, descargar,
            )
            total += cantidad
            estados.append(estado)
        if mode in ("completed", "all"):
            cantidad, estado = _leer_pestana(
                driver, espera, store, run_id, materias,
                "section.completed", leer_listado_completed, "completed.json",
                True, no_detail, limit, descargar,
            )
            total += cantidad
            estados.append(estado)
        if mode in ("channels", "all"):
            cantidad, estado = _ejecutar_canales(driver, espera, store, run_id, materias, nombres, partes)
            total += cantidad
            estados.append(estado)

        resultado = "parcial" if "parcial" in estados else "completa"
        store.finish_run(run_id, resultado, total)
        _imprimir_estado(store)
        imprimir_resumen(mode, resultado, iniciado, total)
        return None
    except TeamsScraperError as error:
        if run_id is not None:
            store.finish_run(run_id, "fallida", total, resumir_error(error))
        imprimir_resumen(mode, "fallida", iniciado, total, f"{error.code}: {error}")
        raise
    except (OSError, TimeoutException, WebDriverException, RuntimeError) as error:
        wrapped = _wrap(error)
        if run_id is not None:
            store.finish_run(run_id, "fallida", total, resumir_error(wrapped))
        imprimir_resumen(mode, "fallida", iniciado, total, f"{wrapped.code}: {wrapped}")
        raise wrapped from error
    finally:
        if driver is not None:
            if keep_open or mode == "open":
                imprimir_info(text("info.browser_open", name=cfg["nombre"]))
            else:
                imprimir_paso(text("step.close_browser", name=cfg["nombre"]))
                driver.quit()
        if own_store:
            store.close()
