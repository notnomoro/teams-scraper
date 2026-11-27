import re
import sys
from pathlib import Path

from .browser import _engine_for, navegadores_encontrados
from .config import load_config, save_config
from .console import (
    BRILLO_AMARILLO,
    BRILLO_CIAN,
    BRILLO_VERDE,
    DIM,
    NEGRITA,
    RESET,
    imprimir_error,
    imprimir_ok,
    imprimir_paso,
)
from .i18n import set_language, text
from .paths import data_dir, set_data_dir

def _ask(prompt):
    print(prompt, end="", flush=True)
    try:
        return input().strip()
    except EOFError:
        return ""

def _yes(answer, default=True):
    value = answer.casefold()
    if not value:
        return default
    if value in ("y", "yes", "s", "si", "sí"):
        return True
    if value in ("n", "no"):
        return False
    return default

def _language_choice(answer, current):
    value = (answer or "").strip().casefold()
    if not value:
        return current
    if value.startswith("es") or value.startswith("sp"):
        return "es"
    return "en"

def _profile_for(executable, current):
    same_browser = bool(current) and Path(current.get("executable") or "") == Path(executable)
    if same_browser and current.get("profile"):
        return current["profile"]
    exe = Path(executable).resolve()
    root = (data_dir() / "librewolf").resolve()
    bundled = root / "Profiles" / "Default"
    try:
        inside = exe.is_relative_to(root)
    except ValueError:
        inside = False
    if inside and bundled.is_dir():
        return "librewolf/Profiles/Default"
    return "perfil"

def _titulo(label):
    print(f"\n{BRILLO_CIAN}{NEGRITA}{label}{RESET}")


def _choose_browser(current=None):
    _titulo(text("init.pick_browser"))
    print(f"{DIM}{text('init.browser_about')}{RESET}")
    print(f"{BRILLO_AMARILLO}{text('init.login')}{RESET}")
    print(f"{BRILLO_AMARILLO}{text('init.extensions')}{RESET}")
    found = navegadores_encontrados()
    if found:
        print(text("init.browsers"))
        for index, item in enumerate(found, start=1):
            print(f"  {index}. {item['label']}  {item['executable']}")
    else:
        print(text("init.no_browser"))
    while True:
        answer = _ask(text("init.browser_prompt"))
        if not answer and current:
            return current
        if answer.isdigit() and found and 1 <= int(answer) <= len(found):
            item = found[int(answer) - 1]
            return {
                "id": item["id"],
                "label": item["label"],
                "engine": item["engine"],
                "executable": str(item["executable"]),
                "profile": _profile_for(item["executable"], current),
            }
        path = Path(answer).expanduser()
        if path.is_file():
            return {
                "id": path.stem.lower(),
                "label": path.stem,
                "engine": _engine_for(path),
                "executable": str(path),
                "profile": _profile_for(path, current),
            }
        imprimir_error(text("init.browser_bad"))

def _choose_subjects(current=None):
    _titulo(text("init.pick_subjects"))
    print(f"{DIM}{text('init.subjects_about')}{RESET}")
    subjects = []
    while True:
        shortcut = _ask(text("init.shortcut"))
        if not shortcut:
            break
        name = _ask(text("init.subject_name"))
        teacher = _ask(text("init.teacher"))
        subjects.append({"shortcut": shortcut, "name": name or shortcut, "teacher": teacher})
    if subjects:
        return subjects
    return list(current or [])

def _choose_chats(current=None):
    _titulo(text("init.pick_chats"))
    print(f"{DIM}{text('init.chats_about')}{RESET}")
    chats = []
    while True:
        name = _ask(text("init.chat"))
        if not name:
            break
        chats.append(name)
    if chats:
        return chats
    return list(current or [])

def _choose_folder(current):
    answer = _ask(text("init.folder", folder=current))
    return answer or str(current)

def suggest_shortcut(name):
    words = re.findall(r"[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", name or "")
    if not words:
        return (name or "x")[:8].casefold()
    if len(words) == 1:
        return words[0][:8].casefold()
    return "".join(word[0] for word in words)[:8].casefold()


def run_init():
    if sys.stdin.isatty() and sys.stdout.isatty():
        return _run_init_visual(load_config(required=False) or {})
    return _run_init_lines()


def _run_init_lines():
    existing = load_config(required=False) or {}
    language = existing.get("language") or "en"
    set_language(language)
    section = "all"
    if existing:
        print(text("init.exists"))
        section = (_ask(text("init.change")) or "all").casefold()

    if section in ("all", "language", "idioma"):
        _titulo(text("init.pick_language"))
        print(f"{DIM}{text('init.lang_about')}{RESET}")
        answer = _ask(text("init.language"))
        language = _language_choice(answer, language)
        set_language(language)

    browser = existing.get("browser")
    if section in ("all", "browser", "navegador"):
        browser = _choose_browser(browser)
    if not browser:
        browser = _choose_browser(None)

    subjects = existing.get("subjects") or []
    if section in ("all", "subjects", "materias"):
        subjects = _choose_subjects(subjects)

    chats = existing.get("chats") or []
    if section in ("all", "chats"):
        chats = _choose_chats(chats)

    folder = str(data_dir())
    if section in ("all", "folder", "carpeta"):
        _titulo(text("init.pick_folder"))
        print(f"{DIM}{text('init.folder_about')}{RESET}")
        folder = _choose_folder(folder)
        set_data_dir(folder)

    downloads = existing.get("download_files", True)
    if section in ("all", "downloads", "descargas"):
        _titulo(text("init.pick_downloads"))
        print(f"{DIM}{text('init.downloads_about')}{RESET}")
        downloads = _yes(_ask(text("init.downloads")), default=True)

    payload = {
        "language": language,
        "browser": browser,
        "subjects": subjects,
        "chats": chats,
        "download_files": downloads,
    }
    path = save_config(payload)
    imprimir_ok(text("init.wrote", path=path))
    from .suggest import despues_de_init

    despues_de_init(subjects)
    return path


def _payload(language, browser, subjects, chats, downloads):
    return {
        "language": language,
        "browser": browser,
        "subjects": subjects,
        "chats": chats,
        "download_files": downloads,
    }


def _browser_record(item, current):
    return {
        "id": item["id"],
        "label": item["label"],
        "engine": item["engine"],
        "executable": str(item["executable"]),
        "profile": _profile_for(item["executable"], current),
    }


def _browser_from_path(path, current):
    return {
        "id": path.stem.lower(),
        "label": path.stem,
        "engine": _engine_for(path),
        "executable": str(path),
        "profile": _profile_for(path, current),
    }


def _run_init_visual(existing):
    from .wizard import Screen

    language = existing.get("language") or "en"
    set_language(language)
    browser = existing.get("browser")
    subjects = list(existing.get("subjects") or [])
    chats = list(existing.get("chats") or [])
    downloads = existing.get("download_files", True)
    section = "all"
    with Screen() as screen:
        if existing:
            section = _visual_section(screen)
        if section in ("all", "language", "idioma"):
            language = _visual_language(screen, language)
            set_language(language)
        if section in ("all", "browser", "navegador") or not browser:
            browser = _visual_browser(screen, browser)
        if section in ("all", "folder", "carpeta"):
            set_data_dir(_visual_folder(screen, str(data_dir())))
        if section in ("all", "subjects", "materias"):
            save_config(_payload(language, browser, subjects, chats, downloads))
            subjects = _visual_subjects(screen, subjects)
        if section in ("all", "chats"):
            chats = _visual_chats(screen, chats)
        if section in ("all", "downloads", "descargas"):
            downloads = _visual_downloads(screen, downloads)
        payload = _payload(language, browser, subjects, chats, downloads)
    path = save_config(payload)
    imprimir_ok(text("init.wrote", path=path))
    for subject in subjects:
        teacher = subject.get("teacher") or ""
        print(
            f"  {BRILLO_VERDE}{NEGRITA}{subject.get('shortcut', '')}{RESET}  "
            f"{subject.get('name', '')}  {DIM}{teacher}{RESET}"
        )
    from .suggest import despues_de_init

    despues_de_init(subjects)
    return path


def _visual_section(screen):
    options = [
        ("all", "init.opt_all", "✦"),
        ("language", "init.opt_language", "🌐"),
        ("browser", "init.opt_browser", "🧭"),
        ("subjects", "init.opt_subjects", "📚"),
        ("chats", "init.opt_chats", "💬"),
        ("folder", "init.opt_folder", "📁"),
        ("downloads", "init.opt_downloads", "⬇"),
    ]
    labels = [
        (icon, text(key), text(key + "_detail"))
        for _, key, icon in options
    ]
    index = screen.choose_one(
        text("init.change_title"),
        [f"{BRILLO_AMARILLO}{text('init.exists')}{RESET}", f"{DIM}{text('init.change_about')}{RESET}"],
        labels,
        hint=text("init.keys_one"),
    )
    return options[index][0]


def _visual_language(screen, current):
    options = [("en", "English", "init.lang_en"), ("es", "Español", "init.lang_es")]
    index = 0 if current != "es" else 1
    chosen = screen.choose_one(
        text("init.pick_language"),
        [f"{DIM}{text('init.lang_about')}{RESET}", f"{BRILLO_AMARILLO}{text('init.lang_note')}{RESET}"],
        [("●", label, text(detail)) for _, label, detail in options],
        index=index,
        hint=text("init.keys_one"),
    )
    return options[chosen][0]


def _visual_browser(screen, current):
    found = navegadores_encontrados()
    labels = [( "🧭", item["label"], str(item["executable"])) for item in found]
    labels.append(("✎", text("init.paste_path"), text("init.paste_detail")))
    index = len(found)
    if current:
        for position, item in enumerate(found):
            if Path(item["executable"]) == Path(current.get("executable") or ""):
                index = position
                break
    note = [
        f"{DIM}{text('init.browser_about')}{RESET}",
        "",
        f"{BRILLO_AMARILLO}{text('init.login')}{RESET}",
        f"{BRILLO_AMARILLO}{text('init.extensions')}{RESET}",
    ]
    while True:
        choice = screen.choose_one(
            text("init.pick_browser"),
            note,
            labels,
            index=min(index, len(labels) - 1),
            hint=text("init.keys_one"),
        )
        if choice < len(found):
            return _browser_record(found[choice], current)
        typed = screen.ask(
            text("init.paste_path"),
            [],
            hint=text("init.keys_text"),
        )
        path = Path(typed.strip().strip('"')).expanduser()
        if path.is_file():
            return _browser_from_path(path, current)
        note = [
            f"{BRILLO_AMARILLO}{text('init.browser_bad')}{RESET}",
            "",
            f"{DIM}{text('init.browser_about')}{RESET}",
            f"{BRILLO_AMARILLO}{text('init.login')}{RESET}",
        ]
        index = len(found)


def _visual_folder(screen, current):
    typed = screen.ask(
        text("init.pick_folder"),
        [f"{DIM}{text('init.folder_hint')}{RESET}", f"{DIM}{text('init.folder_about')}{RESET}"],
        default=current,
        hint=text("init.keys_text"),
    )
    return typed or current


def _try_detect():
    from selenium.common.exceptions import TimeoutException, WebDriverException

    from .errors import TeamsScraperError

    try:
        return _detect_class_names(), None
    except TeamsScraperError as error:
        return [], error
    except (TimeoutException, WebDriverException, OSError) as error:
        return [], TeamsScraperError("teams.timeout", text("teams.timeout"), error)


def _detect_class_names():
    from selenium.common.exceptions import WebDriverException
    from selenium.webdriver.support.ui import WebDriverWait

    from .browser import abrir_navegador, abrir_teams
    from .channels import abrir_teams_principal, listar_materias_en_grid

    driver = abrir_navegador()
    try:
        espera = WebDriverWait(driver, 90)
        abrir_teams(driver, espera)
        abrir_teams_principal(driver, espera)
        grid = listar_materias_en_grid(driver, espera, [])
    finally:
        try:
            driver.quit()
        except (WebDriverException, OSError):
            pass
    names = []
    seen = set()
    for item in grid:
        name = (item.get("nombre") or "").strip()
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            names.append(name)
    return names


def _visual_subjects(screen, current):
    screen.pause()
    print()
    imprimir_paso(text("init.opening"))
    names, error = _try_detect()
    screen.resume()
    while True:
        if names:
            picked = _visual_checks(screen, names, current, error)
            if picked:
                return _visual_details(screen, picked, current)
            error = None
            continue
        intro = [text("init.none_found")]
        if error is not None:
            intro = [f"{error.code}: {error}", "", text("init.none_found")]
        choice = screen.choose_one(
            text("init.pick_subjects"),
            intro,
            [text("init.retry"), text("init.type_them")],
            hint=text("init.keys_one"),
        )
        if choice == 1:
            typed = _visual_typed_names(screen)
            if not typed:
                return list(current)
            return _visual_details(screen, typed, current)
        screen.pause()
        imprimir_paso(text("init.opening"))
        names, error = _try_detect()
        screen.resume()


def _visual_checks(screen, names, current, error):
    from .subjects import _normalizar_texto

    known = {_normalizar_texto(item.get("name") or "") for item in current}
    selected = [_normalizar_texto(name) in known for name in names]
    intro = [f"{DIM}{text('init.subjects_about')}{RESET}", "", text("init.pick_subjects")]
    hint = text("init.keys_many")
    if error is not None:
        intro = [f"{error.code}: {error}", "", f"{DIM}{text('init.subjects_about')}{RESET}"]
    while True:
        flags = screen.choose_many(
            text("init.pick_subjects"),
            intro,
            [("📚", name, text("init.class_detail")) for name in names],
            selected,
            hint=hint,
        )
        picked = [name for name, on in zip(names, flags) if on]
        if picked:
            return picked
        selected = flags
        hint = text("init.need_one")
        intro = [text("init.need_one")]


def _visual_typed_names(screen):
    names = []
    while True:
        intro = [text("init.empty_stops")]
        if names:
            intro.append("")
            intro.extend(f"  {name}" for name in names)
        name = screen.ask(
            text("init.class_name"),
            intro,
            hint=text("init.keys_text"),
        )
        if not name:
            return names
        names.append(name)


def _previous_subject(current, name):
    from .subjects import _normalizar_texto

    wanted = _normalizar_texto(name)
    for item in current:
        if _normalizar_texto(item.get("name") or "") == wanted:
            return item
    return None


def _visual_details(screen, names, current):
    subjects = []
    total = len(names)
    for index, name in enumerate(names, start=1):
        previous = _previous_subject(current, name) or {}
        progress = f"{index}/{total}"
        teacher = screen.ask(
            name,
            [f"{BRILLO_CIAN}{progress}{RESET}", "", text("init.teacher_for"), f"{DIM}{text('init.teacher_about')}{RESET}"],
            default=previous.get("teacher") or "",
            hint=text("init.keys_text"),
        )
        suggestion = previous.get("shortcut") or suggest_shortcut(name)
        shortcut = screen.ask(
            name,
            [f"{BRILLO_CIAN}{progress}{RESET}", "", text("init.shortcut_for"), f"{DIM}{text('init.shortcut_about')}{RESET}"],
            default=suggestion,
            hint=text("init.keys_text"),
        )
        subjects.append(
            {
                "shortcut": shortcut or suggestion,
                "name": name,
                "teacher": teacher,
            }
        )
    return subjects


def _try_detect_chats():
    from selenium.common.exceptions import TimeoutException, WebDriverException

    from .errors import TeamsScraperError

    try:
        return _detect_chat_names(), None
    except TeamsScraperError as error:
        return [], error
    except (TimeoutException, WebDriverException, OSError) as error:
        return [], TeamsScraperError("teams.timeout", text("teams.timeout"), error)


def _detect_chat_names():
    from selenium.common.exceptions import WebDriverException
    from selenium.webdriver.support.ui import WebDriverWait

    from .browser import abrir_navegador, abrir_teams
    from .chats import listar_nombres_de_chats

    driver = abrir_navegador()
    try:
        espera = WebDriverWait(driver, 90)
        abrir_teams(driver, espera)
        return listar_nombres_de_chats(driver, espera)
    finally:
        try:
            driver.quit()
        except (WebDriverException, OSError):
            pass


def _visual_chats(screen, current):
    screen.pause()
    print()
    imprimir_paso(text("init.opening_chats"))
    names, error = _try_detect_chats()
    screen.resume()
    while True:
        if names:
            return _visual_chat_checks(screen, names, current, error)
        intro = [f"{DIM}{text('init.none_chats')}{RESET}"]
        if error is not None:
            intro = [f"{error.code}: {error}", "", f"{DIM}{text('init.none_chats')}{RESET}"]
        choice = screen.choose_one(
            text("init.pick_chats"),
            intro,
            [("↻", text("init.retry"), ""), ("✎", text("init.type_chats"), "")],
            hint=text("init.keys_one"),
        )
        if choice == 1:
            return _visual_typed_chats(screen, current)
        screen.pause()
        imprimir_paso(text("init.opening_chats"))
        names, error = _try_detect_chats()
        screen.resume()


def _visual_chat_checks(screen, names, current, error):
    from .subjects import _normalizar_texto

    known = {_normalizar_texto(name) for name in current}
    selected = [_normalizar_texto(name) in known for name in names]
    options = [("💬", name, text("init.chat_detail")) for name in names]
    intro = [
        f"{DIM}{text('init.chats_about')}{RESET}",
        "",
        f"{BRILLO_AMARILLO}{text('init.chats_empty_ok')}{RESET}",
    ]
    if error is not None:
        intro = [f"{error.code}: {error}", *intro]
    flags = screen.choose_many(
        text("init.pick_chats"),
        intro,
        options,
        selected,
        hint=text("init.keys_many"),
    )
    return [name for name, on in zip(names, flags) if on]


def _visual_typed_chats(screen, current):
    chats = []
    while True:
        intro = [f"{DIM}{text('init.chats_about')}{RESET}", "", text("init.empty_stops")]
        if chats:
            intro.extend(["", *[f"  {BRILLO_VERDE}💬{RESET} {name}" for name in chats]])
        elif current:
            intro.extend(["", text("init.chat_kept"), *[f"  {name}" for name in current]])
        name = screen.ask(text("init.pick_chats"), intro, hint=text("init.keys_text"))
        if not name:
            return chats or list(current)
        chats.append(name)


def _visual_downloads(screen, current):
    index = 0 if current else 1
    choice = screen.choose_one(
        text("init.pick_downloads"),
        [f"{DIM}{text('init.downloads_about')}{RESET}"],
        [
            ("⬇", text("init.yes"), text("init.downloads_on")),
            ("–", text("init.no"), text("init.downloads_off")),
        ],
        index=index,
        hint=text("init.keys_one"),
    )
    return choice == 0
