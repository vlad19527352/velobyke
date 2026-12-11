"""Проверка полей заявки — те же правила, что видит человек в форме."""
from __future__ import annotations

import unittest

from tests.support import valid_payload

from app.main import BODY_LIMIT, NAME_LIMIT, SUBJECT_LIMIT, validate


class ConsentTests(unittest.TestCase):
    """Согласие на обработку данных — обязательное поле."""

    def test_missing_consent_is_rejected(self):
        payload = valid_payload()
        payload.pop("consent")
        _, errors = validate(payload)
        self.assertIn("consent", errors)

    def test_false_consent_is_rejected(self):
        _, errors = validate(valid_payload(consent=False))
        self.assertIn("consent", errors)

    def test_truthy_string_is_not_consent(self):
        """Строка «true» не должна считаться согласием."""
        _, errors = validate(valid_payload(consent="true"))
        self.assertIn("consent", errors)

    def test_true_consent_passes(self):
        _, errors = validate(valid_payload(consent=True))
        self.assertEqual(errors, {})


class SubjectTests(unittest.TestCase):
    def test_empty_subject_is_rejected(self):
        for value in ["", "   "]:
            with self.subTest(value=repr(value)):
                _, errors = validate(valid_payload(subject=value))
                self.assertIn("subject", errors)

    def test_subject_is_trimmed(self):
        clean, errors = validate(valid_payload(subject="  Мойка цепи  "))
        self.assertEqual(errors, {})
        self.assertEqual(clean["subject"], "Мойка цепи")

    def test_subject_length_boundaries(self):
        _, errors = validate(valid_payload(subject="а" * SUBJECT_LIMIT))
        self.assertNotIn("subject", errors)

        _, errors = validate(valid_payload(subject="а" * (SUBJECT_LIMIT + 1)))
        self.assertIn("subject", errors)

    def test_non_string_subject_is_rejected(self):
        _, errors = validate(valid_payload(subject=None))
        self.assertIn("subject", errors)


class BodyTests(unittest.TestCase):
    def test_empty_body_is_rejected(self):
        _, errors = validate(valid_payload(body="  "))
        self.assertIn("body", errors)

    def test_body_length_boundaries(self):
        _, errors = validate(valid_payload(body="а" * BODY_LIMIT))
        self.assertNotIn("body", errors)

        _, errors = validate(valid_payload(body="а" * (BODY_LIMIT + 1)))
        self.assertIn("body", errors)


class NameTests(unittest.TestCase):
    def test_empty_name_is_rejected(self):
        _, errors = validate(valid_payload(name=""))
        self.assertIn("name", errors)

    def test_one_letter_name_is_rejected(self):
        _, errors = validate(valid_payload(name="Я"))
        self.assertIn("name", errors)

    def test_two_letters_are_allowed(self):
        _, errors = validate(valid_payload(name="Ян"))
        self.assertNotIn("name", errors)

    def test_name_without_letters_is_rejected(self):
        _, errors = validate(valid_payload(name="12"))
        self.assertIn("name", errors)

    def test_name_length_upper_boundary(self):
        _, errors = validate(valid_payload(name="а" * NAME_LIMIT))
        self.assertNotIn("name", errors)

        _, errors = validate(valid_payload(name="а" * (NAME_LIMIT + 1)))
        self.assertIn("name", errors)


class ContactTests(unittest.TestCase):
    def test_empty_contact_is_rejected(self):
        _, errors = validate(valid_payload(contact=" "))
        self.assertIn("contact", errors)

    def test_valid_phone_is_accepted(self):
        for value in ["+79991234567", "8 (999) 123-45-67", "+7 999 123 45 67"]:
            with self.subTest(value=value):
                _, errors = validate(valid_payload(contact=value))
                self.assertNotIn("contact", errors)

    def test_short_phone_is_rejected(self):
        _, errors = validate(valid_payload(contact="+799912345"))
        self.assertIn("contact", errors)

    def test_too_long_phone_is_rejected(self):
        _, errors = validate(valid_payload(contact="+7999123456789012"))
        self.assertIn("contact", errors)

    def test_valid_email_is_accepted(self):
        _, errors = validate(valid_payload(contact="name@mail.ru"))
        self.assertNotIn("contact", errors)

    def test_broken_email_is_rejected(self):
        for value in ["name@", "name@mail", "@mail.ru", "name mail@ru"]:
            with self.subTest(value=value):
                _, errors = validate(valid_payload(contact=value))
                self.assertIn("contact", errors)

    def test_letters_instead_of_phone_are_rejected(self):
        _, errors = validate(valid_payload(contact="позвоните мне"))
        self.assertIn("contact", errors)


class MultipleErrorsTests(unittest.TestCase):
    def test_empty_form_reports_every_field(self):
        _, errors = validate({})
        self.assertEqual(
            set(errors),
            {"subject", "body", "name", "contact", "consent"},
        )

    def test_clean_values_are_returned(self):
        clean, errors = validate(
            valid_payload(subject="  Мойка  ", body="  Цепь  ", name="  Иван  ")
        )
        self.assertEqual(errors, {})
        self.assertEqual(clean["subject"], "Мойка")
        self.assertEqual(clean["body"], "Цепь")
        self.assertEqual(clean["name"], "Иван")


if __name__ == "__main__":
    unittest.main()
