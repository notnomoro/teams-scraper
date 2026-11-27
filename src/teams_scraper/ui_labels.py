"""Labels Teams paints on buttons. The same control has an English name and a Spanish name."""

from .console import imprimir_info
from .i18n import text

LABELS = {
    "activity": ("Activity", "Actividad"),
    "chat": ("Chat",),
    "teams": ("Teams", "Equipos"),
    "assignments": ("Assignments", "Tareas", "Asignaciones"),
    "grades": ("Grades", "Calificaciones"),
    "shared": ("Shared", "Compartido", "Compartidos", "Compartida"),
    "files": ("Files", "Archivos", "Archivo"),
    "documents": ("Documents", "Documentos"),
    "download": ("Download", "Descargar"),
    "more_actions": ("More actions", "Más acciones", "Mas acciones"),
    "more": ("More", "Más", "Mas"),
    "turned_in": ("Turned in", "Entregado", "Entregada"),
    "not_turned_in": ("Not turned in", "No entregado", "No entregada"),
    "upcoming": ("Upcoming", "Próximas", "Proximas", "Próximamente"),
    "past_due": (
        "Past due",
        "Past-due",
        "Pastdue",
        "Overdue",
        "Vencidas",
        "Vencida",
        "Vencidos",
        "Atrasadas",
        "Atrasados",
        "Atrasada",
        "Con retraso",
        "Fuera de plazo",
    ),
    "completed": (
        "Completed",
        "Completadas",
        "Completados",
        "Completado",
        "Completada",
        "Entregadas",
        "Entregados",
        "Entregado",
    ),
    "reference": ("Reference materials", "Materiales de referencia"),
    "your_space": ("This is your space", "Este es tu espacio"),
    "folder": ("folder", "Folder", "carpeta", "Carpeta"),
    "toggle_feedback": (
        "Toggle feedback for",
        "Alternar comentarios de",
        "Alternar los comentarios de",
        "Alternar comentarios para",
    ),
    "inactive": ("[Inactive]", "[Inactiva]", "[Inactivo]"),
    "multiple": (
        "Multiple submissions allowed",
        "Se permiten varios envíos",
        "Se permiten varias entregas",
        "Varios envíos permitidos",
    ),
    "one_submission": ("1 submission allowed", "1 envío permitido", "1 entrega permitida"),
}

_detected = None


def _plano(value):
    return " ".join((value or "").split()).casefold()


def label_match(value, key):
    plano = _plano(value)
    if not plano:
        return False
    for label in LABELS[key]:
        folded = label.casefold()
        if plano == folded or plano.startswith(folded + " "):
            return True
    return False


def contains_any(value, key):
    plano = _plano(value)
    return any(label.casefold() in plano for label in LABELS[key])


def css_aria(key, tag="*"):
    return ", ".join(f"{tag}[aria-label='{label}']" for label in LABELS[key])


def css_aria_prefix(key, tag="button"):
    return ", ".join(f"{tag}[aria-label^='{label}']" for label in LABELS[key])


def css_aria_contains(key, tag="*"):
    return ", ".join(f"{tag}[aria-label*='{label}']" for label in LABELS[key])


def css_title(key, tag="iframe"):
    return ", ".join(f"{tag}[title='{label}']" for label in LABELS[key])


def css_tab(key):
    return ", ".join(f"button[role='tab'][aria-label='{label}']" for label in LABELS[key])


def ui_language():
    return _detected or "en"


def detect_ui(driver):
    """Read the Teams window language from the page, then remember it for this run."""
    global _detected
    try:
        info = driver.execute_script(
            """
            const lang = (document.documentElement.lang || navigator.language || '').toLowerCase();
            const labels = [];
            for (const el of document.querySelectorAll('[aria-label]')) {
                if (labels.length >= 80) break;
                const value = el.getAttribute('aria-label');
                if (value) labels.push(value);
            }
            return {lang: lang, labels: labels};
            """
        )
    except Exception:
        return ui_language()
    lang = ((info or {}).get("lang") or "").casefold()
    blob = " ".join((info or {}).get("labels") or []).casefold()
    marks = (
        "tareas",
        "actividad",
        "equipos",
        "calificaciones",
        "próximas",
        "proximas",
        "vencidas",
        "completadas",
        "descargar",
    )
    if lang.startswith("es") or any(mark in blob for mark in marks):
        found = "es"
    elif lang.startswith("en") or "assignments" in blob or "activity" in blob:
        found = "en"
    else:
        found = _detected or "en"
    if found != _detected:
        _detected = found
        imprimir_info(text("ui.detected", language=found))
    else:
        _detected = found
    return found
