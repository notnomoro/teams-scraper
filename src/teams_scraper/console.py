import os
import sys
from datetime import datetime

from .i18n import get_language, text

RESET = "\033[0m"
NEGRITA = "\033[1m"
DIM = "\033[2m"
CIAN = "\033[36m"
VERDE = "\033[32m"
AMARILLO = "\033[33m"
ROJO = "\033[31m"
MAGENTA = "\033[35m"
AZUL = "\033[34m"
BLANCO = "\033[97m"
BRILLO_CIAN = "\033[96m"
BRILLO_VERDE = "\033[92m"
BRILLO_AMARILLO = "\033[93m"
BRILLO_MAGENTA = "\033[95m"
BRILLO_AZUL = "\033[94m"

_interactive = None

def set_interactive(value):
    global _interactive
    _interactive = value

def is_interactive():
    if _interactive is not None:
        return _interactive
    return sys.stdin.isatty()

def activar_colores_windows():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass
    if os.name == "nt" and getattr(sys.stdout, "isatty", lambda: False)():
        os.system("")

def imprimir_encabezado(modo, sin_detalle=False, limite=0, dejar_abierto=False, navegador="", materias=None, partes=None):
    activar_colores_windows()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    linea = "=" * 62
    print(f"\n{CIAN}{linea}{RESET}")
    print(
        f"{NEGRITA}  {text('banner.name')}{RESET} "
        f"{DIM}| {text('banner.mode')}: {modo} | {text('banner.browser')}: {navegador} | "
        f"{text('banner.started')}: {ahora} | {get_language()}{RESET}"
    )
    extras = []
    if sin_detalle:
        extras.append(text("banner.no_detail"))
    if limite > 0:
        extras.append(text("banner.limit", count=limite))
    if dejar_abierto:
        extras.append(text("banner.keep_open"))
    if extras:
        print(f"  {AMARILLO}{text('banner.parameters')}{RESET} {', '.join(extras)}")
    if materias:
        print(f"  {DIM}{text('banner.subjects')}{RESET} {', '.join(materias)}")
    if partes:
        print(f"  {DIM}{text('banner.parts')}{RESET} {', '.join(partes)}")
    print(f"{CIAN}{linea}{RESET}")

def imprimir_seccion(titulo):
    print(f"\n{MAGENTA}{NEGRITA}--- {titulo} ---{RESET}")

def imprimir_paso(descripcion):
    print(f"{CIAN}[{text('label.step')}]{RESET} {descripcion}")

def imprimir_ok(mensaje):
    print(f"{VERDE}[{text('label.ok')}]{RESET}   {mensaje}")

def imprimir_info(mensaje):
    print(f"{DIM}[{text('label.info')}]{RESET} {mensaje}")

def imprimir_aviso(mensaje):
    print(f"{AMARILLO}[{text('label.note')}]{RESET} {mensaje}")

def imprimir_error(mensaje):
    print(f"{ROJO}[{text('label.error')}]{RESET} {mensaje}")

def alertar_y_esperar_usuario(motivo, code="auth.login_required"):
    from .errors import TeamsScraperError

    message = text("auth.login_required") if code == "auth.login_required" else motivo
    if not is_interactive():
        raise TeamsScraperError(code, message)
    try:
        import winsound

        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        print("\a", end="", flush=True)
    linea = "=" * 62
    print(f"\n{ROJO}{NEGRITA}{linea}{RESET}")
    print(f"{AMARILLO}{NEGRITA}  {text('auth.title')}{RESET}")
    print(f"  {NEGRITA}{text('auth.reason')}{RESET} {motivo}")
    print(f"  {text('auth.action')}")
    print(f"{ROJO}{NEGRITA}{linea}{RESET}")
    try:
        input(text("auth.enter") + " ")
    except EOFError:
        raise TeamsScraperError(code, message)

def resumir_error(error):
    nombre = error.__class__.__name__
    codigo = getattr(error, "code", "")
    cuerpo = str(error).strip().splitlines()[0].strip() if str(error).strip() else nombre
    if cuerpo.startswith("Message:"):
        cuerpo = cuerpo.replace("Message:", "", 1).strip()
    if codigo:
        return f"{codigo}: {cuerpo}"
    return cuerpo or nombre

def imprimir_resumen(modo, resultado, iniciado_en, cantidad, nota=""):
    duracion = (datetime.now() - iniciado_en).total_seconds()
    color = VERDE if resultado == "completa" else AMARILLO if resultado == "parcial" else ROJO
    estado = text(f"status.{resultado}")
    linea = "-" * 62
    print(f"\n{linea}")
    print(
        f"{NEGRITA}{text('summary.title')}{RESET} "
        f"{text('summary.state')}={color}{NEGRITA}{estado}{RESET} | "
        f"{text('banner.mode')}={modo} | "
        f"{text('summary.items')}={cantidad} | "
        f"{text('summary.duration')}={duracion:.1f}s"
    )
    if nota:
        print(f"{text('summary.note')}: {nota}")
    print(f"{linea}\n")

def teacher_label(value):
    if not value or value == "desconocido":
        return text("teacher.unknown")
    return value
