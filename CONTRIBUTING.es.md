# Contribuir

Teams Scraper es un lector en Selenium para estudiantes en Teams académico. Se mantiene en este repositorio. Un cambio pequeño y una nota clara ayudan más que un parche enorme sin contexto.

## Antes de abrir un issue

- Comprueba que el fallo sigue en la última versión.
- Incluye el navegador, el modo, la versión y el `code` del error.
- No pegues cookies, archivos de sesión ni nombres de otras personas.

Usa las plantillas de issues.

## Cambios de código

1. Haz fork y crea una rama desde `main`.
2. Un navegador nuevo es una ruta de un ejecutable Chromium o Firefox. No añadas un tercer motor si Teams se puede abrir con los dos que ya están.
3. Un almacén nuevo implementa `Almacen` y se pasa a `run(store=...)`. No llames a `sqlite3` desde los módulos que leen Teams.
4. Una frase nueva entra en `src/teams_scraper/locales/en.json` y en `es.json`. El `code` del error se queda en inglés.
5. No subas `datos/`. Ahí viven la sesión, la base y las descargas.
6. No añadas una forma de entregar tareas, publicar mensajes, ni selectores inventados que no se hayan visto en Teams.
7. Abre un pull request contra `main` y di qué cambia para quien ejecuta el comando.
8. La guía se edita en el repositorio Teams-Scraper-Wiki y se publica en https://teams-scrapper-wiki.dev.

## Estilo

Nombres claros. No añadas un comentario que repite la línea. Un comentario solo cabe donde Teams no se explica solo. Sin dependencias nuevas salvo que Selenium no alcance.
