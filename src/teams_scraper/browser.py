import os
import shutil
import time
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import (
    SessionNotCreatedException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.support import expected_conditions as EC

from .checks import detener_si_pide_inicio
from .config import load_config
from .errors import TeamsScraperError
from .i18n import text
from .paths import data_dir
from .ui_labels import css_aria, css_title, detect_ui

TEAMS_URL = "https://teams.cloud.microsoft"

PRESETS = (
    ("chrome", "Google Chrome", "chromium", (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    )),
    ("edge", "Microsoft Edge", "chromium", (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    )),
    ("brave", "Brave", "chromium", (
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    )),
    ("opera", "Opera", "chromium", (
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera\opera.exe"),
    )),
    ("firefox", "Firefox", "firefox", (
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
    )),
    ("librewolf", "LibreWolf", "firefox", (
        r"C:\Program Files\LibreWolf\librewolf.exe",
    )),
    ("zen", "Zen", "firefox", (
        r"C:\Program Files\Zen Browser\zen.exe",
    )),
)

def _engine_for(executable):
    name = Path(executable).name.casefold()
    if any(token in name for token in ("firefox", "librewolf", "zen")):
        return "firefox"
    return "chromium"

def navegadores_encontrados():
    found = []
    seen = set()
    portable = data_dir() / "librewolf" / "LibreWolf" / "librewolf.exe"
    candidates = list(PRESETS)
    if portable.is_file():
        candidates.append(("librewolf", "LibreWolf", "firefox", (str(portable),)))
    for browser_id, label, engine, paths in candidates:
        for raw in paths:
            path = Path(raw)
            if path.is_file() and str(path).casefold() not in seen:
                seen.add(str(path).casefold())
                found.append({
                    "id": browser_id,
                    "label": label,
                    "engine": engine,
                    "executable": path,
                })
                break
        else:
            which = shutil.which(browser_id)
            if which and which.casefold() not in seen:
                seen.add(which.casefold())
                found.append({
                    "id": browser_id,
                    "label": label,
                    "engine": engine,
                    "executable": Path(which),
                })
    return found

def obtener_config_navegador(navegador=None):
    config = load_config(required=False) or {}
    browser = dict(config.get("browser") or {})
    chosen = (navegador or browser.get("id") or "").strip()
    executable = browser.get("executable") or ""
    if chosen and Path(chosen).is_file():
        executable = chosen
        chosen = Path(chosen).stem.lower()
    elif chosen:
        for item in navegadores_encontrados():
            if item["id"] == chosen.lower() or item["label"].lower() == chosen.lower():
                executable = str(item["executable"])
                browser.setdefault("engine", item["engine"])
                break
    if not executable:
        if chosen:
            raise TeamsScraperError("browser.not_found", text("browser.not_found", path=chosen))
        raise TeamsScraperError("browser.not_found", text("browser.missing"))
    executable_path = Path(executable)
    if not executable_path.is_file():
        raise TeamsScraperError("browser.not_found", text("browser.not_found", path=str(executable_path)))
    engine = (browser.get("engine") or _engine_for(executable_path)).lower()
    profile = browser.get("profile") or "perfil"
    profile_path = Path(profile)
    if not profile_path.is_absolute():
        profile_path = data_dir() / profile_path
    return {
        "nombre": browser.get("label") or executable_path.stem,
        "id": chosen or browser.get("id") or executable_path.stem.lower(),
        "motor": "firefox" if engine == "firefox" else "chromium",
        "ejecutable": executable_path,
        "perfil": profile_path,
    }

def _preparar_ventana(driver):
    try:
        driver.maximize_window()
        return
    except WebDriverException:
        pass
    try:
        driver.set_window_rect(20, 20, 1400, 900)
    except WebDriverException as error:
        raise TeamsScraperError("browser.start_failed", text("browser.start_failed"), error) from error

def _abrir_motor_firefox(cfg, carpeta_temp):
    cfg["perfil"].mkdir(parents=True, exist_ok=True)
    for lock_name in ("parent.lock", "lock", ".parentlock"):
        candado = cfg["perfil"] / lock_name
        if not candado.exists():
            continue
        try:
            candado.unlink()
        except OSError as error:
            raise TeamsScraperError(
                "browser.profile_locked",
                text("browser.profile_locked", name=cfg["nombre"]),
                error,
            ) from error
    options = FirefoxOptions()
    options.binary_location = str(cfg["ejecutable"])
    options.add_argument("-profile")
    options.add_argument(str(cfg["perfil"]))
    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference("useAutomationExtension", False)
    options.set_preference("privacy.sanitize.sanitizeOnShutdown", False)
    options.set_preference("privacy.clearOnShutdown.cookies", False)
    options.set_preference("privacy.clearOnShutdown.offlineApps", False)
    options.set_preference("privacy.clearOnShutdown_v2.cookiesAndStorage", False)
    options.set_preference("network.cookie.lifetimePolicy", 0)
    options.set_preference("network.cookie.cookieBehavior", 0)
    options.set_preference("browser.download.folderList", 2)
    options.set_preference("browser.download.dir", str(carpeta_temp))
    options.set_preference("browser.download.useDownloadDir", True)
    options.set_preference("browser.download.always_ask_before_handling_new_types", False)
    options.set_preference("browser.download.manager.showWhenStarting", False)
    options.set_preference("pdfjs.disabled", True)
    options.set_preference(
        "browser.helperApps.neverAsk.saveToDisk",
        "application/pdf,application/octet-stream,application/zip,"
        "application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,"
        "application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,"
        "application/vnd.ms-powerpoint,application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )
    ruta_gecko = data_dir() / "drivers" / "geckodriver.exe"
    service = FirefoxService(executable_path=str(ruta_gecko)) if ruta_gecko.is_file() else FirefoxService()
    driver = webdriver.Firefox(service=service, options=options)
    _preparar_ventana(driver)
    return driver

def _abrir_motor_chromium(cfg, carpeta_temp, dejar_abierto=False):
    cfg["perfil"].mkdir(parents=True, exist_ok=True)
    options = ChromeOptions()
    options.binary_location = str(cfg["ejecutable"])
    if dejar_abierto:
        options.add_experimental_option("detach", True)
    options.add_argument(f"--user-data-dir={cfg['perfil']}")
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_experimental_option(
        "prefs",
        {
            "download.default_directory": str(carpeta_temp),
            "download.prompt_for_download": False,
            "plugins.always_open_pdf_externally": True,
        },
    )
    driver = webdriver.Chrome(options=options)
    try:
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"},
        )
    except WebDriverException as error:
        raise TeamsScraperError("browser.start_failed", text("browser.start_failed"), error) from error
    _preparar_ventana(driver)
    return driver

def abrir_navegador(navegador=None, dejar_abierto=False):
    cfg = obtener_config_navegador(navegador)
    carpeta_temp = data_dir() / "descargas" / "_temporal"
    carpeta_temp.mkdir(parents=True, exist_ok=True)
    try:
        if cfg["motor"] == "firefox":
            return _abrir_motor_firefox(cfg, carpeta_temp)
        return _abrir_motor_chromium(cfg, carpeta_temp, dejar_abierto=dejar_abierto)
    except TeamsScraperError:
        raise
    except (SessionNotCreatedException, WebDriverException) as error:
        raise _fallo_de_arranque(error, cfg["nombre"]) from error

def _fallo_de_arranque(error, nombre):
    detail = str(error).casefold()
    locked = (
        "already in use",
        "already running",
        "profile is in use",
        "devtoolsactiveport",
    )
    if any(mark in detail for mark in locked):
        return TeamsScraperError(
            "browser.profile_locked",
            text("browser.profile_locked", name=nombre),
            error,
        )
    return TeamsScraperError("browser.start_failed", text("browser.start_failed"), error)

def esperar_carga_teams_o_cierre(driver, segundos=180):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        try:
            _ = driver.current_url
        except WebDriverException as error:
            raise TeamsScraperError("browser.closed", text("browser.closed"), error) from error
        try:
            detener_si_pide_inicio(driver)
            pantallas = driver.find_elements(By.ID, "loading-screen")
            sigue = any(el.is_displayed() for el in pantallas)
            if not sigue:
                iconos = driver.find_elements(
                    By.CSS_SELECTOR,
                    "span[data-tid='app-bar-tile-label'], " + css_aria("teams", "button"),
                )
                if any(icono.is_displayed() for icono in iconos):
                    time.sleep(0.8)
                    return
        except StaleElementReferenceException:
            pass
        time.sleep(1.0)
    raise TeamsScraperError("teams.timeout", text("teams.timeout"))

def abrir_teams(driver, espera):
    driver.set_page_load_timeout(300)
    try:
        driver.get(TEAMS_URL)
    except TimeoutException:
        pass
    esperar_carga_teams_o_cierre(driver)
    detect_ui(driver)

def abrir_assignments(driver, espera):
    # The Assignments app lives behind its own button, then an iframe. A stale click is the page redrawing.
    # The button is "Assignments" in English and "Tareas" in Spanish.
    for _ in range(3):
        try:
            boton = espera.until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, css_aria("assignments", "button")))
            )
            boton.click()
            return
        except StaleElementReferenceException:
            continue
        except TimeoutException as error:
            detener_si_pide_inicio(driver)
            raise TeamsScraperError("teams.assignments_unavailable", text("teams.assignments_unavailable"), error) from error
    raise TeamsScraperError("teams.assignments_unavailable", text("teams.assignments_unavailable"))

def entrar_iframe_assignments(espera):
    try:
        espera.until(
            EC.frame_to_be_available_and_switch_to_it((By.CSS_SELECTOR, css_title("assignments")))
        )
    except TimeoutException as error:
        raise TeamsScraperError("teams.assignments_unavailable", text("teams.assignments_unavailable"), error) from error
