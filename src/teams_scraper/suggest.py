from difflib import get_close_matches

from .console import (
    BLANCO,
    BRILLO_CIAN,
    BRILLO_MAGENTA,
    BRILLO_VERDE,
    DIM,
    NEGRITA,
    RESET,
    imprimir_error,
    imprimir_info,
)
from .i18n import text

_NEXT = {
    "upcoming": ("teams-scraper past-due", "teams-scraper completed", "teams-scraper todo"),
    "past-due": ("teams-scraper completed", "teams-scraper upcoming", "teams-scraper todo"),
    "completed": ("teams-scraper channels", "teams-scraper activity", "teams-scraper todo"),
    "activity": ("teams-scraper upcoming", "teams-scraper channels", "teams-scraper todo"),
    "channels": ("teams-scraper upcoming", "teams-scraper chats --chat all", "teams-scraper todo"),
    "chats": ("teams-scraper upcoming", "teams-scraper activity"),
    "downloads": ("teams-scraper upcoming", "teams-scraper todo"),
    "sync": ("teams-scraper activity", "teams-scraper upcoming"),
    "open": ("teams-scraper upcoming", "teams-scraper todo"),
    "all": ("teams-scraper activity", "teams-scraper sync", "teams-scraper config"),
    "config": ("teams-scraper upcoming", "teams-scraper revert", "teams-scraper --help"),
    "revert": ("teams-scraper config", "teams-scraper upcoming"),
}


def mostrar(titulo, lineas):
    print()
    print(f"{BRILLO_MAGENTA}{NEGRITA}  {titulo}{RESET}")
    for linea in lineas:
        print(f"  {BRILLO_CIAN}▸{RESET} {BLANCO}{linea}{RESET}")
    print()


def despues_de_init(subjects):
    lineas = ["teams-scraper upcoming", "teams-scraper activity"]
    if subjects:
        shortcut = (subjects[0].get("shortcut") or subjects[0].get("name") or "").strip()
        if shortcut:
            lineas.append(f"teams-scraper channels -s {shortcut}")
    lineas.extend(["teams-scraper todo", "teams-scraper config", "teams-scraper --help"])
    mostrar(text("suggest.after_init"), lineas)


def despues_de(mode):
    lineas = _NEXT.get(mode) or ("teams-scraper --help",)
    mostrar(text("suggest.next"), list(lineas))


def comando_desconocido(name, candidatos):
    imprimir_error(text("suggest.unknown", name=name))
    matches = get_close_matches(str(name), list(candidatos), n=3, cutoff=0.45)
    if matches:
        imprimir_info(text("suggest.did_you_mean"))
        for item in matches:
            print(f"  {BRILLO_VERDE}teams-scraper {item}{RESET}")
        return
    print(f"  {DIM}{text('suggest.help')}{RESET}")


def bandera_desconocida(token, banderas):
    nombre = token.lstrip("-")
    matches = get_close_matches(token, list(banderas), n=3, cutoff=0.5)
    if not matches and nombre:
        matches = get_close_matches("--" + nombre, list(banderas), n=3, cutoff=0.5)
    if not matches:
        return
    imprimir_info(text("suggest.did_you_mean"))
    for item in matches:
        print(f"  {BRILLO_VERDE}{item}{RESET}")


def por_error(code):
    key = f"suggest.fix.{code}"
    message = text(key)
    if message == key:
        message = text("suggest.help")
    mostrar(text("suggest.next"), [message])
