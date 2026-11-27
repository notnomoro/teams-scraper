import argparse
import re
import sys

from .console import activar_colores_windows, imprimir_error
from .errors import TeamsScraperError
from .i18n import available_languages, get_language, set_language, text
from .init_cmd import run_init
from .paths import set_data_dir

MODES = (
    "upcoming",
    "past-due",
    "completed",
    "activity",
    "channels",
    "chats",
    "downloads",
    "sync",
    "open",
    "all",
)

META = ("init", "config", "revert", "help")

ALIASES = {
    "canales": "channels",
    "todo": "all",
    "abrir": "open",
    "sincronizar-bd": "sync",
    "descargas": "downloads",
    "pastdue": "past-due",
    "inicio": "init",
    "iniciar": "init",
    "ayuda": "help",
    "configurar": "config",
    "editar": "config",
    "revertir": "revert",
    "deshacer": "revert",
}

PARTS = ("posts", "shared", "assignments", "channels", "grades")
PART_ALIASES = {
    "assigments": "assignments",
    "asignaciones": "assignments",
    "calificaciones": "grades",
    "canales": "channels",
}

FLAGS = (
    "--browser",
    "--no-detail",
    "--limit",
    "--chat",
    "--keep-open",
    "--subject",
    "-s",
    "--part",
    "-p",
    "--lang",
    "--data",
    "--no-download",
    "--version",
    "--help",
    "-h",
    "--mode",
)


def _language_from(argv):
    if "--lang" in argv:
        index = argv.index("--lang")
        if index + 1 < len(argv):
            return argv[index + 1]
    return None


def _data_from(argv):
    if "--data" in argv:
        index = argv.index("--data")
        if index + 1 < len(argv):
            return argv[index + 1]
    return None


def _wants_help(argv):
    return any(token in ("-h", "--help") for token in argv) or argv[:1] == ["help"]


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        imprimir_error(message)
        from .suggest import bandera_desconocida

        for token in re.findall(r"--?[A-Za-z][\w-]*", message):
            if token not in FLAGS:
                bandera_desconocida(token, FLAGS)
                break
        raise SystemExit(2)


def _build_parser():
    parser = _Parser(prog="teams-scraper", description=text("help.description"), add_help=False)
    parser.add_argument("mode", nargs="?", choices=MODES, help=text("help.mode"))
    parser.add_argument("--mode", dest="mode_flag", choices=MODES, help=text("help.mode"))
    parser.add_argument("--browser", help=text("help.browser"))
    parser.add_argument("--no-detail", action="store_true", help=text("help.no_detail"))
    parser.add_argument("--limit", type=int, default=0, help=text("help.limit"))
    parser.add_argument("--chat", default="", help=text("help.chat"))
    parser.add_argument("--keep-open", action="store_true", help=text("help.keep_open"))
    parser.add_argument("--subject", "-s", action="append", default=None, help=text("help.subject"))
    parser.add_argument("--part", "-p", action="append", default=None, help=text("help.part"))
    parser.add_argument("--lang", choices=available_languages(), help=text("help.lang"))
    parser.add_argument("--data", help=text("help.data"))
    parser.add_argument("--no-download", action="store_true", help=text("help.no_download"))
    parser.add_argument("--version", action="version", version="teams-scraper 1.0.0")
    return parser


def _parts(groups):
    if not groups:
        return None
    chosen = []
    for group in groups:
        for piece in group.split(","):
            name = PART_ALIASES.get(piece.strip().lower(), piece.strip().lower())
            if not name:
                continue
            if name not in PARTS:
                raise TeamsScraperError("config.invalid", text("help.part"))
            if name not in chosen:
                chosen.append(name)
    return chosen or None


def _apply_language(argv):
    language = _language_from(argv)
    if language:
        set_language(language)
        return
    if argv[:1] == ["init"]:
        return
    from .config import load_config

    try:
        config = load_config(required=False)
    except TeamsScraperError:
        return
    if config and config.get("language"):
        set_language(config["language"])


def _candidates():
    names = list(MODES) + list(META)
    names.extend(ALIASES)
    return names


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ALIASES:
        argv[0] = ALIASES[argv[0]]
    data = _data_from(argv)
    if data:
        set_data_dir(data)
    _apply_language(argv)
    activar_colores_windows()
    if not argv or _wants_help(argv):
        from .help_cmd import show_help

        show_help()
        return 0
    if argv[0] == "init":
        try:
            run_init()
        except TeamsScraperError as error:
            imprimir_error(f"{error.code}: {error}")
            from .suggest import por_error

            por_error(error.code)
            return 1
        return 0
    if argv[0] == "config":
        from .config_cmd import run_config

        try:
            run_config()
        except TeamsScraperError as error:
            imprimir_error(f"{error.code}: {error}")
            from .suggest import por_error

            por_error(error.code)
            return 1
        return 0
    if argv[0] == "revert":
        from .config_cmd import run_revert

        try:
            restored = run_revert()
        except TeamsScraperError as error:
            imprimir_error(f"{error.code}: {error}")
            return 1
        return 0 if restored is not None else 1
    if not argv[0].startswith("-") and argv[0] not in MODES:
        from .suggest import comando_desconocido

        comando_desconocido(argv[0], _candidates())
        return 2
    try:
        args = _build_parser().parse_args(argv)
    except SystemExit as exit_code:
        code = exit_code.code
        return 0 if code in (None, 0) else code
    mode = args.mode_flag or args.mode
    if not mode:
        from .help_cmd import show_help

        show_help()
        return 2
    if args.lang:
        set_language(args.lang)
    from .runner import run
    from .suggest import despues_de, por_error

    download = False if args.no_download else None
    try:
        run(
            mode,
            browser=args.browser,
            subjects=args.subject,
            parts=_parts(args.part),
            limit=args.limit,
            no_detail=args.no_detail,
            keep_open=args.keep_open,
            chat=args.chat,
            download=download,
            interactive=sys.stdin.isatty(),
            language=get_language(),
        )
    except TeamsScraperError as error:
        imprimir_error(f"{error.code}: {error}")
        por_error(error.code)
        return 1
    despues_de(mode)
    return 0


def console_main():
    sys.exit(main())


if __name__ == "__main__":
    raise SystemExit(main())
