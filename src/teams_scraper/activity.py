from .i18n import text
from .errors import TeamsScraperError
import time

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .console import (
    AMARILLO,
    CIAN,
    DIM,
    NEGRITA,
    RESET,
    VERDE,
    imprimir_error,
    imprimir_info,
    imprimir_ok,
    imprimir_paso,
)
from .checks import detener_si_pide_inicio
from .subjects import docente_de
from .ui_labels import css_aria

ACCIONES_CONOCIDAS = (
    "added an assignment",
    "updated an assignment",
    "returned an assignment",
    "posted a new message",
    "reacted to your message",
    "replied to your message",
    "mentioned you",
    "agregó una asignación",
    "agregó una tarea",
    "añadió una tarea",
    "actualizó una asignación",
    "actualizó una tarea",
    "devolvió una asignación",
    "devolvió una tarea",
    "publicó un nuevo mensaje",
    "publicó un mensaje nuevo",
    "publicó un mensaje",
)

def clasificar_accion(actor, accion):
    accion_low = (accion or "").lower()
    if accion_low in ("added an assignment", "agregó una asignación", "agregó una tarea", "añadió una tarea"):
        return "tarea_creada"
    if accion_low in ("updated an assignment", "actualizó una asignación", "actualizó una tarea"):
        return "tarea_actualizada"
    if accion_low in ("returned an assignment", "devolvió una asignación", "devolvió una tarea"):
        return "tarea_devuelta"
    if accion_low in (
        "posted a new message",
        "publicó un nuevo mensaje",
        "publicó un mensaje nuevo",
        "publicó un mensaje",
    ):
        if (actor or "").strip().lower() in ("assignments", "tareas"):
            return "tarjeta_canal"
        return "aviso_canal"
    if accion_low in ("reacted to your message", "replied to your message", "mentioned you"):
        return "interaccion_chat"
    return "otra"

def abrir_activity(driver, espera):
    driver.switch_to.default_content()
    abierto = False
    for _ in range(3):
        try:
            boton = espera.until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, css_aria("activity", "button")))
            )
            boton.click()
            abierto = True
            break
        except StaleElementReferenceException:
            imprimir_info(text("activity.redraw"))
        except TimeoutException:
            detener_si_pide_inicio(driver)
            imprimir_error(text("activity.missing"))
            raise

    if not abierto:
        raise TeamsScraperError("teams.read_failed", text("activity.missing"))

    espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "div.virtual-tree-list-scroll-container")
        ),
        message="No apareció el contenedor de notificaciones (Activity) dentro de 60 segundos.",
    )
    espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "div[data-tid='activity-feed-list-item-wrap']")
        ),
        message="No aparecieron elementos en la lista de notificaciones dentro de 60 segundos.",
    )

def _separar_actor_y_accion(encabezado, materia, materias):
    actor = encabezado
    accion = ""
    encabezado_lower = encabezado.lower()

    for frase in ACCIONES_CONOCIDAS:
        if encabezado_lower.endswith(frase):
            corte = len(encabezado) - len(frase)
            actor = encabezado[:corte].strip()
            accion = encabezado[corte:].strip()
            break

    # Teams replaces ñ with \ufffd in some notifications.
    if "\ufffd" in actor and materia:
        docente_real = docente_de(materia, materias)
        if docente_real != "desconocido":
            actor = docente_real

    return actor, accion

def _leer_ubicacion(item_el):
    bloques = item_el.find_elements(By.CSS_SELECTOR, "[id^='activity-feed-item-location-']")
    if not bloques:
        return "", "", ""

    bloque = bloques[0]
    spans_internos = bloque.find_elements(By.CSS_SELECTOR, "span")
    if len(spans_internos) >= 2:
        materia = spans_internos[0].text.strip()
        canal = spans_internos[-1].text.strip()
        return materia, canal, f"{materia} > {canal}"

    texto = bloque.text.strip()
    if "|" in texto:
        partes = texto.split("|", 1)
        return partes[0].strip(), partes[1].strip(), texto

    return texto, "", texto

def leer_item_notificacion(item_el, materias):
    id_notificacion = (item_el.get_attribute("id") or "").strip()
    if not id_notificacion:
        return None

    opciones = item_el.find_elements(By.CSS_SELECTOR, "div[role='option']")
    posicion = 0
    if opciones:
        pos_str = (opciones[0].get_attribute("aria-posinset") or "0").strip()
        if pos_str.isdigit():
            posicion = int(pos_str)

    titulos = item_el.find_elements(By.CSS_SELECTOR, "[id^='activity-feed-item-title-']")
    encabezado = titulos[0].text.strip() if titulos else ""

    previews = item_el.find_elements(By.CSS_SELECTOR, "[id^='activity-feed-item-message-preview-']")
    vista_previa = previews[0].text.strip() if previews else ""

    timestamps = item_el.find_elements(By.CSS_SELECTOR, "[id^='activity-feed-item-timestamp-']")
    fecha_notificacion = timestamps[0].text.strip() if timestamps else ""

    materia, destino, ubicacion_texto = _leer_ubicacion(item_el)
    actor, accion = _separar_actor_y_accion(encabezado, materia, materias)
    tipo_accion = clasificar_accion(actor, accion)

    return {
        "id_notificacion": id_notificacion,
        "posicion": posicion,
        "actor": actor,
        "accion": accion,
        "tipo_accion": tipo_accion,
        "encabezado_original": encabezado,
        "vista_previa": vista_previa,
        "fecha_notificacion": fecha_notificacion,
        "materia": materia,
        "titulo_o_canal": destino,
        "ubicacion_texto": ubicacion_texto,
    }

def leer_notificaciones_activity(driver, espera, materias, ids_conocidos=None):
    if ids_conocidos is None:
        ids_conocidos = set()

    abrir_activity(driver, espera)
    es_primera_carga = len(ids_conocidos) == 0
    if es_primera_carga:
        imprimir_paso(text("activity.first"))
    else:
        imprimir_paso(text("activity.next"))

    contenedor = driver.find_element(
        By.CSS_SELECTOR, "div.virtual-tree-list-scroll-container"
    )
    por_id = {}
    orden = []
    intentos_sin_nuevos_nodos = 0
    conocidas_consecutivas = 0

    for _ in range(60):
        items = driver.find_elements(
            By.CSS_SELECTOR, "div[data-tid='activity-feed-list-item-wrap']"
        )
        nuevos_en_dom = 0

        for item_el in items:
            try:
                datos = leer_item_notificacion(item_el, materias)
            except StaleElementReferenceException:
                continue

            if not datos:
                continue

            id_notif = datos["id_notificacion"]
            if id_notif in por_id:
                continue

            es_nueva = id_notif not in ids_conocidos
            datos["es_nueva"] = es_nueva
            por_id[id_notif] = datos
            orden.append(id_notif)
            nuevos_en_dom += 1

            if not es_primera_carga:
                if es_nueva:
                    conocidas_consecutivas = 0
                else:
                    conocidas_consecutivas += 1

        if not es_primera_carga and conocidas_consecutivas >= 8:
            break

        if nuevos_en_dom == 0:
            intentos_sin_nuevos_nodos += 1
            if intentos_sin_nuevos_nodos >= 3:
                break
        else:
            intentos_sin_nuevos_nodos = 0

        al_final = driver.execute_script(
            """
            const c = arguments[0];
            const antes = c.scrollTop;
            c.scrollTop = Math.min(c.scrollTop + 450, c.scrollHeight);
            return (c.scrollTop === antes) || (c.scrollTop + c.clientHeight >= c.scrollHeight - 4);
            """,
            contenedor,
        )
        time.sleep(0.8)
        if al_final and nuevos_en_dom == 0:
            break

    driver.execute_script("arguments[0].scrollTop = 0;", contenedor)
    notificaciones = [por_id[k] for k in orden]
    notificaciones.sort(key=lambda x: x["posicion"] if x["posicion"] > 0 else 999999)
    return notificaciones

def imprimir_notificaciones(notificaciones):
    nuevas = [n for n in notificaciones if n.get("es_nueva")]
    imprimir_ok(text("activity.count", count=len(notificaciones), new=len(nuevas)))

    mostrar = nuevas if nuevas else notificaciones[:10]
    if not nuevas and notificaciones:
        imprimir_info(text("activity.none_new"))

    for indice, notif in enumerate(mostrar, start=1):
        etiqueta_nueva = f"{VERDE}{text('tag.new')}{RESET} " if notif.get("es_nueva") else f"{DIM}{text('tag.read')}{RESET} "
        accion_txt = f" — {notif['accion']}" if notif["accion"] else ""
        print(f"{etiqueta_nueva}{CIAN}{NEGRITA}[{indice}] {notif['actor']}{accion_txt}{RESET}")
        print(f"  {DIM}{text('field.id')}:{RESET}        {notif['id_notificacion']}")
        print(f"  {DIM}{text('field.date')}:{RESET}     {notif['fecha_notificacion']}")
        if notif["materia"]:
            print(f"  {DIM}{text('field.subject')}:{RESET}   {notif['materia']}")
        if notif["titulo_o_canal"]:
            print(f"  {DIM}{text('field.target')}:{RESET}   {notif['titulo_o_canal']}")
        if notif["vista_previa"]:
            print(f"  {DIM}{text('field.preview')}:{RESET}   {AMARILLO}{notif['vista_previa']}{RESET}")
