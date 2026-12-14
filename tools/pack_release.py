"""Сборка архивов для сдачи и для загрузки на хостинг.

Два архива:

  velobike-deploy-<sha>.zip  — только то, что нужно на сервере;
  velobike-src-<sha>.zip     — безопасные исходники для проверки.

Ни в один из них не попадают .env, data/, .git, __pycache__, dist/.

Запуск из корня проекта:

    python tools/pack_release.py
"""
from __future__ import annotations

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
DEPLOY_SCRIPTS = ["tools/server_check.py", "tools/bootstrap.sh"]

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


def main() -> int:
    sha = git_sha()
    build("deploy", DEPLOY_FILES, sha)
    build("src", SRC_FILES, sha)
    print(f"\nАрхивы в {DIST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
