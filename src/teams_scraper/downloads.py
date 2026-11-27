from .paths import data_dir, workspace_root
from .i18n import text
import hashlib
import re
import time
from pathlib import Path

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .catalog import info_archivo_en_catalogo
from .console import imprimir_aviso, imprimir_info, imprimir_ok, imprimir_paso
from .ui_labels import contains_any, css_aria_contains

def carpeta_descargas():
    return data_dir() / "descargas"

def carpeta_temporal_descargas():
    carpeta = carpeta_descargas() / "_temporal"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta

def _limpiar_nombre_archivo(nombre):
    limpio = re.sub(r'[<>:"/\\|?*]+', "_", nombre).strip()
    return limpio or "archivo"

def _calcular_sha256(ruta):
    digest = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(65536), b""):
            digest.update(bloque)
    return digest.hexdigest()

def _limpiar_temporales_previos(carpeta_temp):
    for ruta in carpeta_temp.iterdir():
        if ruta.is_file():
            try:
                ruta.unlink()
            except OSError:
                pass

def _esperar_archivo_descargado(carpeta_temp, timeout=60):
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        archivos = [p for p in carpeta_temp.iterdir() if p.is_file()]
        en_progreso = [
            p for p in archivos
            if p.suffix.lower() in (".crdownload", ".tmp", ".part")
        ]
        terminados = [
            p for p in archivos
            if p.suffix.lower() not in (".crdownload", ".tmp", ".part")
        ]
        if terminados and not en_progreso:
            archivo = terminados[0]
            try:
                tamano_1 = archivo.stat().st_size
                if tamano_1 > 0:
                    time.sleep(0.4)
                    if archivo.exists() and archivo.stat().st_size == tamano_1:
                        return archivo
            except OSError:
                pass
        time.sleep(0.5)
    return None

def _estado_menu_adjunto(driver):
    candidatos = driver.find_elements(
        By.CSS_SELECTOR,
        "[data-test='attachment-options-item'], [role='menuitem']"
    )
    visibles = []
    for item in candidatos:
        try:
            if not item.is_displayed():
                continue
            visibles.append(item)
            titulo = (item.get_attribute("title") or "").strip().lower()
            texto = item.text.strip().lower()
            if contains_any(titulo, "download") or contains_any(texto, "download"):
                return ("download", item)
        except StaleElementReferenceException:
            continue
    if visibles:
        return ("sin_download", None)
    return False

def descargar_archivos_de_detalle(driver, archivos):
    if not archivos:
        return

    carpeta_temp = carpeta_temporal_descargas()
    carpeta_final = carpeta_descargas()
    carpeta_final.mkdir(parents=True, exist_ok=True)

    for archivo in archivos:
        id_recurso = archivo["id_recurso"]
        nombre = archivo["nombre"]

        previo = info_archivo_en_catalogo(id_recurso)
        if previo.get("descargado_ok") and previo.get("ruta_local"):
            ruta_previa = workspace_root() / previo["ruta_local"]
            if ruta_previa.is_file():
                archivo["descargado_ok"] = True
                archivo["ruta_local"] = previo["ruta_local"]
                archivo["hash_contenido"] = previo.get("hash_contenido")
                imprimir_info(text("files.already", name=nombre))
                continue

        if previo.get("no_descargable"):
            archivo["descargado_ok"] = False
            archivo["no_descargable"] = True
            imprimir_info(text("files.online", name=nombre))
            continue

        recurso_els = driver.find_elements(By.CSS_SELECTOR, f"div[id='resource-{id_recurso}']")
        if not recurso_els:
            imprimir_aviso(text("files.missing_box", name=nombre))
            continue

        recurso = recurso_els[0]
        botones_menu = recurso.find_elements(
            By.CSS_SELECTOR,
            "button[data-test='attachment-options-button'], "
            + css_aria_contains("more", "button")
            + ", button[title*='More'], button[title*='Más'], button[title*='Mas']"
        )
        if not botones_menu:
            archivo["descargado_ok"] = False
            archivo["no_descargable"] = True
            imprimir_info(text("files.no_menu", name=nombre))
            continue

        _limpiar_temporales_previos(carpeta_temp)
        imprimir_paso(text("files.downloading", name=nombre))

        try:
            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'});", botones_menu[0]
            )
            botones_menu[0].click()

            espera_menu = WebDriverWait(driver, 4)
            estado_menu, item_download = espera_menu.until(_estado_menu_adjunto)
            if estado_menu == "sin_download" or item_download is None:
                archivo["descargado_ok"] = False
                archivo["no_descargable"] = True
                imprimir_info(text("files.no_download_item", name=nombre))
                try:
                    botones_menu[0].send_keys(Keys.ESCAPE)
                except WebDriverException:
                    pass
                continue

            item_download.click()
        except TimeoutException:
            archivo["descargado_ok"] = False
            archivo["no_descargable"] = True
            imprimir_aviso(text("files.no_download_menu", name=nombre))
            try:
                botones_menu[0].send_keys(Keys.ESCAPE)
            except WebDriverException:
                pass
            continue

        descargado = _esperar_archivo_descargado(carpeta_temp, timeout=60)
        if descargado is None:
            imprimir_aviso(text("files.timeout", name=nombre))
            archivo["descargado_ok"] = False
            continue

        nombre_destino = f"{id_recurso}_{_limpiar_nombre_archivo(nombre)}"
        ruta_destino = carpeta_final / nombre_destino
        if ruta_destino.exists():
            ruta_destino.unlink()
        descargado.replace(ruta_destino)

        ruta_relativa = f"datos/descargas/{nombre_destino}"
        archivo["descargado_ok"] = True
        archivo["ruta_local"] = ruta_relativa
        archivo["hash_contenido"] = _calcular_sha256(ruta_destino)
        imprimir_ok(text("files.saved", path=ruta_relativa))
