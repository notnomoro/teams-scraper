from .errors import TeamsScraperError
from .i18n import text
import time

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .console import CIAN, DIM, NEGRITA, RESET, VERDE
from .downloads import descargar_archivos_de_detalle
from .ui_labels import label_match

def rol_de_seccion(seccion):
    if label_match(seccion, "reference"):
        return "profesor"
    return "no_confirmado"

def leer_metadatos(driver):
    filas = driver.find_elements(By.CSS_SELECTOR, "[class*='metadata-row']")
    if not filas:
        return []
    metadatos = []
    for span in filas[0].find_elements(By.TAG_NAME, "span"):
        texto = span.text.strip()
        if texto and texto != "•":
            metadatos.append(texto)
    return metadatos

def leer_archivos(driver):
    archivos = []
    for recurso in driver.find_elements(By.CSS_SELECTOR, "div[id^='resource-']"):
        id_recurso = recurso.get_attribute("id").replace("resource-", "", 1)
        if not id_recurso or id_recurso.endswith("-card"):
            continue

        seccion = ""
        pozos = recurso.find_elements(By.CSS_SELECTOR, "[class*='resource-well__']")
        if pozos:
            seccion = (pozos[0].get_attribute("aria-label") or "").strip()

        botones = recurso.find_elements(By.CSS_SELECTOR, "button[data-test='attachment']")
        if not botones:
            continue
        boton = botones[0]
        nombre = (boton.get_attribute("title") or boton.text).strip()
        archivos.append({
            "id_recurso": id_recurso,
            "nombre": nombre,
            "seccion": seccion,
            "rol": rol_de_seccion(seccion),
        })
    return archivos

def leer_detalle(driver):
    titulo = driver.find_element(By.CSS_SELECTOR, "h1[data-test='assignment-title']").text.strip()

    bloques_inst = driver.find_elements(By.CSS_SELECTOR, "[class*='assignment-details-description']")
    instrucciones = bloques_inst[0].text.strip() if bloques_inst else ""

    bloques_puntos = driver.find_elements(By.CSS_SELECTOR, "[data-test='assignment-details-point']")
    puntos = bloques_puntos[0].text.strip() if bloques_puntos else ""

    bloques_estado = driver.find_elements(By.CSS_SELECTOR, "[data-test='turn-in-status-text']")
    estado = bloques_estado[0].text.strip() if bloques_estado else ""

    metadatos = leer_metadatos(driver)

    if any(label_match(item, "multiple") for item in metadatos):
        varios_envios = "si"
    elif any(label_match(item, "one_submission") for item in metadatos):
        varios_envios = "no"
    else:
        varios_envios = "desconocido"

    return {
        "titulo": titulo,
        "instrucciones": instrucciones,
        "puntos": puntos,
        "estado_entrega": estado,
        "varios_envios": varios_envios,
        "metadatos": metadatos,
        "archivos": leer_archivos(driver),
    }

def imprimir_detalle(detalle, encabezado=None):
    print(f"{CIAN}{NEGRITA}{encabezado or text('detail.plain')}{RESET}")
    print(f"  {DIM}{text('field.title')}:{RESET}         {detalle['titulo']}")
    print(f"  {DIM}{text('field.points')}:{RESET}         {detalle['puntos']}")
    print(f"  {DIM}{text('field.turn_in')}:{RESET} {detalle['estado_entrega']}")
    print(f"  {DIM}{text('field.multiple')}:{RESET}  {detalle['varios_envios']}")
    print(f"  {DIM}{text('field.instructions')}:{RESET}  {detalle['instrucciones']}")
    print(f"  {DIM}{text('field.files')}:{RESET}       {len(detalle['archivos'])}")
    for archivo in detalle["archivos"]:
        print(f"    - {NEGRITA}{archivo['nombre']}{RESET}")
        print(f"      {DIM}{text('field.id')}:{RESET} {archivo['id_recurso']}")
        print(f"      {DIM}{text('field.section')}:{RESET}    {archivo['seccion']}")
        print(f"      {DIM}{text('field.role')}:{RESET}        {archivo['rol']}")
        if archivo.get("ruta_local"):
            print(f"      {DIM}{text('field.download')}:{RESET}   {VERDE}{archivo['ruta_local']}{RESET}")

def volver_a_la_lista(driver, espera):
    boton = driver.find_element(By.CSS_SELECTOR, "a[data-test='back-button']")
    boton.click()
    espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "span[data-test='assignment-card-title-all-up-view']")
        )
    )

def _buscar_titulo_con_scroll(driver, espera, id_en_html):
    espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "span[data-test='assignment-card-title-all-up-view']")
        )
    )
    selector_tarjeta = (
        f"div[data-test='assignment-card'][id='{id_en_html}'], "
        f"[id='AssignmentCard-Col3-{id_en_html}']"
    )

    for paso in range(60):
        coincidencias = driver.find_elements(By.CSS_SELECTOR, selector_tarjeta)
        if coincidencias:
            ancla = coincidencias[0]
            if ancla.get_attribute("data-test") == "assignment-card":
                tarjeta = ancla
            else:
                tarjeta = ancla.find_element(
                    By.XPATH,
                    "./ancestor::div[.//span[@data-test='assignment-card-title-all-up-view']][1]",
                )
            titulo_lista = tarjeta.find_element(
                By.CSS_SELECTOR, "span[data-test='assignment-card-title-all-up-view']"
            )
            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'});", titulo_lista
            )
            return titulo_lista

        if paso == 0:
            driver.execute_script(
                """
                for (const nodo of document.querySelectorAll('*')) {
                    if (nodo.scrollTop > 0) nodo.scrollTop = 0;
                }
                """
            )
            time.sleep(0.5)
            continue

        titulos = driver.find_elements(
            By.CSS_SELECTOR, "span[data-test='assignment-card-title-all-up-view']"
        )
        if not titulos:
            break
        try:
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
                """,
                titulos[-1],
            )
        except StaleElementReferenceException:
            pass
        time.sleep(1.0)

    raise TeamsScraperError("teams.card_missing", text("teams.card_missing", task_id=id_en_html))

def leer_detalle_de_tarea(driver, espera, id_en_html, descargar=True):
    titulo_lista = _buscar_titulo_con_scroll(driver, espera, id_en_html)
    titulo_lista.click()
    espera.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "h1[data-test='assignment-title']"))
    )

    try:
        detalle = leer_detalle(driver)
        if descargar and detalle["archivos"]:
            descargar_archivos_de_detalle(driver, detalle["archivos"])
        return detalle
    finally:
        volver_a_la_lista(driver, espera)
