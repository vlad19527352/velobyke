"""Проверки сборки витрины для GitHub Pages.

Витрина — единственная часть проекта, которую видит внешний
проверяющий: страница без сервера. Тесты следят, чтобы сборка
не потеряла файлы и не сломала относительные пути.
"""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import pack_release

ROOT = Path(__file__).resolve().parent.parent


class PagesBuildTest(unittest.TestCase):
    """Сборка dist/github-pages на временном каталоге."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dist = Path(self._tmp.name)
        patcher = patch.object(pack_release, "DIST", self.dist)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._tmp.cleanup)
        # build_pages печатает размер сборки — в тестах это шум.
        quiet = patch("builtins.print")
        quiet.start()
        self.addCleanup(quiet.stop)
        self.out = pack_release.build_pages()

    def test_keeps_git_directory(self) -> None:
        """Каталог .git не удаляется: в нём remote и история публикации."""
        git_dir = self.out / ".git"
        git_dir.mkdir()
        (git_dir / "config").write_text("x", encoding="utf-8")

        pack_release.build_pages()

        self.assertTrue((self.out / ".git" / "config").is_file())

    def test_copies_page_and_styles(self) -> None:
        for name in ["index.html", "styles.css", "script.js"]:
            self.assertTrue((self.out / name).is_file(), name)

    def test_copies_photos(self) -> None:
        photos = list((self.out / "photos").glob("*.jpg"))
        self.assertGreaterEqual(len(photos), 5)

    def test_creates_nojekyll(self) -> None:
        self.assertTrue((self.out / ".nojekyll").is_file())

    def test_copies_readme_and_screenshots(self) -> None:
        self.assertTrue((self.out / "README.md").is_file())
        self.assertTrue((self.out / "assets" / "preview.jpg").is_file())

    def test_client_links_point_to_live_site(self) -> None:
        """На Pages личного кабинета нет, поэтому ссылки ведут на рабочий домен."""
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('href="/my"', html)
        self.assertIn("xn--80aeamwjrexmd4d.xn--p1ai/my", html)

    def test_script_link_points_to_live_site(self) -> None:
        """Ссылка «Смотреть мои заявки» строится в script.js, не в разметке.

        Если оставить там путь /my, на Pages он приведёт на 404 —
        кабинета в статике нет.
        """
        js = (self.out / "script.js").read_text(encoding="utf-8")
        self.assertNotIn("link.href = '/my'", js)
        self.assertIn('link.href = "https://xn--80aeamwjrexmd4d.xn--p1ai/my"', js)

    def test_no_absolute_asset_paths(self) -> None:
        """Сайт живёт на подпути /velobyke/, абсолютные пути дали бы 404."""
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'(?:src|href)="/[^"]*"', html), [])

    def test_readme_images_exist(self) -> None:
        readme = (self.out / "README.md").read_text(encoding="utf-8")
        paths = re.findall(r'src="([^"]+)"', readme)
        paths += [p for p in re.findall(r'\]\(([^)]+)\)', readme) if not p.startswith("http")]
        self.assertTrue(paths, "в README нет картинок")
        for rel in paths:
            self.assertTrue((self.out / rel).is_file(), rel)

    def test_rebuild_replaces_stale_files(self) -> None:
        """Мусор от прошлой сборки не остаётся на странице."""
        stale = self.out / "old-page.html"
        stale.write_text("старое", encoding="utf-8")

        pack_release.build_pages()

        self.assertFalse(stale.exists())


class RepoReadmeTest(unittest.TestCase):
    """README-github.md — то, что читают на главной странице репозитория."""

    def setUp(self) -> None:
        self.text = (ROOT / "README-github.md").read_text(encoding="utf-8")

    def test_has_live_link(self) -> None:
        self.assertIn("https://vlad19527352.github.io/velobyke/", self.text)

    def test_has_preview_image(self) -> None:
        self.assertIn("assets/preview.jpg", self.text)

    def test_mentions_no_server_limits(self) -> None:
        """Читатель должен понимать, что форма на витрине не сохраняет."""
        self.assertIn("сохранение недоступно", self.text)

    def test_images_present(self) -> None:
        for name in ["preview.jpg", "services.jpg", "mobile.jpg"]:
            self.assertTrue((ROOT / "assets" / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
