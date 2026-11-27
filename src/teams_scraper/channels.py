from .errors import TeamsScraperError
from .i18n import text
import json
import re
import time

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .checks import detener_si_pide_inicio
from .ui_labels import LABELS, contains_any, css_aria, css_aria_prefix, css_tab, css_title, label_match
from .console import (
    AMARILLO,
    CIAN,
    DIM,
    NEGRITA,
    RESET,
    VERDE,
    alertar_y_esperar_usuario,
    imprimir_aviso,
    imprimir_info,
    imprimir_ok,
    imprimir_paso,
)
from .downloads import (
    _calcular_sha256,
    _esperar_archivo_descargado,
    _limpiar_nombre_archivo,
    _limpiar_temporales_previos,
    carpeta_descargas,
    carpeta_temporal_descargas,
)
from .subjects import _normalizar_texto, docente_de
from .lists import leer_fecha_y_etiqueta, leer_grupo_fecha

def abrir_teams_principal(driver, espera):
    driver.switch_to.default_content()
    imprimir_paso(text("channels.open_teams"))
    tarjetas_visibles = driver.find_elements(
        By.CSS_SELECTOR, "button[data-testid='team-name']"
    )
    if any(t.is_displayed() for t in tarjetas_visibles):
        return

    espera.until(
        EC.invisibility_of_element_located((By.ID, "loading-screen"))
    )
    boton = espera.until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, css_aria("teams", "button")))
    )
    boton.click()

def listar_materias_en_grid(driver, espera, materias_config):
    driver.switch_to.default_content()
    espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "button[data-testid='team-name']")
        ),
        message="No aparecieron las tarjetas de materias en Teams.",
    )
    time.sleep(0.5)

    tarjetas = driver.find_elements(
        By.CSS_SELECTOR, "div[role='group'][data-tid$='-team-card']"
    )
    resultado = []
    vistos = set()

    for tarjeta in tarjetas:
        try:
            id_team = (tarjeta.get_attribute("data-tid") or "").strip()
            botones = tarjeta.find_elements(
                By.CSS_SELECTOR, "button[data-testid='team-name']"
            )
            if not botones:
                continue
            nombre = (
                botones[0].get_attribute("aria-label") or botones[0].text or ""
            ).strip()
            if not nombre or nombre in vistos:
                continue
            vistos.add(nombre)
            resultado.append(
                {
                    "id_team": id_team,
                    "nombre": nombre,
                    "docente": docente_de(nombre, materias_config),
                }
            )
        except StaleElementReferenceException:
            continue

    return resultado

def imprimir_materias_detectadas(materias_grid):
    imprimir_ok(text("channels.found", count=len(materias_grid)))
    for idx, mat in enumerate(materias_grid, start=1):
        print(
            f"  {CIAN}{NEGRITA}[{idx}]{RESET} {mat['nombre']} "
            f"{DIM}(Docente: {mat['docente']}){RESET}"
        )

def entrar_a_materia(driver, espera, nombre_materia_buscada):
    driver.switch_to.default_content()
    buscado = _normalizar_texto(nombre_materia_buscada)
    botones = driver.find_elements(By.CSS_SELECTOR, "button[data-testid='team-name']")
    objetivo = None
    nombre_real = nombre_materia_buscada

    for boton in botones:
        try:
            nombre = (boton.get_attribute("aria-label") or boton.text or "").strip()
            if _normalizar_texto(nombre) == buscado or buscado in _normalizar_texto(nombre):
                objetivo = boton
                nombre_real = nombre
                break
        except StaleElementReferenceException:
            continue

    if objetivo is None:
        raise TeamsScraperError("teams.class_missing", text("teams.class_missing", name=nombre_materia_buscada))

    imprimir_paso(text("channels.enter", name=nombre_real))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", objetivo)
    objetivo.click()

    espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "h2[data-tid='channelTitle-text']")
        ),
        message=f"No cargó el canal en '{nombre_real}'.",
    )
    return nombre_real

def _texto_corto(texto, limite=110):
    plano = " ".join((texto or "").split())
    if len(plano) <= limite:
        return plano
    return plano[:limite] + "…"

def _scroll_post_hacia_arriba(driver, elemento):
    return driver.execute_script(
        """
        const el = arguments[0];
        let nodo = el.parentElement;
        let movio = false;
        function subir(caja) {
            if (!caja || caja.scrollHeight <= caja.clientHeight + 10 || caja.scrollTop <= 0) {
                return false;
            }
            const antes = caja.scrollTop;
            caja.scrollTop = Math.max(0, caja.scrollTop - 600);
            return caja.scrollTop !== antes;
        }
        while (nodo && nodo !== document.body) {
            if (subir(nodo)) movio = true;
            nodo = nodo.parentElement;
        }
        const pista = document.querySelector("div[data-tid='channel-pane-runway']");
        if (subir(pista)) movio = true;
        return movio;
        """,
        elemento,
    )

def _datos_de_un_post(msg, materia, canal, conocidos):
    id_mid = (msg.get_attribute("data-mid") or "").strip()
    if not id_mid:
        return None

    for b_mas in msg.find_elements(
        By.CSS_SELECTOR, "#see-more-container button[aria-expanded='false']"
    ):
        if b_mas.is_displayed():
            b_mas.click()

    autores = msg.find_elements(By.CSS_SELECTOR, "[id^='author-']")
    autor = autores[0].text.strip() if autores else ""

    tiempos = msg.find_elements(By.CSS_SELECTOR, "time[data-tid='timestamp']")
    fecha = (
        (tiempos[0].get_attribute("aria-label") or tiempos[0].text or "").strip()
        if tiempos
        else ""
    )

    asuntos = msg.find_elements(By.CSS_SELECTOR, "h2[data-tid='subject-line']")
    asunto = asuntos[0].text.strip() if asuntos else ""

    cuerpos = msg.find_elements(By.CSS_SELECTOR, "div[data-tid='message-body']")
    cuerpo = cuerpos[0].text.strip() if cuerpos else ""

    texto_final = f"{asunto} — {cuerpo}" if (asunto and cuerpo) else (asunto or cuerpo)
    if not texto_final:
        return None

    id_notif = f"post_{id_mid}"
    mensaje_anterior = conocidos.get(id_notif)
    return {
        "id_notificacion": id_notif,
        "id_mensaje": id_mid,
        "materia": materia,
        "canal": canal,
        "autor": autor,
        "asunto": asunto,
        "mensaje": texto_final,
        "fecha_notificacion": fecha,
        "es_nueva": mensaje_anterior is None,
        "cambio": mensaje_anterior is not None and mensaje_anterior != texto_final,
        "mensaje_anterior": mensaje_anterior or "",
    }

def leer_posts_canal_actual(driver, espera, materia, canal="General", conocidos=None):
    if conocidos is None:
        conocidos = {}

    driver.switch_to.default_content()
    imprimir_paso(text("channels.posts", subject=materia, channel=canal))

    try:
        WebDriverWait(driver, 15).until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, "div[data-tid='channel-pane-message']")
            )
        )
    except TimeoutException:
        imprimir_info(text("channels.no_posts_visible", subject=materia, channel=canal))
        return []

    por_id = {}
    orden = []
    intentos_sin_nuevas = 0

    for _ in range(50):
        mensajes_els = driver.find_elements(
            By.CSS_SELECTOR, "div[data-tid='channel-pane-message']"
        )
        if not mensajes_els:
            break

        primero = None
        nuevas_en_paso = 0
        for msg in mensajes_els:
            try:
                if primero is None:
                    primero = msg
                pub = _datos_de_un_post(msg, materia, canal, conocidos)
            except StaleElementReferenceException:
                continue
            if not pub or pub["id_notificacion"] in por_id:
                continue
            por_id[pub["id_notificacion"]] = pub
            orden.append(pub["id_notificacion"])
            nuevas_en_paso += 1

        if nuevas_en_paso:
            intentos_sin_nuevas = 0
            imprimir_info(text("channels.posts_scrolled", count=len(orden)))
        else:
            intentos_sin_nuevas += 1
            if intentos_sin_nuevas >= 3:
                break

        if primero is None:
            break
        try:
            movio = _scroll_post_hacia_arriba(driver, primero)
        except StaleElementReferenceException:
            movio = False
        time.sleep(0.8)
        if not movio and intentos_sin_nuevas >= 1:
            break

    publicaciones = [por_id[clave] for clave in orden]

    nuevas = sum(1 for pub in publicaciones if pub["es_nueva"])
    cambiaron = sum(1 for pub in publicaciones if pub["cambio"])
    imprimir_ok(text("channels.posts_count", channel=canal, count=len(publicaciones), new=nuevas, changed=cambiaron))
    for idx, pub in enumerate(publicaciones, start=1):
        if pub["es_nueva"]:
            etiqueta = f"{VERDE}{text('tag.new')}{RESET}"
        elif pub["cambio"]:
            etiqueta = f"{AMARILLO}{text('tag.changed')}{RESET}"
        else:
            etiqueta = f"{DIM}{text('tag.stored')}{RESET}"
        print(
            f"  {etiqueta} {CIAN}{NEGRITA}[POST {idx}]{RESET} {NEGRITA}{pub['autor']}{RESET} "
            f"{DIM}({pub['fecha_notificacion']}){RESET}"
        )
        print(f"    {DIM}{text('field.id')}:{RESET} {pub['id_notificacion']}")
        if pub["asunto"]:
            print(f"    {DIM}{text('field.topic')}:{RESET}  {pub['asunto']}")
        print(f"    {DIM}{text('field.message')}:{RESET} {_texto_corto(pub['mensaje'])}")
        if pub["cambio"]:
            print(f"    {DIM}{text('field.before')}:{RESET}   {_texto_corto(pub['mensaje_anterior'])}")

    return publicaciones

def _clic_seguro(driver, elemento):
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", elemento)
    try:
        elemento.click()
    except ElementClickInterceptedException:
        driver.execute_script("arguments[0].click();", elemento)

def _leer_migas(driver):
    # The last crumb is the open folder. Documents is the root. An empty list means the iframe is not ready yet.
    if not _cambiar_a_contexto_sharepoint(driver):
        return []
    titulos = []
    for boton in driver.find_elements(
        By.CSS_SELECTOR, "button[data-automationid='breadcrumb-crumb']"
    ):
        try:
            spans = boton.find_elements(By.CSS_SELECTOR, "span[title]")
            if not spans:
                continue
            titulo = (spans[0].get_attribute("title") or spans[0].text or "").strip()
            if titulo:
                titulos.append(titulo)
        except StaleElementReferenceException:
            continue
    return titulos

def _texto_ruta(migas):
    return " / ".join(migas)

def _ruta_actual(driver):
    if not _cambiar_a_contexto_sharepoint(driver):
        return []
    items = driver.find_elements(
        By.CSS_SELECTOR, "li[data-automationid='breadcrumb-listitem']"
    )
    if not items:
        return _leer_migas(driver)

    clave = items[-1].get_attribute("data-item-key") or ""
    try:
        partes = json.loads(clave)
    except json.JSONDecodeError:
        return _leer_migas(driver)
    if not isinstance(partes, list) or not partes or not isinstance(partes[-1], str):
        return _leer_migas(driver)

    camino = partes[-1]
    marca = "Documentos compartidos"
    if marca in camino:
        resto = camino.split(marca, 1)[1].strip("/")
        nombres = [pedazo for pedazo in resto.split("/") if pedazo]
        return ["Documents", *nombres]
    if camino == "":
        return ["Documents"]
    return _leer_migas(driver)

def _canal_de_migas(migas):
    if len(migas) >= 2 and label_match(migas[0], "documents"):
        return migas[1]
    return migas[-1] if migas else ""

def _items_menu_migas(driver):
    selector = "#breadcrumb-menu-id button[role='menuitem']"
    if _cambiar_a_contexto_sharepoint(driver):
        items = driver.find_elements(By.CSS_SELECTOR, selector)
        if items:
            return items
    driver.switch_to.default_content()
    return driver.find_elements(By.CSS_SELECTOR, selector)

def _hoja_actual(driver):
    migas = _leer_migas(driver)
    return migas[-1] if migas else ""

def _clic_miga(driver, titulo):
    if not _cambiar_a_contexto_sharepoint(driver):
        raise TeamsScraperError("teams.read_failed", text("teams.not_in_files"))
    if _hoja_actual(driver) == titulo:
        return

    for boton in driver.find_elements(
        By.CSS_SELECTOR, "button[data-automationid='breadcrumb-crumb']"
    ):
        spans = boton.find_elements(By.CSS_SELECTOR, "span[title]")
        if not spans:
            continue
        nombre = (spans[0].get_attribute("title") or "").strip()
        if nombre != titulo or boton.get_attribute("aria-haspopup") == "menu":
            continue
        _clic_seguro(driver, boton)
        return

    overflow = driver.find_elements(
        By.CSS_SELECTOR, "button[data-automationid='breadcrumb-overflow']"
    )
    if not overflow:
        raise TeamsScraperError("teams.read_failed", text("teams.crumb_missing", name=titulo))

    _clic_seguro(driver, overflow[0])
    fin = time.monotonic() + 4
    while time.monotonic() < fin:
        if _hoja_actual(driver) == titulo:
            imprimir_info(text("channels.parent_direct", name=titulo))
            return
        menu = _items_menu_migas(driver)
        if not menu:
            time.sleep(0.3)
            continue
        for item in menu:
            spans = item.find_elements(By.CSS_SELECTOR, ".ms-ContextualMenu-itemText")
            texto = (spans[0].text if spans else item.text).strip()
            if texto == titulo:
                _clic_seguro(driver, item)
                return
        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
        raise TeamsScraperError("teams.read_failed", text("teams.folder_menu_missing", name=titulo))

    if _hoja_actual(driver) == titulo:
        imprimir_info(text("channels.parent_direct", name=titulo))
        return
    raise TeamsScraperError(
        "teams.read_failed",
        text("teams.crumb_back_failed", name=titulo, path=_texto_ruta(_leer_migas(driver))),
    )

def _esperar_miga(driver, titulo):
    WebDriverWait(driver, 25).until(
        lambda d: (_leer_migas(d) or [""])[-1] == titulo,
        message=f"La ruta no cambió a '{titulo}'.",
    )

def _carpeta_esta_vacia(driver):
    if not _cambiar_a_contexto_sharepoint(driver):
        return False
    avisos = driver.find_elements(
        By.CSS_SELECTOR, "div[data-automationid='list-empty-placeholder-title']"
    )
    heroes = driver.find_elements(By.CSS_SELECTOR, "span[data-id='heroField']")
    return any(a.is_displayed() for a in avisos) and len(heroes) == 0

def _esperar_contenido_carpeta(driver):
    fin = time.monotonic() + 20
    while time.monotonic() < fin:
        if _hay_bloqueo_sharepoint(driver):
            alertar_y_esperar_usuario(
                text("channels.sharepoint_folder"),
                code="teams.sharepoint_unavailable",
            )
        if not _cambiar_a_contexto_sharepoint(driver):
            time.sleep(0.4)
            continue
        if driver.find_elements(By.CSS_SELECTOR, "span[data-id='heroField']"):
            return "lista"
        if _carpeta_esta_vacia(driver):
            time.sleep(1.5)
            if _carpeta_esta_vacia(driver):
                return "vacia"
        time.sleep(0.4)
    migas = _leer_migas(driver)
    raise TimeoutException(
        f"La carpeta '{_texto_ruta(migas)}' no mostró archivos ni 'This folder is empty'."
    )

def _contenedor_archivos(driver):
    cajas = driver.find_elements(
        By.CSS_SELECTOR, "div[data-spartan-scroll-container='true']"
    )
    return cajas[0] if cajas else None

def _recolectar_filas_archivos(driver):
    if not _cambiar_a_contexto_sharepoint(driver):
        raise TeamsScraperError("teams.sharepoint_unavailable", text("teams.sharepoint_unavailable"))
    contenedor = _contenedor_archivos(driver)
    if contenedor is not None:
        driver.execute_script("arguments[0].scrollTop = 0;", contenedor)
        time.sleep(0.4)

    acumulado = {}
    orden = []

    def tomar():
        for fila in driver.find_elements(
            By.CSS_SELECTOR, "div[role='row'][data-automationid^='row-']"
        ):
            try:
                datos = _leer_fila_sharepoint(fila)
            except StaleElementReferenceException:
                continue
            if not datos or datos["nombre"] in acumulado:
                continue
            acumulado[datos["nombre"]] = datos
            orden.append(datos["nombre"])

    tomar()
    if contenedor is None:
        return [acumulado[nombre] for nombre in orden]

    sin_nuevas = 0
    for _ in range(40):
        antes = len(orden)
        en_fondo = driver.execute_script(
            """
            const c = arguments[0];
            const tope = Math.max(c.scrollHeight - c.clientHeight, 0);
            c.scrollTop = Math.min(c.scrollTop + 400, tope);
            return c.scrollTop + c.clientHeight >= c.scrollHeight - 4;
            """,
            contenedor,
        )
        time.sleep(0.35)
        tomar()
        if len(orden) == antes:
            sin_nuevas += 1
        else:
            sin_nuevas = 0
        if en_fondo and sin_nuevas >= 2:
            break
    return [acumulado[nombre] for nombre in orden]

def _fila_por_nombre(driver, nombre):
    if not _cambiar_a_contexto_sharepoint(driver):
        return None
    contenedor = _contenedor_archivos(driver)
    if contenedor is not None:
        driver.execute_script("arguments[0].scrollTop = 0;", contenedor)
        time.sleep(0.2)

    for _ in range(30):
        for fila in driver.find_elements(
            By.CSS_SELECTOR, "div[role='row'][data-automationid^='row-']"
        ):
            try:
                datos = _leer_fila_sharepoint(fila)
            except StaleElementReferenceException:
                continue
            if datos and datos["nombre"] == nombre:
                return fila
        if contenedor is None:
            return None
        en_fondo = driver.execute_script(
            """
            const c = arguments[0];
            const tope = Math.max(c.scrollHeight - c.clientHeight, 0);
            if (c.scrollTop >= tope - 4) return true;
            c.scrollTop = Math.min(c.scrollTop + 400, tope);
            return false;
            """,
            contenedor,
        )
        time.sleep(0.3)
        if en_fondo:
            return None
    return None

def _entrar_en_carpeta(driver, nombre):
    fila = _fila_por_nombre(driver, nombre)
    if fila is None:
        raise TeamsScraperError("teams.read_failed", text("teams.folder_missing", name=nombre))
    heroes = fila.find_elements(By.CSS_SELECTOR, "span[data-id='heroField']")
    if not heroes:
        raise TeamsScraperError("teams.read_failed", text("teams.row_unclickable", name=nombre))
    _clic_seguro(driver, heroes[0])
    _esperar_miga(driver, nombre)

def _descargar_archivo_en_ruta(
    driver, store, materia, canal, ruta, nombre, ejecucion_id
):
    fila = _fila_por_nombre(driver, nombre)
    if fila is None:
        imprimir_aviso(text("channels.file_lost", name=nombre))
        return False
    try:
        datos = _leer_fila_sharepoint(fila)
    except StaleElementReferenceException:
        return False
    if not datos or datos["es_carpeta"]:
        return False

    previo = store.channel_file_downloaded(materia, canal, ruta, nombre)
    if previo is not None:
        imprimir_info(text("channels.already", name=nombre))
        return True

    resultado = _descargar_fila_sharepoint(driver, fila, datos, materia)
    store.save_channel_file(
        {
            **datos,
            "materia": materia,
            "canal": canal,
            "carpeta": ruta,
            "descargado_ok": bool(resultado),
            "ruta_local": resultado["ruta_local"] if resultado else "",
            "hash_contenido": resultado["hash_contenido"] if resultado else "",
        },
        run_id=ejecucion_id,
    )
    return bool(resultado)

def _recorrer_carpeta_actual(driver, materia, store, ejecucion_id, visitadas):
    estado = _esperar_contenido_carpeta(driver)
    migas = _ruta_actual(driver)
    visibles = _leer_migas(driver)
    ruta = _texto_ruta(migas)
    if not ruta or ruta in visitadas:
        return 0, 0
    visitadas.add(ruta)
    canal = _canal_de_migas(migas)
    padre = visibles[-1] if visibles else migas[-1]
    imprimir_paso(text("channels.path", path=ruta))

    if estado == "vacia":
        store.save_channel_folder(
            {"materia": materia, "canal": canal, "ruta": ruta, "vacia": True},
            run_id=ejecucion_id,
        )
        imprimir_info(text("channels.empty_folder", path=ruta))
        return 0, 1

    filas = _recolectar_filas_archivos(driver)
    carpetas = [fila["nombre"] for fila in filas if fila["es_carpeta"]]
    archivos = [fila["nombre"] for fila in filas if not fila["es_carpeta"]]
    store.save_channel_folder(
        {"materia": materia, "canal": canal, "ruta": ruta, "vacia": False},
        run_id=ejecucion_id,
    )
    imprimir_ok(text("channels.folder_count", path=ruta, files=len(archivos), folders=len(carpetas)))

    descargados = 0
    for nombre in archivos:
        if _descargar_archivo_en_ruta(
            driver, store, materia, canal, ruta, nombre, ejecucion_id,
        ):
            descargados += 1

    total_carpetas = 1
    for nombre in carpetas:
        _entrar_en_carpeta(driver, nombre)
        bajados, vistas = _recorrer_carpeta_actual(
            driver, materia, store, ejecucion_id, visitadas,
        )
        descargados += bajados
        total_carpetas += vistas
        _clic_miga(driver, padre)
        _esperar_miga(driver, padre)

    return descargados, total_carpetas

def _tabs_visibles(driver):
    partes = []
    for boton in driver.find_elements(By.CSS_SELECTOR, "button[role='tab'], [role='tab']"):
        try:
            if not boton.is_displayed():
                continue
            ident = boton.get_attribute("data-tid") or boton.get_attribute("id") or ""
            etiqueta = boton.get_attribute("aria-label") or ""
            texto = " ".join((boton.text or "").split())
            if ident or etiqueta or texto:
                partes.append(f"{ident} | {etiqueta} | {texto}")
        except StaleElementReferenceException:
            continue
    return partes


def _buscar_tab_archivos(driver):
    selector = ", ".join(
        [
            css_tab("shared"),
            css_tab("files"),
            "[data-tid='data-tid-Shared']",
            "[data-tid='data-tid-Files']",
            "[data-tid='data-tid-Archivos']",
        ]
    )
    for boton in driver.find_elements(By.CSS_SELECTOR, selector):
        try:
            if boton.is_displayed():
                return boton
        except StaleElementReferenceException:
            continue
    for boton in driver.find_elements(By.CSS_SELECTOR, "button[role='tab'], [role='tab']"):
        try:
            blob = " ".join(
                [
                    boton.get_attribute("aria-label") or "",
                    boton.text or "",
                    boton.get_attribute("data-tid") or "",
                ]
            )
            if contains_any(blob, "shared") or contains_any(blob, "files"):
                if boton.is_displayed():
                    return boton
        except StaleElementReferenceException:
            continue
    return False


def _abrir_tab_archivos(driver, espera):
    try:
        return espera.until(lambda navegador: _buscar_tab_archivos(navegador))
    except TimeoutException as error:
        vistas = ", ".join(_tabs_visibles(driver)) or "(ninguna)"
        raise TeamsScraperError(
            "teams.timeout",
            text("channels.shared_missing", seen=vistas),
            error,
        ) from error


def abrir_pestana_shared(driver, espera, materia):
    driver.switch_to.default_content()
    imprimir_paso(text("channels.shared_tab", name=materia))
    tab_shared = _abrir_tab_archivos(driver, espera)
    tab_shared.click()
    time.sleep(2.5)

    espera_migas = WebDriverWait(driver, 90, poll_frequency=2.5)
    try:
        espera_migas.until(
            lambda d: bool(_leer_migas(d)),
            message="No apareció la ruta (Documents / …) en Shared.",
        )
    except TimeoutException:
        if _hay_bloqueo_sharepoint(driver):
            alertar_y_esperar_usuario(
                text("channels.sharepoint_shared"),
                code="teams.sharepoint_unavailable",
            )
            espera_migas.until(
                lambda d: bool(_leer_migas(d)),
                message="No apareció la ruta (Documents / …) en Shared.",
            )
        else:
            raise

    migas = _leer_migas(driver)
    imprimir_ok(text("channels.current_path", path=_texto_ruta(migas)))
    return migas

def _es_raiz_archivos(nombre):
    plano = " ".join((nombre or "").split()).casefold()
    return label_match(nombre, "documents") or plano.startswith("documento")


def _elegir_raiz_en_menu(driver):
    if not _cambiar_a_contexto_sharepoint(driver):
        return None
    overflow = driver.find_elements(By.CSS_SELECTOR, "button[data-automationid='breadcrumb-overflow']")
    if not overflow:
        return None
    _clic_seguro(driver, overflow[0])
    fin = time.monotonic() + 4
    while time.monotonic() < fin:
        menu = _items_menu_migas(driver)
        if not menu:
            time.sleep(0.3)
            continue
        elegido = menu[0]
        for item in menu:
            spans = item.find_elements(By.CSS_SELECTOR, ".ms-ContextualMenu-itemText")
            texto = (spans[0].text if spans else item.text).strip()
            if _es_raiz_archivos(texto):
                elegido = item
                break
        _clic_seguro(driver, elegido)
        time.sleep(1.0)
        return _hoja_actual(driver) or True
    return None


def recorrer_shared_desde_raiz(driver, espera, materia, store, ejecucion_id=None):
    migas = abrir_pestana_shared(driver, espera, materia)
    if not migas or not _es_raiz_archivos(migas[-1]):
        imprimir_paso(text("channels.not_root"))
        raiz = next((nombre for nombre in migas if _es_raiz_archivos(nombre)), None)
        subio = False
        if raiz is not None:
            try:
                _clic_miga(driver, raiz)
                _esperar_miga(driver, raiz)
                subio = True
            except (TeamsScraperError, TimeoutException):
                subio = False
        if not subio:
            for candidato in LABELS["documents"]:
                try:
                    _clic_miga(driver, candidato)
                    _esperar_miga(driver, candidato)
                    subio = True
                    break
                except (TeamsScraperError, TimeoutException):
                    continue
        if not subio:
            hoja = _elegir_raiz_en_menu(driver)
            subio = bool(hoja)
        if subio:
            imprimir_ok(text("channels.current_path", path=_texto_ruta(_leer_migas(driver))))
        else:
            imprimir_aviso(text("channels.stay_folder", path=_texto_ruta(migas)))

    return _recorrer_carpeta_actual(driver, materia, store, ejecucion_id, set())

def _cambiar_a_contexto_sharepoint(driver):
    selector = (
        "div[data-automationid='spgrid'], #listTabPanel, div[class*='itemErrorTitle']"
    )
    try:
        if driver.find_elements(By.CSS_SELECTOR, selector):
            return True
    except WebDriverException:
        pass

    driver.switch_to.default_content()
    if driver.find_elements(By.CSS_SELECTOR, selector):
        return True

    for iframe in driver.find_elements(By.TAG_NAME, "iframe"):
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(iframe)
            if driver.find_elements(By.CSS_SELECTOR, selector):
                return True
        except WebDriverException:
            continue

    driver.switch_to.default_content()
    return False

def _hay_bloqueo_sharepoint(driver):
    if not _cambiar_a_contexto_sharepoint(driver):
        return False
    errores = driver.find_elements(By.CSS_SELECTOR, "div[class*='itemErrorTitle']")
    return any(e.is_displayed() for e in errores)

def _buscar_carpeta_materiales(driver):
    if not _cambiar_a_contexto_sharepoint(driver):
        return None
    for span in driver.find_elements(By.CSS_SELECTOR, "span[data-id='heroField']"):
        try:
            titulo = (span.get_attribute("title") or span.text or "").strip()
            if _normalizar_texto(titulo) in (
                "materiales de clase",
                "class materials",
                "material de clase",
            ):
                return span
        except StaleElementReferenceException:
            continue
    return None

def _archivos_interiores_cargados(driver):
    if not _cambiar_a_contexto_sharepoint(driver):
        return False
    if _buscar_carpeta_materiales(driver) is not None:
        return False
    heros = driver.find_elements(By.CSS_SELECTOR, "span[data-id='heroField']")
    return len(heros) > 0

def abrir_pestana_shared_y_materiales(driver, espera, materia):
    driver.switch_to.default_content()
    imprimir_paso(text("channels.shared_tab", name=materia))
    tab_shared = _abrir_tab_archivos(driver, espera)
    tab_shared.click()
    time.sleep(2.5)

    imprimir_paso(text("channels.wait_materials"))
    espera_pausada = WebDriverWait(driver, 90, poll_frequency=2.5)
    try:
        carpeta_el = espera_pausada.until(_buscar_carpeta_materiales)
    except TimeoutException:
        if _hay_bloqueo_sharepoint(driver):
            alertar_y_esperar_usuario(
                text("channels.sharepoint_shared"),
                code="teams.sharepoint_unavailable",
            )
        carpeta_el = espera_pausada.until(
            _buscar_carpeta_materiales,
            message="No apareció la carpeta 'Materiales de clase' en Shared.",
        )

    nombre_carpeta = (carpeta_el.get_attribute("title") or carpeta_el.text).strip()
    imprimir_ok(text("channels.folder_found", name=nombre_carpeta))
    carpeta_el.click()
    time.sleep(2.0)

    imprimir_paso(text("channels.wait_files", name=nombre_carpeta))
    espera_pausada.until(
        _archivos_interiores_cargados,
        message=f"No terminaron de cargar los archivos dentro de '{nombre_carpeta}'.",
    )
    time.sleep(1.0)
    return nombre_carpeta

def _leer_fila_sharepoint(fila):
    id_fila = (
        fila.get_attribute("data-selection-index")
        or fila.get_attribute("data-automationid")
        or ""
    ).strip()
    heros = fila.find_elements(By.CSS_SELECTOR, "span[data-id='heroField']")
    if not heros:
        return None

    nombre = (heros[0].get_attribute("title") or heros[0].text or "").strip()
    if not nombre:
        return None

    iconos_carpeta = fila.find_elements(
        By.CSS_SELECTOR,
        "[data-automationid='field-DocIcon'] i[aria-label*='folder'], "
        "[data-automationid='field-DocIcon'] i[aria-label*='Folder'], "
        "[data-automationid='field-DocIcon'] i[aria-label*='carpeta'], "
        "[data-automationid='field-DocIcon'] i[aria-label*='Carpeta']",
    )
    mod_els = fila.find_elements(By.CSS_SELECTOR, "[data-automationid='field-Modified']")
    ed_els = fila.find_elements(By.CSS_SELECTOR, "[data-automationid='field-Editor']")

    return {
        "id_fila": id_fila,
        "nombre": nombre,
        "es_carpeta": len(iconos_carpeta) > 0,
        "modificado": (mod_els[0].get_attribute("title") or mod_els[0].text or "").strip()
        if mod_els
        else "",
        "autor": ed_els[0].text.strip().strip('"') if ed_els else "",
    }

def _descargar_fila_sharepoint(driver, fila, datos_fila, materia):
    nombre = datos_fila["nombre"]
    carpeta_temp = carpeta_temporal_descargas()
    carpeta_final = carpeta_descargas()
    carpeta_final.mkdir(parents=True, exist_ok=True)

    _limpiar_temporales_previos(carpeta_temp)
    imprimir_paso(text("channels.download_class", name=nombre))

    try:
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", fila
        )
        time.sleep(0.3)

        celdas_grises = fila.find_elements(
            By.CSS_SELECTOR, "[data-automationid='field-Modified']"
        )
        if celdas_grises:
            try:
                ActionChains(driver).move_to_element(celdas_grises[0]).perform()
                time.sleep(0.3)
            except WebDriverException:
                pass

        boton_more = fila.find_element(
            By.CSS_SELECTOR, "button[data-automationid='moreActionsHeroField']"
        )
        driver.execute_script("arguments[0].click();", boton_more)

        boton_download = WebDriverWait(driver, 8).until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, "button[data-automationid='downloadCommand']")
            )
        )
        driver.execute_script("arguments[0].click();", boton_download)
    except TimeoutException:
        imprimir_aviso(text("channels.no_download", name=nombre))
        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
        return None

    descargado = _esperar_archivo_descargado(carpeta_temp, timeout=60)
    if descargado is None:
        imprimir_aviso(text("channels.download_timeout", name=nombre))
        return None

    prefijo_mat = re.sub(r"[^A-Za-z0-9]+", "_", materia).strip("_")[:20]
    nombre_destino = f"clase_{prefijo_mat}_{_limpiar_nombre_archivo(nombre)}"
    ruta_destino = carpeta_final / nombre_destino
    if ruta_destino.exists():
        ruta_destino.unlink()
    descargado.replace(ruta_destino)

    ruta_relativa = f"datos/descargas/{nombre_destino}"
    imprimir_ok(text("channels.saved", path=ruta_relativa))
    return {
        "ruta_local": ruta_relativa,
        "hash_contenido": _calcular_sha256(ruta_destino),
    }

def recolectar_y_descargar_materiales_clase(
    driver, store, materia, canal, carpeta, ejecucion_id=None
):
    if not _cambiar_a_contexto_sharepoint(driver):
        raise TeamsScraperError("teams.sharepoint_unavailable", text("teams.sharepoint_unavailable"))

    filas = driver.find_elements(
        By.CSS_SELECTOR, "div[role='row'][data-automationid^='row-']"
    )
    procesados = []

    for fila in filas:
        try:
            datos_fila = _leer_fila_sharepoint(fila)
        except StaleElementReferenceException:
            continue

        if not datos_fila:
            continue

        nombre = datos_fila["nombre"]
        if datos_fila["es_carpeta"]:
            imprimir_info(text("channels.subfolder", name=nombre))
            procesados.append({**datos_fila, "descargado_ok": False})
            continue

        previo = store.channel_file_downloaded(materia, canal, carpeta, nombre)
        if previo is not None:
            imprimir_info(text("channels.already", name=nombre))
            procesados.append({**datos_fila, "descargado_ok": True, **previo})
            continue

        resultado_desc = _descargar_fila_sharepoint(driver, fila, datos_fila, materia)
        registro = {
            **datos_fila,
            "materia": materia,
            "canal": canal,
            "carpeta": carpeta,
            "descargado_ok": bool(resultado_desc),
            "ruta_local": resultado_desc["ruta_local"] if resultado_desc else "",
            "hash_contenido": resultado_desc["hash_contenido"] if resultado_desc else "",
        }
        store.save_channel_file(registro, run_id=ejecucion_id)
        procesados.append(registro)

    driver.switch_to.default_content()
    return procesados

def _abrir_canales_ocultos(driver):
    driver.switch_to.default_content()
    if any(
        nodo.is_displayed()
        for nodo in driver.find_elements(By.CSS_SELECTOR, "[data-sid^='channel-hidden-']")
    ):
        return
    for nodo in driver.find_elements(
        By.XPATH, "//span[normalize-space()='Hidden channels']"
    ):
        if nodo.is_displayed():
            _clic_seguro(driver, nodo)
            time.sleep(0.8)
            return

def leer_canales_en_pantalla(driver, materia):
    _abrir_canales_ocultos(driver)
    vistos = {}
    for item in driver.find_elements(By.CSS_SELECTOR, "div[data-tid='channel-list-item']"):
        try:
            id_canal = (item.get_attribute("data-sid") or "").strip()
            nombres = item.find_elements(
                By.CSS_SELECTOR, "span[data-tid^='channel-list-item-text-']"
            )
            nombre = nombres[0].text.strip() if nombres else ""
        except StaleElementReferenceException:
            continue
        if not id_canal or not nombre or id_canal in vistos:
            continue
        vistos[id_canal] = {
            "materia": materia,
            "nombre": nombre,
            "oculto": id_canal.startswith("channel-hidden-"),
            "id_canal": id_canal,
        }
    return list(vistos.values())

def abrir_canal(driver, espera, nombre):
    driver.switch_to.default_content()
    titulos = driver.find_elements(By.CSS_SELECTOR, "h2[data-tid='channelTitle-text']")
    if titulos and titulos[0].text.strip() == nombre:
        return nombre

    objetivo = None
    for item in driver.find_elements(By.CSS_SELECTOR, "a[role='treeitem']"):
        try:
            textos = item.find_elements(
                By.CSS_SELECTOR, "span[data-tid^='channel-list-item-text-']"
            )
            if textos and textos[0].text.strip() == nombre:
                objetivo = item
                break
        except StaleElementReferenceException:
            continue
    if objetivo is None:
        raise TeamsScraperError("teams.channel_missing", text("teams.channel_missing", name=nombre))

    imprimir_paso(text("channels.open_channel", name=nombre))
    _clic_seguro(driver, objetivo)
    espera.until(
        lambda d: any(
            (nodo.text or "").strip() == nombre
            for nodo in d.find_elements(By.CSS_SELECTOR, "h2[data-tid='channelTitle-text']")
        ),
        message=f"No cargó el canal '{nombre}'.",
    )
    return nombre

def registrar_canales_equipo(driver, materia, store, ejecucion_id=None, canales=None):
    if canales is None:
        canales = leer_canales_en_pantalla(driver, materia)
    imprimir_ok(text("channels.channel_count", name=materia, count=len(canales)))
    nuevos = 0
    for canal in canales:
        marca = text("tag.hidden") if canal["oculto"] else text("tag.visible")
        color = DIM if canal["oculto"] else VERDE
        print(f"  {color}[{marca}]{RESET} {canal['nombre']}")
        if store.save_team_channel(canal, run_id=ejecucion_id):
            nuevos += 1
    imprimir_info(text("channels.channel_new", count=nuevos))
    return len(canales)

def _entrar_assignments_de_materia(driver, espera):
    driver.switch_to.default_content()
    boton = None
    for item in driver.find_elements(By.CSS_SELECTOR, "a[role='treeitem']"):
        try:
            if label_match(item.text, "assignments"):
                boton = item
                break
        except StaleElementReferenceException:
            continue
    if boton is None:
        raise TeamsScraperError("teams.read_failed", text("teams.no_assignments_tree"))

    imprimir_paso(text("channels.assignments"))
    _clic_seguro(driver, boton)

    def listo(navegador):
        navegador.switch_to.default_content()
        if navegador.find_elements(By.ID, "tab-Upcoming"):
            return True
        marcos = navegador.find_elements(By.CSS_SELECTOR, css_title("assignments"))
        if not marcos:
            return False
        navegador.switch_to.frame(marcos[0])
        return bool(navegador.find_elements(By.ID, "tab-Upcoming"))

    espera.until(
        listo,
        message="No aparecieron las pestañas Upcoming, Past due y Completed.",
    )

def _abrir_pestana_clase(driver, nombre):
    from .lists import seleccionar_categoria

    seleccionar_categoria(WebDriverWait(driver, 20), nombre)

def _estado_lista_clase(driver):
    if driver.find_elements(
        By.CSS_SELECTOR, "span[data-test='assignment-card-title-class-view']"
    ):
        return "tarjetas"
    for aviso in driver.find_elements(By.CSS_SELECTOR, "h2[aria-live='polite']"):
        texto = aviso.text.strip()
        if aviso.is_displayed() and texto:
            return texto
    return ""

def _bajar_tarjeta(driver, elemento):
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
        elemento,
    )

def _datos_tarjeta_clase(titulo_el, materia, docente):
    tarjeta = titulo_el.find_element(
        By.XPATH, "./ancestor::div[@data-test='assignment-card']"
    )
    id_en_html = (tarjeta.get_attribute("id") or "").strip()
    if not id_en_html:
        columna = tarjeta.find_element(By.CSS_SELECTOR, "[id^='AssignmentCard-Col3-']")
        id_en_html = (columna.get_attribute("id") or "").replace(
            "AssignmentCard-Col3-", "", 1
        )

    fecha, etiqueta = leer_fecha_y_etiqueta(tarjeta)
    puntos = ""
    for area in tarjeta.find_elements(By.CSS_SELECTOR, "[data-testid='action-contentArea1']"):
        texto = area.text.strip()
        bajado = texto.lower()
        if "point" in bajado or "punto" in bajado:
            puntos = texto
            break

    estado = ""
    for chip in tarjeta.find_elements(
        By.CSS_SELECTOR,
        css_aria("turned_in") + ", " + css_aria("not_turned_in"),
    ):
        estado = (chip.get_attribute("aria-label") or "").strip()
        if estado:
            break

    return {
        "id_en_html": id_en_html,
        "titulo": titulo_el.text.strip(),
        "materia": materia,
        "docente": docente,
        "grupo_fecha": leer_grupo_fecha(tarjeta),
        "fecha": fecha,
        "etiqueta": etiqueta,
        "puntos": puntos,
        "estado_lista": estado,
    }

def _recolectar_tarjetas_clase(driver, materia, docente):
    por_id = {}
    orden = []
    intentos_sin_nuevas = 0
    for _ in range(40):
        titulos = driver.find_elements(
            By.CSS_SELECTOR, "span[data-test='assignment-card-title-class-view']"
        )
        if not titulos:
            break
        nuevas = 0
        ultimo = None
        for titulo in titulos:
            try:
                datos = _datos_tarjeta_clase(titulo, materia, docente)
                ultimo = titulo
            except StaleElementReferenceException:
                continue
            if not datos["id_en_html"] or datos["id_en_html"] in por_id:
                continue
            por_id[datos["id_en_html"]] = datos
            orden.append(datos["id_en_html"])
            nuevas += 1
        if nuevas:
            intentos_sin_nuevas = 0
        else:
            intentos_sin_nuevas += 1
            if intentos_sin_nuevas >= 3:
                break
        if ultimo is None:
            break
        try:
            _bajar_tarjeta(driver, ultimo)
        except StaleElementReferenceException:
            pass
        time.sleep(0.6)
    return [por_id[clave] for clave in orden]

def revisar_assignments_materia(
    driver, espera, materia, materias_config, store, ejecucion_id=None
):
    _entrar_assignments_de_materia(driver, espera)
    docente = docente_de(materia, materias_config)
    total = 0
    for pestana in ("Upcoming", "Past due", "Completed"):
        imprimir_paso(text("channels.assignments_tab", tab=pestana))
        _abrir_pestana_clase(driver, pestana)
        fin = time.monotonic() + 20
        estado = ""
        while time.monotonic() < fin:
            estado = _estado_lista_clase(driver)
            if estado:
                break
            time.sleep(0.3)
        if not estado:
            raise TimeoutException(
                f"La pestaña {pestana} no mostró tarjetas ni el aviso de lista vacía."
            )
        if estado != "tarjetas":
            imprimir_info(text("channels.tab_empty", tab=pestana, text=estado))
            continue

        tarjetas = _recolectar_tarjetas_clase(driver, materia, docente)
        imprimir_ok(text("channels.tab_cards", tab=pestana, count=len(tarjetas)))
        for tarjeta in tarjetas:
            previa = store.task_snapshot(tarjeta["id_en_html"])
            if previa is None:
                marca = f"{VERDE}{text('tag.new')}{RESET}"
            else:
                fecha_ant = (previa["fecha_entrega_texto"] or "").strip()
                estado_ant = (previa["estado_lista"] or "").strip()
                fecha_nueva = (tarjeta.get("fecha") or "").strip()
                estado_nuevo = (tarjeta.get("estado_lista") or "").strip()
                cambio = (fecha_nueva and fecha_ant and fecha_nueva != fecha_ant) or (
                    estado_nuevo and estado_ant and estado_nuevo != estado_ant
                )
                marca = f"{AMARILLO}{text('tag.changed')}{RESET}" if cambio else f"{DIM}{text('tag.stored')}{RESET}"
            print(
                f"  {marca} {CIAN}{tarjeta['titulo']}{RESET} "
                f"{DIM}{tarjeta['id_en_html']}{RESET}"
            )
            store.save_task(tarjeta, tab=pestana, run_id=ejecucion_id)
            total += 1

    driver.switch_to.default_content()
    return total

def _leer_fila_grade(fila):
    celdas = fila.find_elements(By.CSS_SELECTOR, "td")
    if len(celdas) < 5:
        return None
    id_en_html = (fila.get_attribute("data-assignment-id") or "").strip()
    if not id_en_html:
        return None

    titulo = " ".join(celdas[1].text.split())
    for marca in LABELS["inactive"]:
        if titulo.startswith(marca):
            titulo = titulo[len(marca):].strip()
            break

    estado = " ".join(celdas[2].text.split())
    calificacion = " ".join(celdas[4].text.split())
    notas = celdas[4].find_elements(By.CSS_SELECTOR, "[role='note']")
    if notas:
        aviso = (notas[0].get_attribute("aria-label") or "").strip()
        if aviso and aviso not in calificacion:
            calificacion = f"{aviso} {calificacion}".strip()

    return {
        "id_en_html": id_en_html,
        "titulo": titulo,
        "fecha": celdas[0].text.strip(),
        "estado": estado,
        "calificacion": calificacion,
        "tiene_comentario": bool(
            fila.find_elements(By.CSS_SELECTOR, css_aria_prefix("toggle_feedback"))
        ),
    }

def _recolectar_filas_grades(driver):
    por_id = {}
    orden = []
    sin_nuevas = 0
    for _ in range(40):
        antes = len(por_id)
        for fila in driver.find_elements(By.CSS_SELECTOR, "tr[data-test='assignment-row']"):
            try:
                datos = _leer_fila_grade(fila)
            except StaleElementReferenceException:
                continue
            if not datos or datos["id_en_html"] in por_id:
                continue
            por_id[datos["id_en_html"]] = datos
            orden.append(datos["id_en_html"])
        filas = driver.find_elements(By.CSS_SELECTOR, "tr[data-test='assignment-row']")
        if filas:
            try:
                _bajar_tarjeta(driver, filas[-1])
            except StaleElementReferenceException:
                pass
        time.sleep(0.6)
        sigue_cargando = any(
            nodo.is_displayed()
            for nodo in driver.find_elements(
                By.CSS_SELECTOR, "tr[data-test='loading-placeholder-row']"
            )
        )
        if len(por_id) == antes and not sigue_cargando:
            sin_nuevas += 1
            if sin_nuevas >= 2:
                break
        else:
            sin_nuevas = 0
    return [por_id[clave] for clave in orden]

def _comentario_de_fila(driver, fila):
    botones = fila.find_elements(By.CSS_SELECTOR, css_aria_prefix("toggle_feedback"))
    if not botones:
        return ""
    if botones[0].get_attribute("aria-expanded") != "true":
        _clic_seguro(driver, botones[0])
        WebDriverWait(driver, 8).until(
            lambda d: botones[0].get_attribute("aria-expanded") == "true"
        )
    texto = ""
    for celda in driver.find_elements(By.CSS_SELECTOR, "td[colspan='3']"):
        if celda.is_displayed() and celda.text.strip():
            texto = celda.text.strip()
    if botones[0].get_attribute("aria-expanded") == "true":
        _clic_seguro(driver, botones[0])
    return texto

def revisar_grades_materia(
    driver, espera, materia, materias_config, store, ejecucion_id=None
):
    driver.switch_to.default_content()
    boton = None
    for item in driver.find_elements(By.CSS_SELECTOR, "a[role='treeitem']"):
        try:
            if label_match(item.text, "grades"):
                boton = item
                break
        except StaleElementReferenceException:
            continue
    if boton is None:
        raise TeamsScraperError("teams.read_failed", text("teams.no_grades_tree"))

    imprimir_paso(text("channels.grades"))
    _clic_seguro(driver, boton)

    def tabla_lista(navegador):
        navegador.switch_to.default_content()
        if navegador.find_elements(By.CSS_SELECTOR, "tr[data-test='assignment-row']"):
            return True
        for marco in navegador.find_elements(By.TAG_NAME, "iframe"):
            try:
                navegador.switch_to.default_content()
                navegador.switch_to.frame(marco)
                if navegador.find_elements(By.CSS_SELECTOR, "tr[data-test='assignment-row']"):
                    return True
            except StaleElementReferenceException:
                continue
        navegador.switch_to.default_content()
        return False

    espera.until(tabla_lista, message="No apareció la tabla de Grades.")
    docente = docente_de(materia, materias_config)
    filas = _recolectar_filas_grades(driver)
    imprimir_ok(text("channels.grades_count", count=len(filas)))

    for datos in filas:
        datos["materia"] = materia
        datos["docente"] = docente
        if datos["tiene_comentario"]:
            fila = None
            for candidata in driver.find_elements(By.CSS_SELECTOR, "tr[data-test='assignment-row']"):
                if candidata.get_attribute("data-assignment-id") == datos["id_en_html"]:
                    fila = candidata
                    break
            if fila is not None:
                try:
                    datos["comentario"] = _comentario_de_fila(driver, fila)
                except (StaleElementReferenceException, TimeoutException):
                    datos["comentario"] = ""
                    imprimir_aviso(text("channels.comment_failed", title=datos["titulo"]))
        else:
            datos["comentario"] = ""

        marca_bd = store.save_grade(datos, run_id=ejecucion_id)
        if marca_bd == "nueva":
            marca = f"{VERDE}{text('tag.new')}{RESET}"
        elif marca_bd == "cambio":
            marca = f"{AMARILLO}{text('tag.changed')}{RESET}"
        else:
            marca = f"{DIM}{text('tag.stored')}{RESET}"
        extra = f" | {datos['comentario']}" if datos["comentario"] else ""
        print(
            f"  {marca} {CIAN}{datos['titulo']}{RESET} "
            f"{DIM}{datos['estado']} | {datos['calificacion']}{extra}{RESET}"
        )

    driver.switch_to.default_content()
    return len(filas)
