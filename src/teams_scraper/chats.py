from .i18n import text
import base64
import time

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .checks import detener_si_pide_inicio
from .console import DIM, NEGRITA, RESET, imprimir_error, imprimir_info, imprimir_ok, imprimir_paso
from .errors import TeamsScraperError
from .ui_labels import LABELS, css_aria, label_match
from .downloads import (
    _esperar_archivo_descargado,
    _limpiar_nombre_archivo,
    _limpiar_temporales_previos,
    carpeta_descargas,
    carpeta_temporal_descargas,
)
from .subjects import corregir_enie

SELECTOR_MENSAJE = "[data-tid='chat-pane-message']"
SELECTOR_FILA = "div[role='treeitem'][data-item-type='chat']"
SELECTOR_TITULO = "span[id^='title-chat-list-item_']"

def _pulsar_boton_chat(driver, espera):
    driver.switch_to.default_content()
    for _ in range(3):
        try:
            boton = espera.until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, css_aria("chat", "button")))
            )
            if boton.get_attribute("aria-pressed") != "true":
                boton.click()
            return
        except StaleElementReferenceException:
            imprimir_info(text("chats.redraw"))
        except TimeoutException:
            detener_si_pide_inicio(driver)
            imprimir_error(text("chats.missing"))
            raise
    raise TeamsScraperError("teams.chat_unavailable", text("teams.chat_unavailable"))

def _titulo_de_fila(fila):
    titulos = fila.find_elements(By.CSS_SELECTOR, SELECTOR_TITULO)
    if not titulos:
        return ""
    return " ".join(titulos[0].text.split())

def _fila_de(driver, buscado, materias=None):
    # Teams shows a broken ñ in the visible title. Compare the repaired text.
    buscado_lower = buscado.casefold()
    for fila in driver.find_elements(By.CSS_SELECTOR, SELECTOR_FILA):
        titulo = corregir_enie(_titulo_de_fila(fila), materias)
        if titulo and buscado_lower in titulo.casefold():
            return fila, titulo
    return None, ""

def _fila_seleccionada(fila):
    if fila.get_attribute("tabindex") == "0":
        return True
    marcas = fila.get_attribute("data-tabster") or ""
    return "LeftRailSelectedItem" in marcas

def _ya_esta_abierta(driver, buscado, materias):
    buscado_lower = buscado.casefold()
    for nodo in driver.find_elements(By.CSS_SELECTOR, "[data-tid='message-author-name']"):
        autor = corregir_enie(_nombre(nodo.text), materias)
        if autor and buscado_lower in autor.casefold():
            return True
    return False

def _es_espacio_propio(driver):
    for nodo in driver.find_elements(By.CSS_SELECTOR, "h2"):
        if label_match(nodo.text, "your_space"):
            return True
    return False

def _ids_de_mensajes(driver):
    ids = set()
    for cuerpo in driver.find_elements(By.CSS_SELECTOR, SELECTOR_MENSAJE):
        mid = (cuerpo.get_attribute("data-mid") or "").strip()
        if mid:
            ids.add(mid)
    return ids

def _abrir_conversacion(driver, espera, buscado, materias):
    try:
        espera.until(EC.visibility_of_element_located((By.CSS_SELECTOR, SELECTOR_FILA)))
    except TimeoutException as error:
        raise TeamsScraperError("teams.chat_unavailable", text("teams.chat_list_missing"), error)

    fila, titulo = _fila_de(driver, buscado, materias)
    if fila is None:
        vistos = [
            corregir_enie(_titulo_de_fila(item), materias)
            for item in driver.find_elements(By.CSS_SELECTOR, SELECTOR_FILA)
        ]
        vistos = [nombre for nombre in vistos if nombre]
        lista = ", ".join(vistos) if vistos else "(ninguno)"
        raise TeamsScraperError("chats.not_allowed", text("teams.chat_not_visible", name=buscado, seen=lista))

    if _fila_seleccionada(fila) or _ya_esta_abierta(driver, buscado, materias):
        imprimir_info(text("chats.already_open", name=corregir_enie(titulo, materias)))
        return

    ids_anteriores = _ids_de_mensajes(driver)
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", fila)
    fila.click()
    imprimir_paso(text("chats.opening", name=corregir_enie(titulo, materias)))

    def quedo_seleccionada(navegador):
        encontrada, titulo_actual = _fila_de(navegador, buscado, materias)
        if encontrada is None or not _fila_seleccionada(encontrada):
            return False
        return titulo_actual

    try:
        espera.until(quedo_seleccionada)
    except TimeoutException as error:
        raise TeamsScraperError("teams.chat_unavailable", text("teams.chat_not_selected", name=buscado), error)

    def llegaron_mensajes(navegador):
        if _es_espacio_propio(navegador):
            return True
        actuales = _ids_de_mensajes(navegador)
        return bool(actuales) and any(mid not in ids_anteriores for mid in actuales)

    try:
        espera.until(llegaron_mensajes)
    except TimeoutException as error:
        raise TeamsScraperError(
            "teams.chat_unavailable",
            text("teams.chat_not_changed", name=titulo),
            error,
        )

    if _es_espacio_propio(driver):
        imprimir_info(text("chats.empty"))
        return

def _esperar_lista_quieta(driver):
    if _es_espacio_propio(driver):
        return
    anterior = -1
    iguales = 0
    limite = time.monotonic() + 12
    while time.monotonic() < limite:
        actual = len(_ids_de_mensajes(driver))
        if actual > 0 and actual == anterior:
            iguales += 1
            if iguales >= 3:
                return
        else:
            iguales = 0
        anterior = actual
        time.sleep(0.4)

def listar_nombres_de_chats(driver, espera):
    """Scroll the chat rail and return every visible conversation title."""
    _pulsar_boton_chat(driver, espera)
    try:
        espera.until(EC.visibility_of_element_located((By.CSS_SELECTOR, SELECTOR_FILA)))
    except TimeoutException as error:
        raise TeamsScraperError("teams.chat_list_missing", text("teams.chat_list_missing"), error)

    nombres = []
    vistos = set()
    quietos = 0
    for _ in range(60):
        filas = driver.find_elements(By.CSS_SELECTOR, SELECTOR_FILA)
        nuevos = 0
        ultima = None
        for fila in filas:
            try:
                titulo = corregir_enie(_titulo_de_fila(fila), None)
            except StaleElementReferenceException:
                continue
            ultima = fila
            clave = titulo.casefold()
            if titulo and clave not in vistos:
                vistos.add(clave)
                nombres.append(titulo)
                nuevos += 1
        if nuevos:
            quietos = 0
        else:
            quietos += 1
            if quietos >= 3:
                break
        if ultima is None or not _bajar_lista(driver, ultima):
            quietos += 1
            if quietos >= 2:
                break
        time.sleep(0.35)
    if not nombres:
        raise TeamsScraperError("teams.chat_list_empty", text("teams.chat_list_empty"))
    return nombres


def _bajar_lista(driver, fila):
    try:
        return driver.execute_script(
            """
            const el = arguments[0];
            let nodo = el.parentElement;
            let movio = false;
            function bajar(caja) {
                if (!caja || caja.scrollHeight <= caja.clientHeight + 10) return false;
                if (caja.scrollTop + caja.clientHeight >= caja.scrollHeight - 5) return false;
                const antes = caja.scrollTop;
                caja.scrollTop = Math.min(caja.scrollHeight, caja.scrollTop + 400);
                return caja.scrollTop !== antes;
            }
            while (nodo && nodo !== document.body) {
                if (bajar(nodo)) movio = true;
                nodo = nodo.parentElement;
            }
            return movio;
            """,
            fila,
        )
    except StaleElementReferenceException:
        return False

def _recolectar_nombres(driver, materias):
    nombres = []
    vistos = set()
    sin_nuevos = 0
    for _ in range(40):
        filas = driver.find_elements(By.CSS_SELECTOR, SELECTOR_FILA)
        nuevos = 0
        ultima = filas[-1] if filas else None
        for fila in filas:
            try:
                titulo = corregir_enie(_titulo_de_fila(fila), materias)
            except StaleElementReferenceException:
                continue
            clave = titulo.casefold()
            if not titulo or clave in vistos:
                continue
            vistos.add(clave)
            nombres.append(titulo)
            nuevos += 1
        if nuevos:
            sin_nuevos = 0
        else:
            sin_nuevos += 1
            if sin_nuevos >= 3:
                break
        if ultima is None:
            break
        movio = _bajar_lista(driver, ultima)
        time.sleep(0.4)
        if not movio and sin_nuevos >= 1:
            break
    return nombres

def recorrer_todos(driver, espera, materias):
    _pulsar_boton_chat(driver, espera)
    espera.until(EC.visibility_of_element_located((By.CSS_SELECTOR, SELECTOR_FILA)))
    nombres = _recolectar_nombres(driver, materias)
    if not nombres:
        raise TeamsScraperError("teams.chat_unavailable", text("teams.chat_list_empty"))
    imprimir_ok(text("chats.list_count", count=len(nombres)))
    for nombre in nombres:
        print(f"  - {nombre}")

    acumulado = []
    for nombre in nombres:
        imprimir_paso(text("chats.named", name=nombre))
        abrir_chat(driver, espera, nombre, materias)
        mensajes = leer_mensajes_visibles(driver, materias)
        imprimir_mensajes(mensajes)
        acumulado.extend(mensajes)
    return acumulado

def abrir_chat(driver, espera, con="", materias=None):
    _pulsar_boton_chat(driver, espera)
    if con:
        _abrir_conversacion(driver, espera, con, materias)
    else:
        try:
            espera.until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, SELECTOR_MENSAJE))
            )
        except TimeoutException as error:
            raise TeamsScraperError(
                "teams.chat_unavailable",
                text("teams.chat_no_message"),
                error,
            )
    _esperar_lista_quieta(driver)

def _texto_sin_cita(bloque):
    texto = bloque.text.strip()
    tarjetas = bloque.find_elements(By.CSS_SELECTOR, "[data-message-object='quoted-reply']")
    if not tarjetas:
        return texto
    tarjeta = tarjetas[0].text.strip()
    if tarjeta and tarjeta in texto:
        return texto.replace(tarjeta, "", 1).strip()
    return texto

def _nombre(texto):
    limpio = (texto or "").strip()
    if len(limpio) >= 2 and limpio[0] == '"' and limpio[-1] == '"':
        return limpio[1:-1]
    return limpio

def _datos_de_mensaje(cuerpo, materias):
    mid = (cuerpo.get_attribute("data-mid") or "").strip()
    if not mid:
        return None

    contenedor = cuerpo.find_element(
        By.XPATH,
        "./ancestor::div[contains(@class,'fui-ChatMyMessage') or contains(@class,'fui-ChatMessage')][1]",
    )
    clase = contenedor.get_attribute("class") or ""
    es_mio = "fui-ChatMyMessage" in clase

    autores = contenedor.find_elements(By.CSS_SELECTOR, "[data-tid='message-author-name']")
    autor = corregir_enie(_nombre(autores[0].text) if autores else "", materias)

    tiempos = contenedor.find_elements(By.CSS_SELECTOR, "time")
    enviado_en = ""
    enviado_en_texto = ""
    if tiempos:
        enviado_en = (tiempos[0].get_attribute("datetime") or "").strip()
        enviado_en_texto = (tiempos[0].text or "").strip()

    bloques = cuerpo.find_elements(By.CSS_SELECTOR, "[data-message-content]")
    texto = _texto_sin_cita(bloques[0]) if bloques else ""

    citas = cuerpo.find_elements(By.CSS_SELECTOR, "[data-tid='quoted-reply-preview-content']")
    cita = citas[0].text.strip() if citas else ""

    archivos = []
    for titulo in cuerpo.find_elements(By.CSS_SELECTOR, "[data-testid='content-card-custom-title']"):
        nombre = titulo.text.strip()
        if nombre:
            archivos.append(nombre)
    for imagen in cuerpo.find_elements(By.CSS_SELECTOR, "[data-message-object='inline-image'] img"):
        nombre = (imagen.get_attribute("alt") or "").strip() or "imagen"
        archivos.append(nombre)

    editados = contenedor.find_elements(By.CSS_SELECTOR, "[id^='edited-']")
    editado = editados[0].text.strip() if editados else ""

    return {
        "id_mensaje": mid,
        "es_mio": es_mio,
        "autor": autor,
        "enviado_en": enviado_en,
        "enviado_en_texto": enviado_en_texto,
        "texto": texto,
        "cita": cita,
        "archivos": archivos,
        "editado": editado,
    }

def _subir_chat(driver, elemento):
    try:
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
                caja.scrollTop = Math.max(0, caja.scrollTop - 700);
                return caja.scrollTop !== antes;
            }
            while (nodo && nodo !== document.body) {
                if (subir(nodo)) movio = true;
                nodo = nodo.parentElement;
            }
            return movio;
            """,
            elemento,
        )
    except StaleElementReferenceException:
        return False

def leer_mensajes_visibles(driver, materias=None):
    por_id = {}
    sin_nuevos = 0
    for _ in range(80):
        primero = None
        nuevos = 0
        actuales = []
        for cuerpo in driver.find_elements(By.CSS_SELECTOR, SELECTOR_MENSAJE):
            try:
                if primero is None:
                    primero = cuerpo
                datos = _datos_de_mensaje(cuerpo, materias)
            except StaleElementReferenceException:
                continue
            if not datos:
                continue
            actuales.append(datos)
            if datos["id_mensaje"] not in por_id:
                por_id[datos["id_mensaje"]] = datos
                nuevos += 1
        if nuevos:
            sin_nuevos = 0
            imprimir_info(text("chats.scrolled", count=len(por_id)))
            descargar_archivos_visibles(driver, actuales)
        else:
            sin_nuevos += 1
            if sin_nuevos >= 3:
                break
        if primero is None:
            break
        movio = _subir_chat(driver, primero)
        time.sleep(0.8)
        if not movio and sin_nuevos >= 1:
            break

    mensajes = list(por_id.values())
    mensajes.sort(key=lambda mensaje: mensaje.get("enviado_en") or "")
    return mensajes

def imprimir_mensajes(mensajes):
    archivos = sum(len(mensaje["archivos"]) for mensaje in mensajes)
    imprimir_ok(text("chats.read", count=len(mensajes), files=archivos))
    for indice, mensaje in enumerate(mensajes, start=1):
        quien = text("tag.mine") if mensaje["es_mio"] else text("tag.other")
        print(
            f"  {NEGRITA}[{indice}]{RESET} {mensaje['autor']} "
            f"{DIM}({quien}) {mensaje['enviado_en_texto']} {mensaje['enviado_en']}{RESET}"
        )
        print(f"    {DIM}{text('field.id')}:{RESET} {mensaje['id_mensaje']}")
        if mensaje["editado"]:
            print(f"    {DIM}{text('field.edited')}:{RESET} {mensaje['editado']}")
        if mensaje["cita"]:
            print(f"    {DIM}{text('field.quote')}:{RESET} {mensaje['cita']}")
        if mensaje["texto"]:
            print(f"    {DIM}{text('field.text')}:{RESET} {mensaje['texto']}")
        for nombre in mensaje["archivos"]:
            print(f"    {DIM}{text('field.file')}:{RESET} {nombre}")

def _titulo_en_mensaje(driver, mid, nombre):
    for cuerpo in driver.find_elements(
        By.CSS_SELECTOR, f"[data-tid='chat-pane-message'][data-mid='{mid}']"
    ):
        for titulo in cuerpo.find_elements(By.CSS_SELECTOR, "[data-testid='content-card-custom-title']"):
            if titulo.text.strip() == nombre:
                return titulo
    return None

def _descargar_tarjeta(driver, mid, nombre):
    nombre_destino = f"{mid}_{_limpiar_nombre_archivo(nombre)}"
    carpeta_final = carpeta_descargas()
    ruta_destino = carpeta_final / nombre_destino
    if ruta_destino.is_file():
        imprimir_info(text("chats.file_exists", name=nombre_destino))
        return

    titulo_el = _titulo_en_mensaje(driver, mid, nombre)
    if titulo_el is None:
        return

    condiciones = " or ".join(
        f"@aria-label='{label}'" for label in LABELS["more_actions"]
    )
    boton = titulo_el.find_element(
        By.XPATH,
        "./ancestor::*[@data-testid='content-card-renderer'][1]"
        f"//button[{condiciones}]",
    )
    _limpiar_temporales_previos(carpeta_temporal_descargas())
    imprimir_paso(text("chats.download_file", name=nombre))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", boton)
    driver.set_script_timeout(5)
    pulso = driver.execute_async_script(
        """
        const boton = arguments[0];
        const etiquetas = arguments[1];
        const listo = arguments[arguments.length - 1];
        boton.click();
        const limite = Date.now() + 2000;
        const mirar = () => {
            const items = document.querySelectorAll("div[role='menuitem'], button[role='menuitem']");
            for (const item of items) {
                const nombre = (item.getAttribute('aria-label') || item.textContent || '').trim().toLowerCase();
                if (etiquetas.some(etiqueta => nombre === etiqueta || nombre.includes(etiqueta))) {
                    item.click();
                    listo(true);
                    return;
                }
            }
            if (Date.now() > limite) {
                listo(false);
                return;
            }
            requestAnimationFrame(mirar);
        };
        mirar();
        """,
        boton,
        [label.casefold() for label in LABELS["download"]],
    )
    if not pulso:
        raise TeamsScraperError("teams.read_failed", text("teams.download_menu_closed", name=nombre))

    descargado = _esperar_archivo_descargado(carpeta_temporal_descargas(), timeout=60)
    if descargado is None:
        raise TeamsScraperError("teams.read_failed", text("files.timeout", name=nombre))

    carpeta_final.mkdir(parents=True, exist_ok=True)
    descargado.replace(ruta_destino)
    imprimir_ok(text("chats.downloaded", name=nombre_destino))

def _extension_imagen(tipo):
    tipo = (tipo or "").lower()
    if "png" in tipo:
        return "png"
    if "jpeg" in tipo or "jpg" in tipo:
        return "jpg"
    if "gif" in tipo:
        return "gif"
    if "webp" in tipo:
        return "webp"
    return "img"

def _ruta_imagen_guardada(mid, nombre):
    base = f"{mid}_{_limpiar_nombre_archivo(nombre)}."
    carpeta = carpeta_descargas()
    if not carpeta.is_dir():
        return None
    for ruta in carpeta.iterdir():
        if ruta.is_file() and ruta.name.startswith(base):
            return ruta
    return None

def _imagen_del_mensaje(driver, mid, nombre):
    for cuerpo in driver.find_elements(
        By.CSS_SELECTOR, f"[data-tid='chat-pane-message'][data-mid='{mid}']"
    ):
        for img in cuerpo.find_elements(By.CSS_SELECTOR, "[data-message-object='inline-image'] img"):
            alt = (img.get_attribute("alt") or "").strip() or "imagen"
            if alt == nombre:
                return img
    return None

def _descargar_imagen(driver, mid, nombre):
    guardada = _ruta_imagen_guardada(mid, nombre)
    if guardada is not None:
        imprimir_info(text("chats.image_exists", name=guardada.name))
        return

    img = _imagen_del_mensaje(driver, mid, nombre)
    if img is None:
        return

    imprimir_paso(text("chats.download_image", name=nombre))
    driver.set_script_timeout(30)
    resultado = driver.execute_async_script(
        """
        const img = arguments[0];
        const listo = arguments[arguments.length - 1];
        const url = img.getAttribute("data-gallery-src") || img.getAttribute("data-orig-src");
        if (!url) {
            listo({error: "sin direccion"});
            return;
        }
        fetch(url, {credentials: "include"}).then(async (respuesta) => {
            if (!respuesta.ok) {
                listo({error: String(respuesta.status)});
                return;
            }
            const blob = await respuesta.blob();
            const lector = new FileReader();
            lector.onload = () => listo({tipo: blob.type || "", datos: lector.result});
            lector.onerror = () => listo({error: "lectura"});
            lector.readAsDataURL(blob);
        }).catch(() => listo({error: "red"}));
        """,
        img,
    )
    if not resultado or resultado.get("error"):
        detalle = (resultado or {}).get("error") or "sin respuesta"
        raise TeamsScraperError("teams.read_failed", text("teams.image_failed", name=nombre, detail=detalle))

    datos = resultado.get("datos") or ""
    if "," not in datos:
        raise TeamsScraperError("teams.read_failed", text("teams.image_failed", name=nombre, detail=""))
    crudo = base64.b64decode(datos.split(",", 1)[1])
    extension = _extension_imagen(resultado.get("tipo") or "")
    nombre_destino = f"{mid}_{_limpiar_nombre_archivo(nombre)}.{extension}"
    carpeta_final = carpeta_descargas()
    carpeta_final.mkdir(parents=True, exist_ok=True)
    (carpeta_final / nombre_destino).write_bytes(crudo)
    imprimir_ok(text("chats.downloaded", name=nombre_destino))

def descargar_archivos_visibles(driver, mensajes):
    for mensaje in mensajes:
        mid = mensaje["id_mensaje"]
        for nombre in mensaje["archivos"]:
            if _ruta_imagen_guardada(mid, nombre) is not None:
                continue
            tarjeta = carpeta_descargas() / f"{mid}_{_limpiar_nombre_archivo(nombre)}"
            if _titulo_en_mensaje(driver, mid, nombre) is not None or tarjeta.is_file():
                _descargar_tarjeta(driver, mid, nombre)
            elif _imagen_del_mensaje(driver, mid, nombre) is not None:
                _descargar_imagen(driver, mid, nombre)
