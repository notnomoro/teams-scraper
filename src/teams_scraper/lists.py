from .i18n import text
from .errors import TeamsScraperError
from .ui_labels import LABELS, contains_any, label_match
import time

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .console import (
    teacher_label,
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

def esperar_carga_inicial_assignments(espera):
    # The Assignments iframe opens on Upcoming. Wait for that paint, or the next tab still shows the previous cards.
    condicion_tarea = EC.visibility_of_element_located(
        (By.CSS_SELECTOR, "span[data-test='assignment-card-title-all-up-view']")
    )
    condicion_vacia = EC.visibility_of_element_located(
        (By.CSS_SELECTOR, "h2[aria-live='polite']")
    )
    espera.until(EC.any_of(condicion_tarea, condicion_vacia))

def _clave_pestana(categoria):
    return {"Upcoming": "upcoming", "Past due": "past_due", "Completed": "completed"}[categoria]


def _ids_de_pestana(categoria, clave):
    semillas = [categoria, *LABELS[clave]]
    ids = []
    for semilla in semillas:
        for forma in (semilla, semilla.replace(" ", "-"), semilla.replace(" ", "")):
            ident = "tab-" + forma
            if ident not in ids:
                ids.append(ident)
    return ids


def _coincide_pestana(boton, categoria, clave):
    valores = [
        boton.text,
        boton.get_attribute("aria-label"),
        boton.get_attribute("id"),
        boton.get_attribute("title"),
    ]
    ident = (boton.get_attribute("id") or "")
    if ident in _ids_de_pestana(categoria, clave):
        return True
    return any(label_match(valor, clave) for valor in valores)


def _buscar_pestana(driver, categoria):
    clave = _clave_pestana(categoria)
    for ident in _ids_de_pestana(categoria, clave):
        for boton in driver.find_elements(By.ID, ident):
            try:
                return boton
            except StaleElementReferenceException:
                continue
    for boton in driver.find_elements(By.CSS_SELECTOR, "#assignments-tabs button, #assignments-tabs [role='tab']"):
        try:
            if _coincide_pestana(boton, categoria, clave):
                return boton
        except StaleElementReferenceException:
            continue
    return False


def _pestana_activa(driver, categoria, clave):
    barras = driver.find_elements(By.ID, "assignments-tabs")
    if barras:
        activo = barras[0].get_attribute("data-active-tab") or ""
        if activo == categoria or label_match(activo, clave):
            return True
    for boton in driver.find_elements(By.CSS_SELECTOR, "#assignments-tabs [aria-selected='true'], [id^='tab-'][aria-selected='true']"):
        try:
            if _coincide_pestana(boton, categoria, clave):
                return True
        except StaleElementReferenceException:
            continue
    return False


def describir_pestanas(driver):
    partes = []
    for boton in driver.find_elements(By.CSS_SELECTOR, "#assignments-tabs button, #assignments-tabs [role='tab'], [id^='tab-']"):
        try:
            ident = boton.get_attribute("id") or ""
            etiqueta = boton.get_attribute("aria-label") or ""
            texto = " ".join((boton.text or "").split())
            if ident or etiqueta or texto:
                partes.append(f"{ident} | {etiqueta} | {texto}")
        except StaleElementReferenceException:
            continue
    barras = driver.find_elements(By.ID, "assignments-tabs")
    if barras:
        partes.append("active=" + (barras[0].get_attribute("data-active-tab") or ""))
    return partes


def seleccionar_categoria(espera, categoria):
    clave = _clave_pestana(categoria)
    estado = {"pulsada": False}

    def lista(driver):
        boton = _buscar_pestana(driver, categoria)
        if not boton:
            return False
        if not estado["pulsada"]:
            try:
                boton.click()
            except WebDriverException:
                driver.execute_script("arguments[0].click();", boton)
            estado["pulsada"] = True
            return False
        return _pestana_activa(driver, categoria, clave)

    espera.until(lista)

def leer_grupo_fecha(tarjeta):
    grupos = tarjeta.find_elements(By.XPATH, "./ancestor::div[@role='group'][1]")
    if not grupos:
        return ""
    spans = grupos[0].find_elements(By.CSS_SELECTOR, "[id^='groupHeader_'] span")
    partes = [span.text.strip() for span in spans if span.text.strip()]
    return " ".join(partes)

def leer_fecha_y_etiqueta(tarjeta):
    bloques = tarjeta.find_elements(
        By.CSS_SELECTOR,
        ".fui-CardHeader__description > div:not([data-testid='card-classOrModuleName'])"
    )
    if not bloques:
        return "", ""

    bloque = bloques[0]
    etiquetas = []
    for elemento in bloque.find_elements(By.CSS_SELECTOR, "[data-test='tag-name']"):
        texto = elemento.text.strip()
        if texto:
            etiquetas.append(texto)

    lineas_fecha = []
    for linea in bloque.text.splitlines():
        texto = linea.strip()
        if not texto or texto in etiquetas or texto == "•":
            continue
        lineas_fecha.append(texto)

    return "\n".join(lineas_fecha), ", ".join(etiquetas)

def _id_de_tarjeta(carta):
    # A card with no points omits Col3. The assignment id is still on the card or its hover action.
    columnas = carta.find_elements(By.CSS_SELECTOR, "[id^='AssignmentCard-Col3-']")
    if columnas:
        return (columnas[0].get_attribute("id") or "").replace("AssignmentCard-Col3-", "", 1).strip()
    propio = (carta.get_attribute("id") or "").strip()
    if propio:
        return propio
    acciones = carta.find_elements(By.CSS_SELECTOR, "[id^='AssignmentCard-HoverAction-']")
    if acciones:
        return (acciones[0].get_attribute("id") or "").replace("AssignmentCard-HoverAction-", "", 1).strip()
    return ""

def leer_tarjeta_upcoming(titulo_el):
    tarjeta = titulo_el.find_element(
        By.XPATH,
        "./ancestor::div[contains(@class, 'fui-CardHeader__header')]/.."
    )
    cartas = titulo_el.find_elements(
        By.XPATH, "./ancestor::div[@data-test='assignment-card'][1]"
    )
    carta = cartas[0] if cartas else tarjeta

    materia = tarjeta.find_element(
        By.CSS_SELECTOR,
        "[data-testid='card-classOrModuleName']"
    ).text.strip()

    puntos = ""
    for area in carta.find_elements(
        By.CSS_SELECTOR, "[data-testid='action-contentArea1'], #contentArea1"
    ):
        texto = area.text.strip()
        if texto:
            puntos = texto
            break

    fecha, etiqueta = leer_fecha_y_etiqueta(tarjeta)
    grupo_fecha = leer_grupo_fecha(tarjeta)
    id_en_html = _id_de_tarjeta(carta)

    datos = {
        "id_en_html": id_en_html,
        "titulo": titulo_el.text.strip(),
        "materia": materia,
        "grupo_fecha": grupo_fecha,
        "fecha": fecha,
        "etiqueta": etiqueta,
    }
    if puntos:
        datos["puntos"] = puntos
    return datos

def _bajar_scroll_contenedor(driver, ultimo_elemento):
    driver.execute_script(
        """
        const el = arguments[0];
        el.scrollIntoView({block: 'start'});
        let nodo = el.parentElement;
        while (nodo && nodo !== document.body) {
            if (nodo.scrollHeight > nodo.clientHeight + 10) {
                nodo.scrollTop = nodo.scrollHeight;
            }
            nodo = nodo.parentElement;
        }
        window.scrollTo(0, document.body.scrollHeight);
        """,
        ultimo_elemento,
    )

def _subir_scroll_al_inicio(driver):
    driver.execute_script(
        """
        const todos = document.querySelectorAll('*');
        for (const nodo of todos) {
            if (nodo.scrollTop > 0) {
                nodo.scrollTop = 0;
            }
        }
        window.scrollTo(0, 0);
        """
    )

def _recolectar_tarjetas_con_scroll(driver, lector_tarjeta):
    por_id = {}
    orden = []
    intentos_sin_nuevas = 0

    for _ in range(80):
        titulos = driver.find_elements(
            By.CSS_SELECTOR,
            "span[data-test='assignment-card-title-all-up-view']"
        )
        if not titulos:
            break

        nuevas_en_paso = 0
        ultimo_titulo = None
        for titulo_el in titulos:
            try:
                datos = lector_tarjeta(titulo_el)
                ultimo_titulo = titulo_el
            except StaleElementReferenceException:
                continue

            id_tarea = datos["id_en_html"]
            if id_tarea not in por_id:
                por_id[id_tarea] = datos
                orden.append(id_tarea)
                nuevas_en_paso += 1

        if nuevas_en_paso > 0:
            intentos_sin_nuevas = 0
        else:
            intentos_sin_nuevas += 1
            if intentos_sin_nuevas >= 4:
                break

        if ultimo_titulo is None:
            break

        try:
            _bajar_scroll_contenedor(driver, ultimo_titulo)
        except StaleElementReferenceException:
            pass

        fin_espera = time.monotonic() + 3.0
        while time.monotonic() < fin_espera:
            ids_visibles = _ids_tarjetas_en_dom(driver)
            if ids_visibles - set(por_id.keys()):
                break
            time.sleep(0.3)

    _subir_scroll_al_inicio(driver)
    time.sleep(0.8)
    return [por_id[id_t] for id_t in orden]

def leer_tarjetas_upcoming(driver):
    return _recolectar_tarjetas_con_scroll(driver, leer_tarjeta_upcoming)

def leer_tarjeta_completed(titulo_el):
    tarjeta = titulo_el.find_element(
        By.XPATH,
        "./ancestor::div[@data-test='assignment-card'][1]"
    )

    id_en_html = (tarjeta.get_attribute("id") or "").strip()
    if not id_en_html:
        col3 = tarjeta.find_element(By.CSS_SELECTOR, "[id^='AssignmentCard-Col3-']")
        id_en_html = col3.get_attribute("id").replace("AssignmentCard-Col3-", "", 1)

    materia = tarjeta.find_element(
        By.CSS_SELECTOR,
        "[data-testid='card-classOrModuleName']"
    ).text.strip()

    areas_estado = tarjeta.find_elements(
        By.CSS_SELECTOR, "[data-testid='action-contentArea2'], #contentArea2"
    )
    areas_puntos = tarjeta.find_elements(
        By.CSS_SELECTOR, "[data-testid='action-contentArea1'], #contentArea1"
    )

    estado_lista = ""
    for area in areas_estado:
        texto_area = area.text.strip()
        if texto_area:
            estado_lista = texto_area
            break

    puntos = ""
    for area in areas_puntos:
        texto_puntos = area.text.strip()
        if texto_puntos:
            puntos = texto_puntos
            break

    fecha, etiqueta = leer_fecha_y_etiqueta(tarjeta)
    grupo_fecha = leer_grupo_fecha(tarjeta)

    datos = {
        "id_en_html": id_en_html,
        "titulo": titulo_el.text.strip(),
        "materia": materia,
        "grupo_fecha": grupo_fecha,
        "fecha": fecha,
        "etiqueta": etiqueta,
        "estado_lista": estado_lista,
    }
    if puntos:
        datos["puntos"] = puntos
    return datos

def leer_tarjetas_completed(driver):
    return _recolectar_tarjetas_con_scroll(driver, leer_tarjeta_completed)

def _estado_upcoming_cargado(driver):
    try:
        titulos = driver.find_elements(
            By.CSS_SELECTOR, "span[data-test='assignment-card-title-all-up-view']"
        )
        if titulos and titulos[0].is_displayed():
            return ("tarjetas", "")

        for aviso in driver.find_elements(By.CSS_SELECTOR, "h2[aria-live='polite']"):
            texto = aviso.text.strip()
            if texto and contains_any(texto, "upcoming"):
                return ("vacia", texto)
    except StaleElementReferenceException:
        return False
    return False

def leer_listado_upcoming(driver, espera):
    imprimir_paso(text("lists.select_upcoming"))
    seleccionar_categoria(espera, "Upcoming")

    tipo, _ = espera.until(
        _estado_upcoming_cargado,
        message="No aparecieron las tarjetas de Upcoming dentro de 60 segundos.",
    )
    if tipo == "vacia":
        imprimir_info(text("lists.empty_upcoming"))
        return []

    return leer_tarjetas_upcoming(driver)

def _ids_tarjetas_en_dom(driver):
    ids = set()
    try:
        for tarjeta in driver.find_elements(By.CSS_SELECTOR, "div[data-test='assignment-card']"):
            atributo = (tarjeta.get_attribute("id") or "").strip()
            if atributo:
                ids.add(atributo)
        for col3 in driver.find_elements(By.CSS_SELECTOR, "[id^='AssignmentCard-Col3-']"):
            atributo = (col3.get_attribute("id") or "").replace("AssignmentCard-Col3-", "", 1).strip()
            if atributo:
                ids.add(atributo)
    except StaleElementReferenceException:
        pass
    return ids

def _estado_cambio_pestana(driver, ids_anteriores, texto_vacio_previo=""):
    try:
        for aviso in driver.find_elements(By.CSS_SELECTOR, "h2[aria-live='polite']"):
            texto = aviso.text.strip()
            if texto and texto != texto_vacio_previo and not contains_any(texto, "upcoming"):
                return ("vacia", texto)

        ids_actuales = _ids_tarjetas_en_dom(driver)
        if ids_actuales and ids_actuales.isdisjoint(ids_anteriores):
            titulos = driver.find_elements(
                By.CSS_SELECTOR, "span[data-test='assignment-card-title-all-up-view']"
            )
            if titulos and titulos[0].is_displayed():
                return ("tarjetas", "")
    except StaleElementReferenceException:
        return False
    return False

def _estado_completed_cargado(driver, texto_vacio_previo=""):
    try:
        chips = driver.find_elements(
            By.CSS_SELECTOR, "[data-testid='action-contentArea2'], #contentArea2"
        )
        if chips:
            return ("tarjetas", "")

        for aviso in driver.find_elements(By.CSS_SELECTOR, "h2[aria-live='polite']"):
            texto = aviso.text.strip()
            if (
                texto
                and texto != texto_vacio_previo
                and not contains_any(texto, "past_due")
                and not contains_any(texto, "upcoming")
            ):
                return ("vacia", texto)
    except StaleElementReferenceException:
        return False
    return False

def _leer_texto_vacio_actual(driver):
    try:
        for aviso in driver.find_elements(By.CSS_SELECTOR, "h2[aria-live='polite']"):
            texto = aviso.text.strip()
            if texto:
                return texto
    except StaleElementReferenceException:
        pass
    return ""

def leer_listado_past_due(driver, espera):
    imprimir_paso(text("lists.select_past_due"))
    barra_pestanas = espera.until(
        EC.visibility_of_element_located((By.ID, "assignments-tabs")),
        message="No apareció la barra de pestañas (#assignments-tabs) dentro de 60 segundos.",
    )
    pestana_previa = barra_pestanas.get_attribute("data-active-tab") or ""
    ids_anteriores = _ids_tarjetas_en_dom(driver) if pestana_previa != "Past due" else set()
    texto_vacio_previo = _leer_texto_vacio_actual(driver) if pestana_previa != "Past due" else ""
    try:
        seleccionar_categoria(espera, "Past due")
    except TimeoutException as error:
        vistas = ", ".join(describir_pestanas(driver)) or "(ninguna)"
        raise TeamsScraperError(
            "teams.timeout",
            text("lists.missing_past_due") + " " + text("lists.tabs_seen", seen=vistas),
            error,
        ) from error

    tipo, texto_vacio = espera.until(
        lambda d: _estado_cambio_pestana(d, ids_anteriores, texto_vacio_previo),
        message="La lista de Past due no terminó de actualizarse tras cambiar de pestaña.",
    )
    if tipo == "tarjetas":
        return leer_tarjetas_upcoming(driver)

    imprimir_info(text("lists.empty_text", text=texto_vacio))
    return []

def leer_listado_completed(driver, espera):
    imprimir_paso(text("lists.select_completed"))
    barra_pestanas = espera.until(
        EC.visibility_of_element_located((By.ID, "assignments-tabs")),
        message="No apareció la barra de pestañas (#assignments-tabs) dentro de 60 segundos.",
    )
    pestana_previa = barra_pestanas.get_attribute("data-active-tab") or ""
    texto_vacio_previo = _leer_texto_vacio_actual(driver) if pestana_previa != "Completed" else ""
    try:
        seleccionar_categoria(espera, "Completed")
    except TimeoutException as error:
        vistas = ", ".join(describir_pestanas(driver)) or "(ninguna)"
        raise TeamsScraperError(
            "teams.timeout",
            text("lists.missing_completed") + " " + text("lists.tabs_seen", seen=vistas),
            error,
        ) from error

    tipo, texto_vacio = espera.until(
        lambda d: _estado_completed_cargado(d, texto_vacio_previo),
        message="No aparecieron las tarjetas de Completed (#contentArea2) dentro de 60 segundos.",
    )
    if tipo == "tarjetas":
        return leer_tarjetas_completed(driver)

    imprimir_info(text("lists.empty_text", text=texto_vacio))
    return []

def imprimir_tareas(tareas):
    imprimir_ok(text("lists.cards", count=len(tareas)))
    for indice, datos in enumerate(tareas, start=1):
        print(f"{CIAN}{NEGRITA}[{indice}] {datos['titulo']}{RESET}")
        print(f"  {DIM}{text('field.id')}:{RESET} {datos['id_en_html']}")
        print(f"  {DIM}{text('field.subject')}:{RESET}    {datos['materia']}")
        print(f"  {DIM}{text('field.teacher')}:{RESET}    {teacher_label(datos.get('docente'))}")
        if datos.get("grupo_fecha"):
            print(f"  {DIM}{text('field.group')}:{RESET}      {datos['grupo_fecha']}")
        if datos.get("fecha"):
            print(f"  {DIM}{text('field.date')}:{RESET}      {datos['fecha']}")
        if datos.get("etiqueta"):
            print(f"  {DIM}{text('field.tag')}:{RESET}   {datos['etiqueta']}")
        if "puntos" in datos:
            print(f"  {DIM}{text('field.points')}:{RESET}     {VERDE}{datos['puntos']}{RESET}")
        if "estado_lista" in datos:
            color = VERDE if label_match(datos["estado_lista"], "turned_in") else AMARILLO
            print(f"  {DIM}{text('field.status')}:{RESET}     {color}{datos['estado_lista']}{RESET}")
