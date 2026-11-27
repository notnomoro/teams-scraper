import socket

from selenium.webdriver.common.by import By

from .console import alertar_y_esperar_usuario, imprimir_error
from .errors import TeamsScraperError
from .i18n import text

def comprobar_navegador_instalado(nombre_navegador, ruta_ejecutable):
    if not ruta_ejecutable.is_file():
        imprimir_error(text("browser.not_found", path=ruta_ejecutable))
        raise TeamsScraperError(
            "browser.not_found",
            text("browser.not_found", path=ruta_ejecutable),
        )

def comprobar_conexion_con_teams():
    try:
        with socket.create_connection(("teams.microsoft.com", 443), timeout=5):
            pass
    except OSError as error:
        imprimir_error(text("network.unreachable"))
        raise TeamsScraperError("network.unreachable", text("network.unreachable"), error) from error

def detener_si_pide_inicio(driver):
    from urllib.parse import urlparse

    hostname = urlparse(driver.current_url).hostname or ""
    if hostname != "login.microsoftonline.com":
        return
    campos = driver.find_elements(By.CSS_SELECTOR, "input#i0116[name='loginfmt'], input[name='passwd']")
    if any(campo.is_displayed() for campo in campos):
        alertar_y_esperar_usuario(text("auth.login_page"))
