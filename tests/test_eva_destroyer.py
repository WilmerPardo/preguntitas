import io
import runpy
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch, sentinel

from PIL import Image, ImageDraw

from ai_analysis import Candidate
from domain.models import ScreenCapture
from premium_protocol import Analysis


@unittest.skipUnless(sys.platform == "win32", "EvaDestroyer usa los atajos de Windows")
class EvaDestroyerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = runpy.run_path(str(Path(__file__).resolve().parents[1] / "preguntitas.pyw"))
        cls.scope = cls.app["EvaDestroyer"].__init__.__globals__
        with io.BytesIO() as buffer:
            Image.new("RGB", (400, 500), "white").save(buffer, "JPEG")
            cls.capture = ScreenCapture(buffer.getvalue(), "image/jpeg", 800, 1000, 20, 70, 400, 500)

    def test_first_shortcut_captures_before_the_provider_finishes_loading(self):
        ready = Event()
        captured = Event()
        client = Mock()
        client.predict.return_value = Candidate(
            action="write", answer="4", explanation="", x=50, y=70, question="2+2", uncertain=False,
        )

        def load(_):
            self.assertTrue(ready.wait(3))
            return client

        def capture(**kwargs):
            captured.set()
            return self.capture

        app = self.app["EvaDestroyer"].__new__(self.app["EvaDestroyer"])
        app.license = self.app["LocalLicense"]("user", 1, 5, "test")
        app.hotkeys_enabled, app.busy = True, False
        app.events, app.stop = self.app["SimpleQueue"](), Event()
        app.capture = Mock(capture_primary=capture)
        app.tray, app.feedback, app.vault, app.apply_answer = Mock(), Mock(), Mock(), Mock()
        window = Mock()
        window.belongs_to_app.return_value = False
        with patch.dict(self.scope, analysis_for_token=load, locate_question=Mock(return_value=None)), \
                patch.object(self.app["Window"], "foreground", return_value=window):
            try:
                app.provider = self.app["prepare_provider"]("token")
                app.on_hotkey("write")
                self.assertTrue(captured.wait(1))
                client.predict.assert_not_called()
                self.assertTrue(app.busy)
            finally:
                ready.set()
            event, payload = app.events.get(timeout=3)
            self.assertEqual(event, "done", payload)
            self.assertEqual(client.predict.call_count, 2)
            self.assertEqual(client.predict.call_args.args[:2], ("write", self.capture.image_bytes))
            self.assertEqual(app.vault.save.call_args.args[0].remaining, 4)
            app.vault.save.assert_called_once()
            app.apply_answer.assert_called_once()

    def test_three_questions_follow_their_screen_position_and_skip_answered_ones(self):
        from infrastructure.windows_quiz import Control, first_pending

        for mode in ("write", "select"):
            with self.subTest(mode=mode):
                controls = []
                for number in (3, 1, 2):
                    y = 300 * number - 260
                    controls.append(Control("text", f"{number}. Pregunta {number}", 5, y, 300, y + 30))
                    if mode == "write":
                        controls.append(Control(mode, "Tu respuesta", 10, y + 60, 310, y + 100))
                    else:
                        controls.append(Control(mode, "B. Sí", 10, y + 120, 70, y + 140))
                        controls.append(Control(mode, "A. No", 10, y + 60, 70, y + 80))
                provider = Mock()
                provider.predict.return_value = Candidate(
                    action=mode, answer="Sí", explanation="", x=99, y=900, question="Pregunta", uncertain=False,
                )
                for number in range(1, 4):
                    question = first_pending(controls, 1000, mode)
                    self.assertEqual(question.text, f"Pregunta {number}")
                    result = self.app["analyze_question"](provider, self.capture, mode, question)
                    base = 300 * number - 260
                    if mode == "select":
                        self.assertEqual(result.y, base + 130)
                        with Image.open(io.BytesIO(provider.predict.call_args.args[1])) as image:
                            self.assertEqual(image.size, (400, 75))
                    else:
                        self.assertIsNone(provider.predict.call_args.args[1])
                        self.assertIn(f"Pregunta {number}", provider.predict.call_args.args[3])
                        self.assertEqual(result.y, base + 80)
                    chosen = controls.index(question.targets[-1])
                    controls[chosen] = replace(controls[chosen], answered=True)
                self.assertEqual(first_pending(controls, 1000, mode), "complete")

    def test_crop_maps_visual_answer_back_to_scaled_window(self):
        from infrastructure.windows_quiz import Control, Question

        controls = (Control("select", "", 10, 350, 30, 370), Control("select", "", 10, 390, 30, 410))
        question = Question(300, 500, "Pregunta", controls)
        provider = Mock()
        provider.predict.return_value = Candidate(
            action="select", answer="Opción", explanation="", x=25, y=500, question="Pregunta", uncertain=False,
        )
        with patch.dict(self.scope, locate_answer=Mock(return_value=(25, 500))):
            result = self.app["analyze_question"](provider, self.capture, "select", question)
        self.assertEqual((result.x, result.y), (25, 400))
        self.assertEqual(self.app["target_pixel"](self.capture, result.x, result.y), self.app["Point"](40, 470))

    def test_partial_accessibility_data_cannot_skip_first_question(self):
        from infrastructure.windows_quiz import Control, first_pending

        controls = [
            Control("text", "Pregunta 1", 0, 10, 200, 50),
            Control("text", "Pregunta 2", 0, 200, 200, 250),
            Control("write", "Tu respuesta", 0, 300, 200, 350),
        ]
        self.assertIsNone(first_pending(controls, 1000, "write"))

    def test_uncertain_review_never_clicks_or_charges(self):
        from concurrent.futures import Future

        app = self.app["EvaDestroyer"].__new__(self.app["EvaDestroyer"])
        app.license = self.app["LocalLicense"]("user", 1, 5, "test")
        app.hotkeys_enabled, app.busy = True, False
        app.events, app.stop = self.app["SimpleQueue"](), Event()
        app.capture = Mock()
        app.capture.capture_primary.return_value = self.capture
        app.tray, app.feedback, app.vault, app.apply_answer = Mock(), Mock(), Mock(), Mock()
        app.provider = Future()
        app.provider.set_result(Mock())
        window = Mock()
        window.belongs_to_app.return_value = False
        result = Analysis(action="none", answer="", explanation="Duda", x=None, y=None)
        with patch.dict(self.scope, locate_question=Mock(return_value=None), review_exercise=Mock(return_value=result)), \
                patch.object(self.app["Window"], "foreground", return_value=window):
            app.on_hotkey("select")
            event, payload = app.events.get(timeout=3)
        self.assertEqual(event, "done", payload)
        self.assertEqual(payload[1][0].remaining, 5)
        self.assertTrue(payload[1][2])
        app.vault.save.assert_not_called()
        app.apply_answer.assert_not_called()

    def test_unconfirmed_or_ambiguous_label_does_not_use_raw_coordinates(self):
        from infrastructure.windows_quiz import Control, Question

        result = Analysis(action="select", answer="3", explanation="", x=25, y=500)
        controls = (Control("select", "A. 3", 10, 350, 30, 370), Control("select", "B. 3", 10, 390, 30, 410))
        with patch.dict(self.scope, review_exercise=Mock(return_value=result), locate_answer=Mock(return_value=None)):
            for question in (Question(300, 500, "Pregunta", controls), None):
                self.assertEqual(self.app["analyze_question"](Mock(), self.capture, "select", question).action, "none")

    def test_windows_selection_state_requires_same_label_and_position(self):
        from infrastructure.windows_quiz import Control, selection_state

        control = Control("select", "A. −3", 10, 350, 30, 370, answered=True)
        with patch("infrastructure.windows_quiz.scan_controls", return_value=[control]):
            self.assertTrue(selection_state(1, self.capture, "-3", 25, 360))
            self.assertFalse(selection_state(1, self.capture, "3", 25, 360))
            self.assertIsNone(selection_state(1, self.capture, "-3", 25, 400))

    def test_ocr_line_geometry_rejects_a_different_row_or_sign(self):
        from types import SimpleNamespace
        from infrastructure.windows_ocr import confirmed_line

        box = SimpleNamespace(x=40, y=90, height=20, width=20)
        line = SimpleNamespace(text="A. −3", words=[SimpleNamespace(bounding_rect=box)])
        self.assertEqual(confirmed_line([line], self.capture, "-3", 25, 200), (25, 200))
        self.assertIsNone(confirmed_line([line], self.capture, "3", 25, 200))
        self.assertIsNone(confirmed_line([line], self.capture, "-3", 25, 400))
        self.assertIsNone(confirmed_line([line, line], self.capture, "-3", 25, 200))

    def test_visual_reference_does_not_use_text_only_mode(self):
        from infrastructure.windows_quiz import Control, first_pending

        controls = [Control("text", "1. Interpreta el gráfico", 0, 50, 400, 75),
                    Control("write", "Tu respuesta", 10, 300, 310, 340)]
        question = first_pending(controls, 1000, "write")
        self.assertEqual(question.text, "")
        self.assertEqual(question.bottom, 346)

    def test_post_click_mismatch_warns_without_a_second_click(self):
        app = self.app["EvaDestroyer"].__new__(self.app["EvaDestroyer"])
        app.stop, app.capture, app.actions = Event(), Mock(), Mock()
        app.capture.capture_primary.return_value = self.capture
        app.actions.click.return_value = "Clic izquierdo ejecutado en (20, 30)."
        window = Mock()
        result = Analysis(action="select", answer="A. 3", explanation="", x=25, y=500)
        with patch.object(self.app["Window"], "foreground", return_value=window), \
                patch.dict(self.scope, selection_state=Mock(return_value=False)):
            with self.assertRaisesRegex(ValueError, "no confirmó"):
                app.apply_answer(window, self.capture, "select", result)
        app.actions.click.assert_called_once()

    def test_changed_question_blocks_click_even_when_radio_button_is_unchanged(self):
        from infrastructure.windows_quiz import Control, Question

        app = self.app["EvaDestroyer"].__new__(self.app["EvaDestroyer"])
        app.stop, app.capture, app.actions = Event(), Mock(), Mock()
        image = Image.new("RGB", (400, 500), "white")
        ImageDraw.Draw(image).rectangle((200, 155, 260, 170), fill="black")
        with io.BytesIO() as buffer:
            image.save(buffer, "JPEG")
            app.capture.capture_primary.return_value = replace(self.capture, image_bytes=buffer.getvalue())
        question = Question(300, 510, "Test", (Control("select", "A. 3", 10, 490, 30, 510),))
        result = Analysis(action="select", answer="A. 3", explanation="", x=25, y=500)
        window = Mock()
        with patch.object(self.app["Window"], "foreground", return_value=window):
            with self.assertRaisesRegex(ValueError, "pregunta cambió"):
                app.apply_answer(window, self.capture, "select", result, question)
        app.actions.click.assert_not_called()

    def test_completed_quiz_stops_before_contacting_provider(self):
        from infrastructure import windows_quiz

        controls = [
            windows_quiz.Control("text", "1. Ejercicio", 0, 10, 500, 50),
            windows_quiz.Control("write", "Tu respuesta", 0, 70, 500, 120, answered=True),
        ]
        with patch.object(windows_quiz, "read_controls", return_value=controls):
            with self.assertRaisesRegex(ValueError, "Ya respondiste"):
                windows_quiz.locate_question(1, self.capture, "write")

    def test_hiding_the_panel_resumes_shortcuts_from_either_form(self):
        for route in ("settings", "recharge"):
            with self.subTest(route=route):
                controller = self.app["EvaDestroyer"].__new__(self.app["EvaDestroyer"])
                controller.route = route
                controller.root = Mock()
                controller.provider = sentinel.provider
                controller.update_hotkeys = Mock()
                controller.hotkeys_enabled = False

                controller.hide()

                controller.root.withdraw.assert_called_once_with()
                controller.update_hotkeys.assert_called_once_with("resume")
                self.assertTrue(controller.hotkeys_enabled)

    def test_slow_accessibility_scan_falls_back_without_starting_another_scan(self):
        from infrastructure import windows_quiz

        finished = Event()
        release = Event()

        def blocked_scan(*args):
            try:
                release.wait(2)
                return []
            finally:
                finished.set()

        capture = Mock(screen_height=1000)
        with patch.object(windows_quiz, "read_controls", side_effect=blocked_scan) as scan:
            try:
                self.assertIsNone(windows_quiz.locate_question(1, capture, "write"))
                self.assertIsNone(windows_quiz.locate_question(1, capture, "select"))
                scan.assert_called_once()
            finally:
                release.set()
                self.assertTrue(finished.wait(2))

    def test_blinking_caret_allows_paste_and_a_changed_control_blocks_action(self):
        def capture(image):
            with io.BytesIO() as buffer:
                image.save(buffer, "JPEG", quality=85)
                return ScreenCapture(buffer.getvalue(), "image/jpeg", 100, 100, 0, 0, 100, 100)

        empty = Image.new("RGB", (100, 100), "white")
        caret = empty.copy()
        ImageDraw.Draw(caret).line((50, 40, 50, 59), fill="black")
        changed = empty.copy()
        ImageDraw.Draw(changed).rectangle((46, 46, 54, 54), fill="black")
        same_target = self.app["target_unchanged"]

        self.assertTrue(same_target(capture(empty), capture(caret), 500, 500, "write"))
        self.assertFalse(same_target(capture(empty), capture(changed), 500, 500, "write"))
        self.assertFalse(same_target(capture(empty), capture(changed), 500, 500, "select"))
