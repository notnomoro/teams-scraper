<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img alt="Teams Scraper" src="assets/logo.svg" width="341" height="100">
  </picture>
</p>

<p align="center">
  <strong>It reads your class Microsoft Teams and keeps the result on your computer.</strong><br>
  Assignments, files, grades, and posts. A Python command-line tool with Selenium and a local store. It does not turn work in.
</p>

<p align="center">
  <a href="https://notnomoro.github.io/teams-scraper-wiki/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/keeps-line-dark.svg">
      <img alt="Open the guide" src="assets/keeps-line.svg" width="452" height="28">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://www.python.org/"><img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="https://www.selenium.dev/"><img alt="Selenium 4" src="https://img.shields.io/badge/Selenium-4-43B02A?style=flat-square&logo=selenium&logoColor=white"></a>
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-E6B450?style=flat-square">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-4A3FBF?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://github.com/notnomoro/teams-scraper/releases">Download</a>
  ·
  <a href="https://github.com/notnomoro/teams-scraper/issues">Report a problem</a>
  ·
  <a href="README.es.md">En español</a>
</p>

## If you want it running

```bash
pip install teams-scraper
teams-scraper init
teams-scraper upcoming --limit 1
```

`init` asks for the language, the browser, and which classes to open. The first read takes a single assignment, so you can see what comes back.

From this repository: `git clone https://github.com/notnomoro/teams-scraper.git`, then `pip install -e .`

Every command, the config fields, and what to do when a run stops:

**[notnomoro.github.io/teams-scraper-wiki](https://notnomoro.github.io/teams-scraper-wiki/)**

## Browsers

<p align="center">
  <img alt="Chrome, Edge, Brave, Opera, Firefox, LibreWolf, and Zen" src="assets/browsers.svg" width="680">
</p>

Chrome, Edge, Brave, and Opera go through Chromium. Firefox, LibreWolf, and Zen go through Firefox. If yours lives in another folder, paste the path.

In the window this opens, turn off ad blockers and privacy shields. They fight with Teams.

## What a run looks like

<p align="center">
  <img alt="teams-scraper --help" src="assets/help.png" width="720">
</p>

The header names the mode. The end is a summary: state, items, and how long it took. If it stops, the code stays in English and the sentence follows `--lang`.

## From Python

```python
from teams_scraper import connect, run

run("upcoming", limit=1)
with connect() as store:
    for task in store.list_tasks():
        print(task["titulo"])
```

To keep the rows somewhere else, pass your own store. The contract is in the guide, under [Store](https://notnomoro.github.io/teams-scraper-wiki/en/store.html).

## License

MIT. The text is in [LICENSE](LICENSE).

If something fails, open an [issue](https://github.com/notnomoro/teams-scraper/issues) with the browser, the mode, the version, and the error code. Leave out cookies and other people's names. If you want to change the code, read [Contributing](CONTRIBUTING.md).

<p align="center">
  <sub><a href="https://notnomoro.github.io">notnomoro.github.io</a> · <a href="https://www.youtube.com/@notnomoro">YouTube</a> · <a href="https://x.com/nomorooo/">X</a></sub>
</p>
