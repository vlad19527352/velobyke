"""Перенаправление HTTP на HTTPS в самих страницах.

nginx на хостинге отдаёт index.html и admin.html напрямую, минуя
Passenger, поэтому middleware до них не достаёт. Редирект продублирован
скриптом в <head> — он срабатывает до отрисовки и сохраняет путь.
"""
from __future__ import annotations

import unittest

from tests.support import PROJECT_ROOT

PAGES = ["index.html", "admin.html"]


class HttpsRedirectInPagesTests(unittest.TestCase):
    def read(self, name: str) -> str:
        return (PROJECT_ROOT / name).read_text(encoding="utf-8")

    def test_script_is_in_head(self):
        for page in PAGES:
            with self.subTest(page=page):
                html = self.read(page)
                head = html.split("</head>")[0]
                self.assertIn('location.protocol === "http:"', head)
                self.assertIn("location.replace", head)

    def test_script_runs_before_styles(self):
        # Скрипт должен стоять до подключения CSS, иначе страница
        # успеет отрисоваться по http.
        for page in PAGES:
            with self.subTest(page=page):
                html = self.read(page)
                self.assertLess(
                    html.index('location.protocol === "http:"'),
                    html.index("<link rel=\"stylesheet\""),
                )

    def test_redirect_keeps_path_and_query(self):
        for page in PAGES:
            with self.subTest(page=page):
                html = self.read(page)
                self.assertIn("location.pathname", html)
                self.assertIn("location.search", html)

    def test_redirect_does_not_hardcode_domain(self):
        # Домен берётся из location.host: страница работает и на localhost.
        for page in PAGES:
            with self.subTest(page=page):
                html = self.read(page)
                self.assertNotIn("https://xn--80aeamwjrexmd4d", html)
                self.assertIn("location.host", html)


if __name__ == "__main__":
    unittest.main()
