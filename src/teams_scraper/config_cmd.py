import copy
import sys

from .config import load_config, restore_config, save_config
from .console import (
    BLANCO,
    BRILLO_AMARILLO,
    BRILLO_CIAN,
    BRILLO_MAGENTA,
    BRILLO_VERDE,
    DIM,
    NEGRITA,
    RESET,
    activar_colores_windows,
    imprimir_error,
    imprimir_info,
    imprimir_ok,
)
from .i18n import set_language, text
from .init_cmd import (
    _ask,
    _choose_browser,
    _choose_folder,
    _visual_browser,
    _visual_chats,
    _visual_downloads,
    _visual_folder,
    _visual_language,
    _yes,
)
from .paths import data_dir, set_data_dir
from .suggest import despues_de


def imprimir_resumen_config(data):
    browser = (data.get("browser") or {}).get("label") or "—"
    print(f"  {BRILLO_CIAN}{text('config.summary_lang')}{RESET} {BLANCO}{data.get('language') or 'en'}{RESET}")
    print(f"  {BRILLO_CIAN}{text('config.summary_browser')}{RESET} {browser}")
    downloads = "config.summary_downloads_on" if data.get("download_files", True) else "config.summary_downloads_off"
    print(f"  {BRILLO_AMARILLO}{text(downloads)}{RESET}")
    print(f"  {BRILLO_MAGENTA}{text('config.summary_chats')}{RESET}")
    chats = data.get("chats") or []
    if not chats:
        print(f"    {DIM}{text('config.summary_none')}{RESET}")
    for name in chats:
        print(f"    {BRILLO_VERDE}💬{RESET} {name}")
    for subject in data.get("subjects") or []:
        teacher = subject.get("teacher") or text("teacher.unknown")
        shortcut = subject.get("shortcut") or "—"
        print(f"  {BRILLO_VERDE}{NEGRITA}{shortcut}{RESET}  {subject.get('name', '')}  {DIM}{teacher}{RESET}")


def run_revert():
    activar_colores_windows()
    data = restore_config()
    if data is None:
        imprimir_error(text("config.missing_backup"))
        return None
    set_language(data.get("language") or "en")
    imprimir_ok(text("config.reverted"))
    imprimir_resumen_config(data)
    despues_de("revert")
    return data


def run_config():
    existing = load_config(required=True)
    set_language(existing.get("language") or "en")
    activar_colores_windows()
    if sys.stdin.isatty() and sys.stdout.isatty():
        data = _visual(copy.deepcopy(existing))
    else:
        data = _lines(copy.deepcopy(existing))
    if data is None:
        return None
    if data == existing:
        imprimir_info(text("config.unchanged"))
        despues_de("config")
        return None
    path = save_config(data)
    imprimir_ok(text("config.saved", path=path))
    imprimir_resumen_config(data)
    despues_de("config")
    return path


def _lines(data):
    while True:
        answer = (_ask(text("config.line_prompt")) or "done").casefold()
        if answer in ("done", "listo", "salir", "quit"):
            return data
        if answer in ("language", "idioma"):
            data["language"] = _language_line(data.get("language") or "en")
            set_language(data["language"])
        elif answer in ("subject", "clase", "materia"):
            _line_subject(data)
        elif answer in ("chats", "chat"):
            from .init_cmd import _choose_chats

            data["chats"] = _choose_chats(data.get("chats") or [])
        elif answer in ("browser", "navegador"):
            data["browser"] = _choose_browser(data.get("browser"))
        elif answer in ("folder", "carpeta"):
            folder = _choose_folder(str(data_dir()))
            set_data_dir(folder)
        elif answer in ("downloads", "descargas"):
            data["download_files"] = _yes(_ask(text("init.downloads")), default=data.get("download_files", True))
        elif answer in ("revert", "revertir", "deshacer"):
            restored = restore_config()
            if restored is None:
                imprimir_error(text("config.missing_backup"))
                continue
            set_language(restored.get("language") or "en")
            imprimir_ok(text("config.reverted"))
            return restored
        else:
            imprimir_error(text("suggest.unknown", name=answer))


def _language_line(current):
    from .init_cmd import _language_choice

    answer = _ask(text("init.language"))
    return _language_choice(answer, current)


def _line_subject(data):
    subjects = data.setdefault("subjects", [])
    if not subjects:
        imprimir_info(text("config.no_subjects"))
        return
    for index, item in enumerate(subjects, start=1):
        teacher = item.get("teacher") or text("teacher.unknown")
        print(f"  {BRILLO_VERDE}{index}.{RESET} {item.get('shortcut')}  {item.get('name')}  {DIM}{teacher}{RESET}")
    answer = _ask(text("config.pick_subject"))
    if not answer.isdigit() or not 1 <= int(answer) <= len(subjects):
        return
    item = subjects[int(answer) - 1]
    action = (_ask(text("config.pick_action")) or "back").casefold()
    if action in ("shortcut", "atajo"):
        typed = _ask(text("init.shortcut_for") + ": ")
        if typed:
            item["shortcut"] = typed
    elif action in ("teacher", "docente", "maestro"):
        item["teacher"] = _ask(text("init.teacher_for") + ": ")
    elif action in ("clear-teacher", "quitar-docente", "quitar-maestro"):
        item["teacher"] = ""
        imprimir_ok(text("config.removed_teacher", name=item.get("name") or ""))
    elif action in ("remove", "eliminar"):
        name = item.get("name") or ""
        subjects.pop(int(answer) - 1)
        imprimir_ok(text("config.removed_subject", name=name))


def _visual(data):
    from .wizard import Screen

    options = [
        ("🌐", text("config.menu_language"), text("config.menu_language_detail")),
        ("📚", text("config.menu_subjects"), text("config.menu_subjects_detail")),
        ("💬", text("config.menu_chats"), text("config.menu_chats_detail")),
        ("🧭", text("config.menu_browser"), text("config.menu_browser_detail")),
        ("📁", text("config.menu_folder"), text("config.menu_folder_detail")),
        ("⬇", text("config.menu_downloads"), text("config.menu_downloads_detail")),
        ("↩", text("config.menu_revert"), text("config.menu_revert_detail")),
        ("✔", text("config.menu_done"), text("config.menu_done_detail")),
    ]
    with Screen() as screen:
        while True:
            choice = screen.choose_one(
                text("config.title"),
                _intro(data),
                options,
                hint=text("init.keys_one"),
            )
            if choice == 0:
                data["language"] = _visual_language(screen, data.get("language") or "en")
                set_language(data["language"])
            elif choice == 1:
                data["subjects"] = _visual_subjects(screen, data.get("subjects") or [])
            elif choice == 2:
                data["chats"] = _visual_chats(screen, data.get("chats") or [])
            elif choice == 3:
                data["browser"] = _visual_browser(screen, data.get("browser"))
            elif choice == 4:
                set_data_dir(_visual_folder(screen, str(data_dir())))
            elif choice == 5:
                data["download_files"] = _visual_downloads(screen, data.get("download_files", True))
            elif choice == 6:
                screen.pause()
                restored = restore_config()
                if restored is None:
                    imprimir_error(text("config.missing_backup"))
                    screen.resume()
                    continue
                set_language(restored.get("language") or "en")
                imprimir_ok(text("config.reverted"))
                return restored
            else:
                return data


def _intro(data):
    browser = (data.get("browser") or {}).get("label") or "—"
    count = len(data.get("subjects") or [])
    chats = len(data.get("chats") or [])
    return [
        f"{BRILLO_CIAN}{data.get('language') or 'en'}{RESET}   {browser}",
        f"{BRILLO_VERDE}{count}{RESET} {text('init.opt_subjects')}    {BRILLO_MAGENTA}{chats}{RESET} {text('init.opt_chats')}",
        "",
        f"{DIM}{text('config.lead')}{RESET}",
    ]


def _visual_subjects(screen, subjects):
    subjects = [dict(item) for item in subjects]
    while True:
        if not subjects:
            screen.choose_one(
                text("config.no_subjects"),
                [],
                [("↩", text("config.act_back"), "")],
                hint=text("init.keys_one"),
            )
            return subjects
        labels = []
        for item in subjects:
            teacher = item.get("teacher") or text("teacher.unknown")
            labels.append(("📚", f"{item.get('shortcut') or '—'}   {item.get('name')}", teacher))
        labels.append(("↩", text("config.act_back"), ""))
        index = screen.choose_one(
            text("config.pick_subject_title"),
            [text("config.menu_subjects_detail")],
            labels,
            hint=text("init.keys_one"),
        )
        if index >= len(subjects):
            return subjects
        edited = _visual_one(screen, subjects[index])
        if edited is None:
            subjects.pop(index)
        else:
            subjects[index] = edited


def _visual_one(screen, item):
    actions = [
        ("✎", text("config.act_shortcut"), item.get("shortcut") or "—"),
        ("✎", text("config.act_teacher"), item.get("teacher") or text("teacher.unknown")),
        ("⌫", text("config.act_clear_teacher"), text("config.act_clear_detail")),
        ("✕", text("config.act_remove"), text("config.act_remove_detail")),
        ("↩", text("config.act_back"), ""),
    ]
    choice = screen.choose_one(
        item.get("name") or text("config.pick_subject_title"),
        [],
        actions,
        hint=text("init.keys_one"),
    )
    if choice == 0:
        typed = screen.ask(
            text("init.shortcut_for"),
            [text("init.shortcut_about")],
            default=item.get("shortcut") or "",
            hint=text("init.keys_text"),
        )
        if typed:
            item["shortcut"] = typed
        return item
    if choice == 1:
        item["teacher"] = screen.ask(
            text("init.teacher_for"),
            [text("init.teacher_about")],
            default=item.get("teacher") or "",
            hint=text("init.keys_text"),
        )
        return item
    if choice == 2:
        item["teacher"] = ""
        return item
    if choice == 3:
        return None
    return item
