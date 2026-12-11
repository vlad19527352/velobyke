"""Разбор ответа модели: доверять на слово нельзя."""
from __future__ import annotations

import json
import unittest
from dataclasses import replace

from tests.support import settings

from app.llm import (
    CATEGORIES,
    CATEGORY_CURRENT,
    CATEGORY_NEW,
    CATEGORY_OTHER,
    SUMMARY_LIMIT,
    classify,
    extract_json,
    parse_response,
)


def answer(**fields: object) -> str:
    return json.dumps(fields, ensure_ascii=False)


class CategoryTests(unittest.TestCase):
    def test_every_known_category_is_accepted(self):
        for category in CATEGORIES:
            with self.subTest(category=category):
                result = parse_response(
                    answer(category=category, summary="Коротко", needs_review=False)
                )
                self.assertTrue(result.ok, result.error_text)
                self.assertEqual(result.category, category)

    def test_unknown_category_is_rejected(self):
        """Категория не из списка — ошибка, а не «почти подходит»."""
        for category in ["Ремонт", "новый заказ", "Доставка", ""]:
            with self.subTest(category=category):
                result = parse_response(
                    answer(category=category, summary="Коротко", needs_review=False)
                )
                self.assertFalse(result.ok)
                self.assertEqual(result.error, "unknown_category")

    def test_category_with_surrounding_spaces_is_trimmed(self):
        """Пробелы по краям не делают категорию неизвестной."""
        result = parse_response(
            answer(category=" Новый заказ ", summary="Коротко", needs_review=False)
        )
        self.assertTrue(result.ok, result.error_text)
        self.assertEqual(result.category, CATEGORY_NEW)

    def test_other_category_forces_manual_review(self):
        """Для «Другое» ручная проверка включается даже при false от модели."""
        result = parse_response(
            answer(category=CATEGORY_OTHER, summary="Смешанная тема", needs_review=False)
        )
        self.assertTrue(result.ok, result.error_text)
        self.assertTrue(result.needs_review)

    def test_new_category_keeps_model_flag(self):
        result = parse_response(
            answer(category=CATEGORY_NEW, summary="Настройка", needs_review=True)
        )
        self.assertTrue(result.ok, result.error_text)
        self.assertTrue(result.needs_review)


class ShapeTests(unittest.TestCase):
    def test_empty_response_is_rejected(self):
        for value in ["", "   "]:
            with self.subTest(value=repr(value)):
                result = parse_response(value)
                self.assertFalse(result.ok)
                self.assertEqual(result.error, "empty_response")

    def test_text_without_json_is_rejected(self):
        result = parse_response("Извините, не могу классифицировать заявку.")
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "bad_response")

    def test_broken_json_is_rejected(self):
        result = parse_response('{"category": "Новый заказ", "summary": }')
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "bad_response")

    def test_json_array_of_strings_is_rejected(self):
        result = parse_response('["Новый заказ"]')
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "bad_response")

    def test_empty_summary_is_rejected(self):
        for value in ["", "   "]:
            with self.subTest(value=repr(value)):
                result = parse_response(
                    answer(category=CATEGORY_NEW, summary=value, needs_review=False)
                )
                self.assertFalse(result.ok)
                self.assertEqual(result.error, "bad_response")

    def test_non_boolean_needs_review_is_rejected(self):
        for value in ["false", 0, None, "true"]:
            with self.subTest(value=repr(value)):
                result = parse_response(
                    answer(category=CATEGORY_NEW, summary="Коротко", needs_review=value)
                )
                self.assertFalse(result.ok)
                self.assertEqual(result.error, "bad_response")

    def test_summary_is_truncated(self):
        result = parse_response(
            answer(category=CATEGORY_NEW, summary="а" * 500, needs_review=False)
        )
        self.assertTrue(result.ok, result.error_text)
        self.assertEqual(len(result.summary), SUMMARY_LIMIT)

    def test_markdown_fence_is_tolerated(self):
        result = parse_response(
            "```json\n"
            + answer(category=CATEGORY_CURRENT, summary="Статус заказа", needs_review=False)
            + "\n```"
        )
        self.assertTrue(result.ok, result.error_text)
        self.assertEqual(result.category, CATEGORY_CURRENT)

    def test_explanation_around_json_is_tolerated(self):
        result = parse_response(
            "Вот результат: "
            + answer(category=CATEGORY_NEW, summary="Мойка", needs_review=False)
            + " — готово."
        )
        self.assertTrue(result.ok, result.error_text)


class ExtractJsonTests(unittest.TestCase):
    def test_returns_first_complete_object(self):
        self.assertEqual(extract_json('до {"a": 1} после'), '{"a": 1}')

    def test_handles_nested_objects(self):
        self.assertEqual(
            extract_json('{"a": {"b": 2}, "c": 3}'),
            '{"a": {"b": 2}, "c": 3}',
        )

    def test_braces_inside_strings_do_not_break_parsing(self):
        self.assertEqual(
            extract_json('{"summary": "цепь {скрипит}"}'),
            '{"summary": "цепь {скрипит}"}',
        )

    def test_escaped_quote_inside_string(self):
        self.assertEqual(
            extract_json('{"summary": "он сказал \\"ок\\""}'),
            '{"summary": "он сказал \\"ок\\""}',
        )

    def test_no_object_returns_none(self):
        for value in ["", "просто текст", "{незакрытый"]:
            with self.subTest(value=repr(value)):
                self.assertIsNone(extract_json(value))


class DemoModeTests(unittest.TestCase):
    """Демо-режим проходит через тот же разбор, что и живой ответ."""

    def test_demo_ok_scenario(self):
        result = classify("Настроить велосипед", "Нужна настройка", settings)
        self.assertTrue(result.ok, result.error_text)

    def test_demo_unknown_category_scenario_is_error(self):
        demo = replace(settings, demo_scenario="unknown_category")
        result = classify("Настройка", "Текст", demo)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "unknown_category")

    def test_demo_invalid_json_scenario_is_error(self):
        demo = replace(settings, demo_scenario="invalid_json")
        result = classify("Настройка", "Текст", demo)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "bad_response")

    def test_demo_other_scenario_sets_review(self):
        demo = replace(settings, demo_scenario="other")
        result = classify("Что-то", "Не по теме", demo)
        self.assertTrue(result.ok, result.error_text)
        self.assertEqual(result.category, CATEGORY_OTHER)
        self.assertTrue(result.needs_review)


if __name__ == "__main__":
    unittest.main()
