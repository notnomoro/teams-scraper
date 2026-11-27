<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img alt="Teams Scraper" src="assets/logo.svg" width="341" height="100">
  </picture>
</p>

<p align="center">
  <strong>Lee el Microsoft Teams de tus clases y lo deja en tu máquina.</strong><br>
  Tareas, archivos, notas y publicaciones. Una herramienta de línea de comandos en Python, con Selenium y un almacén local. No entrega trabajos.
</p>

<p align="center">
  <a href="https://notnomoro.github.io/teams-scraper-wiki/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/keeps-line-dark.svg">
      <img alt="Abrir la guía" src="assets/keeps-line.svg" width="452" height="28">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://www.python.org/"><img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="https://www.selenium.dev/"><img alt="Selenium 4" src="https://img.shields.io/badge/Selenium-4-43B02A?style=flat-square&logo=selenium&logoColor=white"></a>
  <img alt="Versión 1.0.0" src="https://img.shields.io/badge/versión-1.0.0-E6B450?style=flat-square">
  <a href="LICENSE"><img alt="Licencia MIT" src="https://img.shields.io/badge/licencia-MIT-4A3FBF?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://github.com/notnomoro/teams-scraper/releases">Descargar</a>
  ·
  <a href="https://github.com/notnomoro/teams-scraper/issues">Reportar un problema</a>
  ·
  <a href="README.md">In English</a>
</p>

## Si quieres usarlo ya

```bash
pip install teams-scraper
teams-scraper init
teams-scraper upcoming --limit 1
```

`init` pregunta el idioma, el navegador y qué clases abrir. La primera lectura pide una sola tarea, para que veas qué regresa.

Desde este repositorio: `git clone https://github.com/notnomoro/teams-scraper.git` y luego `pip install -e .`

Cada comando, los campos de la config y qué hacer cuando una corrida se detiene:

**[notnomoro.github.io/teams-scraper-wiki](https://notnomoro.github.io/teams-scraper-wiki/)**

## Navegadores

<p align="center">
  <img alt="Chrome, Edge, Brave, Opera, Firefox, LibreWolf y Zen" src="assets/browsers-es.svg" width="680">
</p>

Chrome, Edge, Brave y Opera van por Chromium. Firefox, LibreWolf y Zen van por Firefox. Si el tuyo está en otra carpeta, pega la ruta.

En la ventana que abre el programa, apaga los bloqueadores y los escudos. Se pelean con Teams.

## Así se ve

<p align="center">
  <img alt="teams-scraper --lang es --help" src="assets/help-es.png" width="720">
</p>

El encabezado dice el modo. Al final hay un resumen: estado, elementos y cuánto tardó. Si se detiene, el código se queda en inglés y la frase sigue a `--lang es`.

## Desde Python

```python
from teams_scraper import connect, run

run("upcoming", limit=1)
with connect() as store:
    for task in store.list_tasks():
        print(task["titulo"])
```

Si quieres guardar las filas en otro lado, pasa tu propio almacén. El contrato está en la guía, en [Almacén](https://notnomoro.github.io/teams-scraper-wiki/store.html).

## Licencia

MIT. El texto está en [LICENSE](LICENSE).

Si algo falla, abre un [issue](https://github.com/notnomoro/teams-scraper/issues) con el navegador, el modo, la versión y el código del error. No pegues cookies ni nombres de otras personas. Si vas a tocar el código, mira [Contribuir](CONTRIBUTING.es.md).

<p align="center">
  <sub><a href="https://notnomoro.github.io">notnomoro.github.io</a> · <a href="https://www.youtube.com/@notnomoro">YouTube</a> · <a href="https://x.com/nomorooo/">X</a></sub>
</p>
