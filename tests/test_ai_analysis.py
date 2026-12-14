import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from google.genai import errors as gemini_errors

from ai_analysis import (
    DEFAULT_GEMINI_FALLBACK_MODEL, DEFAULT_GEMINI_MODEL, analysis_for_token, provider_error_message,
)


class GeminiFallbackTests(unittest.TestCase):
    def setUp(self):
        client = self.enterContext(patch("google.genai.Client"))
        self.enterContext(patch("ai_analysis.time.sleep"))
        self.provider = analysis_for_token("fixture-gemini-key-for-testing")
        self.generate = client.return_value.models.generate_content

    def assert_used_alternate_model(self):
        self.assertEqual(
            [attempt.kwargs["model"] for attempt in self.generate.call_args_list],
            [DEFAULT_GEMINI_MODEL, DEFAULT_GEMINI_FALLBACK_MODEL],
        )

    def test_image_uses_alternate_model_if_primary_is_unavailable(self):
        self.generate.side_effect = [
            gemini_errors.ServerError(503, {}),
            SimpleNamespace(text='{"action":"select","answer":"B. 4","explanation":"","x":100,"y":200}'),
        ]
        self.assertEqual(self.provider(b"fixture image", "select").answer, "B. 4")
        self.assert_used_alternate_model()

    def test_written_answer_uses_alternate_model_after_timeout(self):
        self.generate.side_effect = [httpx.ReadTimeout("timeout"), SimpleNamespace(text="4")]
        self.assertEqual(self.provider.write_text("¿Cuánto es 2 + 2?"), "4")
        self.assert_used_alternate_model()

    def test_recent_timeout_starts_next_exercise_with_the_alternate_model(self):
        self.generate.side_effect = [
            httpx.ReadTimeout("timeout"), SimpleNamespace(text="4"),
            SimpleNamespace(text='{"action":"select","answer":"C. 6","explanation":"","x":100,"y":200}'),
        ]
        self.assertEqual(self.provider.write_text("¿Cuánto es 2 + 2?"), "4")
        self.assertEqual(self.provider(b"fixture image", "select").answer, "C. 6")
        self.assertEqual(self.generate.call_args.kwargs["model"], DEFAULT_GEMINI_FALLBACK_MODEL)
        self.assertEqual(self.generate.call_count, 3)

    def test_missing_primary_model_uses_alternate_on_activation(self):
        self.provider.client.models.get.side_effect = [gemini_errors.ClientError(404, {}), object()]
        self.provider.verify_token()
        self.generate.return_value = SimpleNamespace(text="4")
        self.assertEqual(self.provider.write_text("¿Cuánto es 2 + 2?"), "4")
        self.assertEqual(self.generate.call_args.kwargs["model"], DEFAULT_GEMINI_FALLBACK_MODEL)
        self.generate.assert_called_once()

    def test_quota_failure_surfaces_without_retry(self):
        self.generate.side_effect = gemini_errors.ClientError(429, {})
        with self.assertRaises(gemini_errors.ClientError) as raised:
            self.provider.write_text("¿Cuánto es 2 + 2?")
        self.generate.assert_called_once()
        self.assertIn("cuota", provider_error_message("Gemini", raised.exception))

    def test_provider_error_message_excludes_raw_details(self):
        secret_detail = {"message": "Detalle interno del proveedor"}
        self.assertEqual(
            provider_error_message("Gemini", gemini_errors.ServerError(503, secret_detail)),
            "Gemini está temporalmente ocupado. Inténtalo de nuevo en unos segundos.",
        )
