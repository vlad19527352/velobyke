"""Сборка архивов для сдачи и для загрузки на хостинг.

Два архива:

  velobike-deploy-<sha>.zip  — только то, что нужно на сервере;
  velobike-src-<sha>.zip     — безопасные исходники для проверки.

Ни в один из них не попадают .env, data/, .git, __pycache__, dist/.

Запуск из корня проекта:

    python tools/pack_release.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

# Общее для обоих архивов.
SHARED_FILES = [
    "index.html",
    "script.js",
    "styles.css",
    "admin.html",
    "admin.js",
    "admin.css",
    "my.html",
    "my.js",
]
SHARED_DIRS = ["app", "photos"]

# Только для деплоя.
DEPLOY_FILES = [
    "passenger_wsgi.py",
    "requirements.txt",
    ".env.example",
    "DEPLOY.md",
]

# Скрипты, которые нужны на сервере.
DEPLOY_SCRIPTS = ["tools/server_check.py", "tools/bootstrap.sh", "tools/deploy_update.sh"]

# Только для сдачи.
SRC_FILES = [
    "README.md",
    "REPORT.md",
    "DEPLOY.md",
    "ЖУРНАЛ.md",
    "requirements.txt",
    "requirements-dev.txt",
    "run.bat",
    ".gitignore",
    ".env.example",
]

SKIP_DIRS = {"__pycache__"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "nogit"


def add_file(zf: zipfile.ZipFile, name: str, added: list[str]) -> None:
    path = ROOT / name
    if path.is_file():
        zf.write(path, name)
        added.append(name)


def add_dir(zf: zipfile.ZipFile, name: str, added: list[str]) -> None:
    base = ROOT / name
    if not base.is_dir():
        return
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix in SKIP_SUFFIXES:
            continue
        rel = path.relative_to(ROOT).as_posix()
        zf.write(path, rel)
        added.append(rel)


def build(kind: str, extra_files: list[str], sha: str) -> Path:
    DIST.mkdir(exist_ok=True)
    out = DIST / f"velobike-{kind}-{sha}.zip"
    added: list[str] = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in extra_files:
            add_file(zf, name, added)
        if kind == "deploy":
            for name in DEPLOY_SCRIPTS:
                add_file(zf, name, added)
        for name in SHARED_FILES:
            add_file(zf, name, added)
        for name in SHARED_DIRS:
            add_dir(zf, name, added)

    # Копия с постоянным именем: её удобно указывать в инструкциях,
    # потому что SHA меняется с каждым коммитом.
    stable = DIST / f"velobike-{kind}.zip"
    stable.write_bytes(out.read_bytes())

    size = out.stat().st_size / 1024
    print(f"{out.name}: {len(added)} файлов, {size:.0f} КБ  (копия: {stable.name})")
    return out


def build_pages() -> Path:
    """Собирает статику для GitHub Pages в dist/github-pages/.

    GitHub Pages не умеет запускать Python, поэтому это витрина:
    страница, стили, скрипты и фото. Форма заявки на такой копии
    покажет сообщение, что сохранение недоступно, — серверной части нет.

    Отличие от основного сайта: ссылки «Личный кабинет» и «Заявки»
    ведут на рабочий домен, иначе на Pages они дали бы 404.

    Каталог .git внутри dist/github-pages не трогаем: там remote и
    история публикации. Иначе каждый запуск ломал бы git-связь.
    """
    out_dir = DIST / "github-pages"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Чистим только то, что собираем сами. .git остаётся на месте.
    for entry in out_dir.iterdir():
        if entry.name == ".git":
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()

    live_admin = "https://xn--80aeamwjrexmd4d.xn--p1ai/my"

    shutil.copy2(ROOT / "styles.css", out_dir / "styles.css")

    # В script.js после заявки появляется ссылка на кабинет. На Pages
    # путь /my дал бы 404, поэтому подставляем адрес рабочего домена.
    js = (ROOT / "script.js").read_text(encoding="utf-8")
    js = js.replace("link.href = '/my';", f'link.href = "{live_admin}";')
    (out_dir / "script.js").write_text(js, encoding="utf-8")

    html = (ROOT / "index.html").read_text(encoding="utf-8")
    # На Pages личного кабинета нет: ссылки ведут на рабочий домен.
    html = html.replace('href="/my"', f'href="{live_admin}"')
    (out_dir / "index.html").write_text(html, encoding="utf-8")

    photos = ROOT / "photos"
    if photos.is_dir():
        shutil.copytree(photos, out_dir / "photos")

    # README с картинками — это главная страница репозитория на GitHub.
    readme = ROOT / "README-github.md"
    if readme.is_file():
        shutil.copy2(readme, out_dir / "README.md")

    assets = ROOT / "assets"
    if assets.is_dir():
        shutil.copytree(assets, out_dir / "assets")

    # .nojekyll отключает обработку Jekyll: он выбрасывает файлы,
    # начинающиеся с подчёркивания, и замедляет публикацию.
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    total = sum(p.stat().st_size for p in out_dir.rglob("*") if p.is_file())
    print(f"github-pages/: {total / 1024 / 1024:.1f} МБ  (витрина без сервера)")
    return out_dir


def main() -> int:
    sha = git_sha()
    build("deploy", DEPLOY_FILES, sha)
    build("src", SRC_FILES, sha)
    build_pages()
    print(f"\nАрхивы в {DIST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
