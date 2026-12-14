import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ai_analysis import Candidate, GEMINI_REVIEW_MODEL, OPENAI_REVIEW_MODEL, analysis_for_token
from application.review import review_exercise
from domain.answers import matching_option, same_option
from infrastructure.study_notes import relevant_notes


def vote(answer="B. 4", *, question="2+2", action="select", uncertain=False, y=500):
    return Candidate(
        action=action, answer=answer, explanation="", question=question, uncertain=uncertain,
        x=100 if action != "none" else None, y=y if action != "none" else None,
    )


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.notes = self.enterContext(patch("application.review.relevant_notes", return_value=""))

    def select(self, *votes, anchored=True):
        self.provider.predict.side_effect = votes
        return review_exercise(self.provider, "select", image=b"question", text="", anchored=anchored)

    def test_second_opinion_uses_notes_without_seeing_first_vote(self):
        self.notes.return_value = "Suma de enteros"
        result = self.select(vote(), vote("4"))
        self.assertEqual(result.answer, "4")
        first, second = self.provider.predict.call_args_list
        self.assertNotEqual(first.args[2], second.args[2])
        self.assertEqual(json.loads(first.args[3]), {})
        self.assertEqual(json.loads(second.args[3]), {"apuntes": "Suma de enteros"})
        self.notes.assert_called_once_with("2+2")
        self.assertFalse(second.kwargs["expert"])

    def test_expert_can_correct_a_disagreement(self):
        result = self.select(vote("A. -4"), vote(), vote())
        self.assertEqual(result.answer, "B. 4")
        calls = self.provider.predict.call_args_list
        self.assertEqual([call.kwargs["expert"] for call in calls], [False, False, True])
        self.assertEqual(json.loads(calls[2].args[3])["propuestas"], ["A. -4", "B. 4"])

    def test_one_uncertain_vote_requires_expert_even_with_same_text(self):
        self.assertEqual(self.select(vote(uncertain=True), vote(), vote()).answer, "B. 4")
        self.assertEqual(self.provider.predict.call_count, 3)

    def test_unresolved_disagreement_and_expert_doubt_stop(self):
        for third in (vote("C. 2"), vote(uncertain=True), vote("", action="none"), vote(action="write")):
            result = self.select(vote("A. -4"), vote(), third)
            self.assertEqual(result.action, "none")
            self.assertIsNone(result.x)
            self.assertIsNone(result.y)

    def test_missing_question_stops_after_two_abstentions(self):
        absent = vote("", action="none")
        self.assertEqual(self.select(absent, absent).action, "none")
        self.assertEqual(self.provider.predict.call_count, 2)

    def test_full_window_requires_same_question_and_target(self):
        self.assertEqual(self.select(vote(), vote(y=800), vote(y=200), anchored=False).action, "none")
        self.assertEqual(self.select(
            vote(), vote(question="1+3"), vote(question="4+0"), anchored=False,
        ).action, "none")

    def test_open_answers_allow_expert_to_confirm_equivalent_phrasing(self):
        self.provider.predict.side_effect = [
            vote("Cuatro", action="write"), vote("4", action="write"), vote("4", action="write"),
        ]
        result = review_exercise(self.provider, "write", image=None, text="2+2", anchored=True)
        self.assertEqual(result.answer, "4")
        self.assertIsNone(self.provider.predict.call_args.args[1])
        self.assertIn("2+2", self.provider.predict.call_args.args[3])

    def test_unavailable_expert_never_silently_accepts_a_disputed_vote(self):
        with self.assertRaises(TimeoutError):
            self.select(vote("A. -4"), vote(), TimeoutError())

    def test_gemini_uses_the_review_model_only_for_doubt(self):
        client = self.enterContext(patch("google.genai.Client")).return_value
        provider = analysis_for_token("fixture-gemini-key-for-testing")
        generate = client.models.generate_content
        generate.side_effect = [
            SimpleNamespace(text=item.model_dump_json()) for item in (vote("A. -4"), vote(), vote())
        ]
        result = review_exercise(provider, "select", image=b"image", text="", anchored=True)
        self.assertEqual(result.answer, "B. 4")
        self.assertEqual([call.kwargs["model"] for call in generate.call_args_list],
                         [provider.model, provider.model, GEMINI_REVIEW_MODEL])

    def test_openai_does_not_send_an_image_in_text_mode(self):
        client = self.enterContext(patch("openai.OpenAI")).return_value
        provider = analysis_for_token("sk-fixture-openai-key-for-testing")
        client.responses.parse.return_value.output_parsed = vote("4", action="write")
        provider.predict("write", None, "instructions", "data", expert=True)
        args = client.responses.parse.call_args.kwargs
        self.assertEqual(args["model"], OPENAI_REVIEW_MODEL)
        self.assertEqual(args["input"][0]["content"], [{"type": "input_text", "text": "data"}])
        self.assertFalse(args["store"])


class LabelTests(unittest.TestCase):
    def test_preserves_signs_inequalities_exponents_units_and_accents(self):
        for a, b in (("3", "−3"), ("x < y", "x > y"), ("x²", "x2"), ("mW", "MW"), ("si", "sí")):
            self.assertFalse(same_option(a, b))
            self.assertEqual(matching_option(a, [b, a]), 1)
        self.assertTrue(same_option("A. −3", " -3 "))

    def test_duplicate_or_conflicting_letter_is_ambiguous(self):
        self.assertIsNone(matching_option("B. Cuatro", ["A. Cuatro", "B. Cinco"]))
        self.assertIsNone(matching_option("Cuatro", ["A. Cuatro", "B. Cuatro"]))
        self.assertEqual(matching_option("b) Cuatro", ["A. Cuatro", "B. Cuatro"]), 1)


class NotesTests(unittest.TestCase):
    def test_only_relevant_text_files_are_sent_with_a_length_limit(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "ignorar.env").write_text("Entropía SECRETO", encoding="utf-8")
            (folder / "ruido.md").write_text("Conceptos de arquitectura", encoding="utf-8")
            (folder / "tema.txt").write_text("Índice de Gini. Impureza de un nodo.", encoding="utf-8")
            (folder / "tema.md").write_text("Entropía de Shannon", encoding="utf-8")
            (folder / "binario.txt").write_bytes(b"\xff")
            (folder / "largo.txt").write_text("Gini " * 110000, encoding="utf-8")
            result = relevant_notes("¿Qué es la entropia?", (folder,))
            self.assertEqual(result, "Entropía de Shannon")
            self.assertEqual(relevant_notes("Gini", (folder,)), "Índice de Gini. Impureza de un nodo.")
            self.assertFalse(relevant_notes("¿Cuál es la correcta?", (folder,)))
            self.assertFalse(relevant_notes("texto", (folder / "ausente",)))

    def test_bundled_notes_are_available_without_an_index(self):
        folder = Path(__file__).resolve().parents[1] / "bibliografia"
        notes = relevant_notes("¿Qué medida de tendencia central es robusta frente a valores atípicos?", (folder,))
        self.assertIn("Mediana", notes)
        self.assertLessEqual(len(notes), 2400)
