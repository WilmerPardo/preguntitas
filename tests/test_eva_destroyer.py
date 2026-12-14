import io
import runpy
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch, sentinel

from PIL import Image, ImageDraw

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
        client = Mock(return_value=Analysis(action="write", answer="4", explanation="", x=50, y=70))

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
                client.assert_not_called()
                self.assertTrue(app.busy)
            finally:
                ready.set()
            event, payload = app.events.get(timeout=3)
            self.assertEqual(event, "done", payload)
            client.assert_called_once_with(self.capture.image_bytes, "write")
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
                provider = Mock(return_value=Analysis(action=mode, answer="Sí", explanation="", x=99, y=900))
                provider.write_text.return_value = "Respuesta"
                for number in range(1, 4):
                    question = first_pending(controls, 1000, mode)
                    self.assertEqual(question.text, f"Pregunta {number}")
                    result = self.app["analyze_question"](provider, self.capture, mode, question)
                    base = 300 * number - 260
                    if mode == "select":
                        self.assertEqual(result.y, base + 130)
                        with Image.open(io.BytesIO(provider.call_args.args[0])) as image:
                            self.assertEqual(image.size, (400, 75))
                    else:
                        provider.write_text.assert_called_with(f"Pregunta {number}")
                        provider.assert_not_called()
                        self.assertEqual(result.y, base + 80)
                    chosen = controls.index(question.targets[-1])
                    controls[chosen] = replace(controls[chosen], answered=True)
                self.assertEqual(first_pending(controls, 1000, mode), "complete")

    def test_crop_maps_visual_answer_back_to_scaled_window(self):
        from infrastructure.windows_quiz import Control, Question

        controls = (Control("select", "", 10, 350, 30, 370), Control("select", "", 10, 390, 30, 410))
        question = Question(300, 500, "Pregunta", controls)
        provider = Mock(return_value=Analysis(action="select", answer="Opción", explanation="", x=25, y=500))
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
