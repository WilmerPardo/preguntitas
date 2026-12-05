"""Pruebas unitarias y de integración MCP/RAG para el proyecto."""

from __future__ import annotations

import asyncio
import gc
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch

import pymupdf
from chromadb.api.client import SharedSystemClient
from ddgs.exceptions import DDGSException
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image, ImageDraw

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import agent_client  # noqa: E402
import mcp_server  # noqa: E402
import rag_indexer  # noqa: E402


class TestRagIndexer(unittest.TestCase):
    """Valida fragmentación e indexación incremental en ChromaDB."""

    def test_chunk_text_size_and_overlap(self) -> None:
        sample = " ".join(f"palabra{i}" for i in range(400))
        chunks = rag_indexer.chunk_text(sample, chunk_size=800, overlap=100)
        self.assertGreater(len(chunks), 2)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 800)

        # Verifica solapamiento aproximado entre bloques consecutivos.
        tail = chunks[0][-40:]
        self.assertIn(tail.split()[-1], chunks[1])

    def test_index_pdf_md_txt_and_skip_unchanged(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            try:
                tmp_path = Path(tmp)
                bib_dir = tmp_path / "bibliografia"
                chroma_dir = tmp_path / "chroma_db"
                bib_dir.mkdir()

                (bib_dir / "notas.txt").write_text(
                    "El protocolo MCP usa transporte stdio para comunicar cliente y servidor.",
                    encoding="utf-8",
                )
                (bib_dir / "guia.md").write_text(
                    "# Guía\nLa Ley de Amdahl limita la aceleración por parte secuencial.",
                    encoding="utf-8",
                )

                pdf_path = bib_dir / "tema.pdf"
                doc = pymupdf.open()
                page = doc.new_page()
                page.insert_text((72, 72), "SetProcessDPIAware evita desfases en pantallas HiDPI.")
                doc.save(pdf_path)
                doc.close()

                first = rag_indexer.index_bibliography(bib_dir, chroma_dir)
                self.assertEqual(first["indexed_files"], 3)
                self.assertEqual(first["skipped_files"], 0)
                self.assertGreaterEqual(first["chunks_added"], 3)

                second = rag_indexer.index_bibliography(bib_dir, chroma_dir)
                self.assertEqual(second["indexed_files"], 0)
                self.assertEqual(second["skipped_files"], 3)

                (bib_dir / "notas.txt").unlink()
                third = rag_indexer.index_bibliography(bib_dir, chroma_dir)
                self.assertEqual(third["deleted_sources"], 1)
            finally:
                SharedSystemClient.clear_system_cache()
                gc.collect()


class TestAgentClientHelpers(unittest.TestCase):
    """Valida conversión de coordenadas, captura y esquema Gemini."""

    def test_normalized_to_screen_pixels(self) -> None:
        self.assertEqual(
            agent_client.normalized_to_screen_pixels(0, 0, 1920, 1080),
            (0, 0),
        )
        self.assertEqual(
            agent_client.normalized_to_screen_pixels(500, 500, 1920, 1080),
            (960, 540),
        )
        self.assertEqual(
            agent_client.normalized_to_screen_pixels(1000, 1000, 1920, 1080),
            (1919, 1079),
        )
        self.assertEqual(
            agent_client.normalized_to_screen_pixels(250, 750, 2560, 1440, 100, 50),
            (740, 1130),
        )

    def test_capture_primary_screen_returns_valid_jpeg(self) -> None:
        width, height = 2560, 1440
        bgra_bytes = bytes([40, 110, 200, 255]) * (width * height)
        fake_raw = SimpleNamespace(size=(width, height), bgra=bgra_bytes)
        fake_monitor = {"left": 0, "top": 0, "width": width, "height": height}

        with patch("agent_client.mss.MSS") as mock_mss:
            ctx = mock_mss.return_value.__enter__.return_value
            ctx.monitors = [{"left": 0, "top": 0, "width": width, "height": height}, fake_monitor]
            ctx.grab.return_value = fake_raw

            capture = agent_client.capture_primary_screen()

        self.assertEqual(capture.screen_width, 2560)
        self.assertEqual(capture.screen_height, 1440)
        self.assertEqual(capture.sent_width, 1600)
        self.assertEqual(capture.sent_height, 900)
        self.assertEqual(capture.mime_type, "image/jpeg")
        self.assertTrue(capture.image_bytes.startswith(b"\xff\xd8"))

    def test_generate_with_retry_recovers_from_503(self) -> None:
        err_503 = genai_errors.ServerError(
            503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "busy"}}
        )
        ok_resp = SimpleNamespace(text="ok", function_calls=[], candidates=[])
        mock_generate = AsyncMock(side_effect=[err_503, ok_resp])
        fake_client = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=mock_generate))
        )

        with patch("agent_client.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            res = asyncio.run(
                agent_client.generate_with_retry(
                    gemini_client=fake_client,
                    model_name="gemini-3.5-flash-lite",
                    contents=[],
                    config=MagicMock(),
                    retry_delays=(0.01, 0.02),
                )
            )

        self.assertIs(res, ok_resp)
        self.assertEqual(mock_generate.await_count, 2)
        mock_sleep.assert_awaited_once_with(0.01)

    def test_process_screen_cycle_falls_back_when_primary_stays_503(self) -> None:
        err_503 = genai_errors.ServerError(
            503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "busy"}}
        )
        ok_resp = SimpleNamespace(
            text="No se detectó ninguna pregunta activa",
            function_calls=[],
            candidates=[SimpleNamespace(content=None)],
        )
        called_models: list[str] = []

        async def _fake_generate(model, contents, config):
            called_models.append(model)
            if model == "gemini-3.5-flash-lite":
                raise err_503
            return ok_resp

        fake_client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(
                    generate_content=AsyncMock(side_effect=_fake_generate)
                )
            )
        )
        fake_capture = agent_client.ScreenCapture(
            image_bytes=b"\xff\xd8test",
            mime_type="image/jpeg",
            screen_width=1920,
            screen_height=1080,
            origin_x=0,
            origin_y=0,
            sent_width=1600,
            sent_height=900,
        )

        with (
            patch("agent_client.capture_primary_screen", return_value=fake_capture),
            patch("agent_client.RETRY_DELAYS", (0.01,)),
            patch("agent_client.asyncio.sleep", new_callable=AsyncMock),
        ):
            asyncio.run(
                agent_client.process_screen_cycle(
                    session=MagicMock(),
                    gemini_client=fake_client,
                    gemini_tools=[],
                    model_name="gemini-3.5-flash-lite",
                    system_instruction="test",
                    fallback_model="gemini-4-hydrogen",
                )
            )

        self.assertEqual(
            called_models,
            ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-4-hydrogen"],
        )

    def test_rag_goes_first_and_click_outcome_ends_conversation(self) -> None:
        names = ["consultar_bibliografia", "buscar_en_internet", "hacer_clic_en_opcion"]
        tools = [
            genai_types.Tool(
                function_declarations=[genai_types.FunctionDeclaration(name=name) for name in names]
            )
        ]
        capture = agent_client.ScreenCapture(b"jpeg", "image/jpeg", 1920, 1080, 0, 0, 1280, 720)
        lookup = genai_types.FunctionCall(
            name="consultar_bibliografia", args={"consulta": "criterio de Tukey"}
        )
        click = genai_types.FunctionCall(
            name="hacer_clic_en_opcion", args={"x": 500, "y": 500, "razonamiento": "Opción B"}
        )
        sent_tool_names = []

        async def generate(**kwargs):
            turn_tools = kwargs["config"].tools
            sent_tool_names.append([d.name for tool in turn_tools for d in tool.function_declarations])
            function_call = next(function_calls, None)
            return SimpleNamespace(
                function_calls=[function_call] if function_call else [],
                candidates=[],
                text="Finalizado",
            )

        for click_result in (
            "Clic izquierdo ejecutado en (960, 540).",
            "Acción abortada por el Failsafe de PyAutoGUI.",
            TimeoutError(),
        ):
            with self.subTest(click_result=click_result):
                sent_tool_names.clear()
                function_calls = iter([lookup, click])
                session = SimpleNamespace(
                    call_tool=AsyncMock(
                        side_effect=[
                            SimpleNamespace(
                                content=[SimpleNamespace(text="Fórmula de Tukey en los apuntes")],
                                isError=False,
                            ),
                            click_result if isinstance(click_result, Exception) else SimpleNamespace(
                                content=[SimpleNamespace(text=click_result)], isError=False
                            ),
                        ],
                    )
                )
                with patch("agent_client.generate_with_retry", side_effect=generate):
                    asyncio.run(
                        agent_client._run_model_conversation(
                            session, MagicMock(), tools, "modelo", "instrucciones", capture
                        )
                    )

                self.assertEqual(sent_tool_names, [[names[0], names[2]], names])
                self.assertEqual(
                    session.call_tool.await_args_list,
                    [
                        call("consultar_bibliografia", {"consulta": "criterio de Tukey"}),
                        call("hacer_clic_en_opcion", {"x": 960, "y": 540, "razonamiento": "Opción B"}),
                    ],
                )

    def test_clear_answer_can_click_on_first_turn_with_local_mode_enabled(self) -> None:
        tools = [
            genai_types.Tool(function_declarations=[
                genai_types.FunctionDeclaration(name=name)
                for name in ("consultar_bibliografia", "buscar_en_internet", "hacer_clic_en_opcion")
            ])
        ]
        capture = agent_client.ScreenCapture(b"jpeg", "image/jpeg", 1920, 1080, 0, 0, 1600, 900)
        click = genai_types.FunctionCall(
            name="hacer_clic_en_opcion", args={"x": 200, "y": 500, "razonamiento": "Opción B"}
        )
        session = SimpleNamespace(
            call_tool=AsyncMock(return_value=SimpleNamespace(content=[], isError=False))
        )

        async def generate(**kwargs):
            declarations = kwargs["config"].tools[0].function_declarations
            self.assertEqual(
                [declaration.name for declaration in declarations],
                ["consultar_bibliografia", "hacer_clic_en_opcion"],
            )
            return SimpleNamespace(candidates=[], function_calls=[click])

        with patch("agent_client.generate_with_retry", side_effect=generate) as mock_generate:
            asyncio.run(
                agent_client._run_model_conversation(
                    session, MagicMock(), tools, "modelo", "instrucciones", capture
                )
            )

        mock_generate.assert_awaited_once()
        session.call_tool.assert_awaited_once_with(
            "hacer_clic_en_opcion", {"x": 384, "y": 540, "razonamiento": "Opción B"}
        )

    def test_incomplete_answer_and_invalid_coordinates_are_corrected_in_one_cycle(self) -> None:
        capture = agent_client.ScreenCapture(b"jpeg", "image/jpeg", 1920, 1080, 0, 0, 1600, 900)
        session = SimpleNamespace(
            call_tool=AsyncMock(return_value=SimpleNamespace(content=[], isError=False))
        )
        responses = [
            SimpleNamespace(candidates=[], function_calls=[], text="Es la opción B."),
            SimpleNamespace(
                candidates=[],
                function_calls=[
                    genai_types.FunctionCall(
                        name="hacer_clic_en_opcion",
                        args={"x": 1200, "y": 500, "razonamiento": "Opción B"},
                    )
                ],
            ),
            SimpleNamespace(
                candidates=[],
                function_calls=[
                    genai_types.FunctionCall(
                        name="hacer_clic_en_opcion",
                        args={"x": 25, "y": 500, "razonamiento": "Opción B"},
                    )
                ],
            ),
        ]

        with patch("agent_client.generate_with_retry", side_effect=responses) as generate:
            asyncio.run(
                agent_client._run_model_conversation(
                    session, MagicMock(), [], "modelo", "instrucciones", capture
                )
            )

        self.assertEqual(generate.await_count, 3)
        session.call_tool.assert_awaited_once_with(
            "hacer_clic_en_opcion", {"x": 48, "y": 540, "razonamiento": "Opción B"}
        )

    def test_gemini_timeout_skips_extra_primary_retries(self) -> None:
        async def slow_model(**kwargs):
            await asyncio.Event().wait()

        generate = AsyncMock(side_effect=slow_model)
        fake_client = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate))
        )
        with patch("agent_client.GEMINI_TIMEOUT", 0.01), self.assertRaises(TimeoutError):
            asyncio.run(agent_client.generate_with_retry(fake_client, "modelo", [], MagicMock()))
        generate.assert_awaited_once()

    def test_aligns_click_to_control_in_the_same_row(self) -> None:
        image = Image.new("RGB", (1600, 900), "white")
        draw = ImageDraw.Draw(image)
        for y in (300, 374, 448):
            draw.ellipse((122, y - 12, 146, y + 12), outline="black", width=3)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=85)
        capture = agent_client.ScreenCapture(
            buffer.getvalue(), "image/jpeg", 1600, 900, 0, 0, 1600, 900
        )

        result = agent_client._log_tool_step(
            "hacer_clic_en_opcion",
            {"x": 156, "y": 414, "razonamiento": "Opción B", "tipo_objetivo": "control"},
            capture,
        )

        self.assertEqual(result, {"x": 134, "y": 374, "razonamiento": "Opción B"})


class TestMcpServerTools(unittest.TestCase):
    """Valida el servidor MCP real por stdio y el comportamiento de sus herramientas."""

    def test_hacer_clic_en_opcion_uses_smooth_move_and_stderr_log(self) -> None:
        stderr_buf = io.StringIO()
        with (
            patch.object(mcp_server.pyautogui, "size", return_value=(1920, 1080)),
            patch.object(mcp_server.pyautogui, "position", return_value=(0, 0)),
            patch.object(mcp_server.pyautogui, "moveTo") as mock_move,
            patch.object(mcp_server.pyautogui, "click") as mock_click,
            redirect_stderr(stderr_buf),
        ):
            result = mcp_server.hacer_clic_en_opcion(
                x=420,
                y=640,
                razonamiento="Opción B coincide con los apuntes.",
            )

        mock_move.assert_called_once()
        self.assertEqual(mock_move.call_args.args, (420, 640))
        movement = mock_move.call_args.kwargs
        self.assertAlmostEqual(movement["duration"], 0.255, places=3)
        self.assertIs(movement["tween"], mcp_server.pyautogui.easeInOutQuad)
        self.assertFalse(movement["_pause"])
        mock_click.assert_called_once_with(x=420, y=640, button="left", _pause=False)
        self.assertIn("(420, 640)", result)
        self.assertIn("Opción B coincide con los apuntes.", stderr_buf.getvalue())

    def test_buscar_en_internet_formats_top_4_results(self) -> None:
        fake_results = [
            {
                "title": f"Resultado {i}",
                "body": f"Fragmento {i}",
                "href": f"https://example.com/{i}",
            }
            for i in range(1, 6)
        ]
        fake_results[4]["href"] = "https://scikit-learn.org/stable/user_guide.html"
        with patch("mcp_server.DDGS") as mock_ddgs_cls:
            mock_ddgs_cls.return_value.text.return_value = fake_results
            output = mcp_server.buscar_en_internet("Model Context Protocol")

        mock_ddgs_cls.return_value.text.assert_called_once_with(
            "Model Context Protocol", max_results=8, backend="yahoo,bing"
        )
        self.assertIn("[Web 1] Resultado 5", output)
        self.assertIn("Resultado 1", output)
        self.assertNotIn("Resultado 4", output)

    def test_buscar_en_internet_falls_back_to_auto(self) -> None:
        fallback_results = [{"title": "Respaldo", "url": "https://example.com"}]
        for primary_result in ([], DDGSException("Error temporal")):
            with self.subTest(primary_result=primary_result), patch("mcp_server.DDGS") as ddgs:
                search = ddgs.return_value.text
                search.side_effect = [primary_result, fallback_results]
                output = mcp_server.buscar_en_internet("consulta de prueba")

                self.assertEqual(
                    search.call_args_list,
                    [
                        call("consulta de prueba", max_results=8, backend="yahoo,bing"),
                        call("consulta de prueba", max_results=8, backend="auto"),
                    ],
                )
                self.assertIn("https://example.com", output)

    def test_buscar_en_internet_handles_no_results_exception(self) -> None:
        with patch("mcp_server.DDGS") as mock_ddgs_cls:
            mock_ddgs_cls.return_value.text.side_effect = DDGSException("No results found.")
            output = mcp_server.buscar_en_internet("consulta sin resultados")

        self.assertEqual(output, "No se encontraron resultados en internet para esa consulta.")

    def test_mcp_stdio_roundtrip_tools(self) -> None:
        async def _run() -> None:
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(PROJECT_DIR / "mcp_server.py")],
                cwd=str(PROJECT_DIR),
            )
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools_res = await session.list_tools()
                    names = {t.name for t in tools_res.tools}
                    self.assertEqual(
                        names,
                        {
                            "consultar_bibliografia",
                            "buscar_en_internet",
                            "hacer_clic_en_opcion",
                            "escribir_respuesta",
                        },
                    )

                    gemini_tools_web = agent_client.build_gemini_tools(tools_res.tools)
                    web_names = {
                        d.name for d in gemini_tools_web[0].function_declarations
                    }
                    self.assertEqual(
                        web_names,
                        {"buscar_en_internet", "hacer_clic_en_opcion", "escribir_respuesta"},
                    )
                    self.assertNotIn(
                        "consultar_bibliografia",
                        agent_client.build_system_instruction(include_rag=False),
                    )

                    gemini_tools_rag = agent_client.build_gemini_tools(
                        tools_res.tools, include_rag=True
                    )
                    self.assertEqual(len(gemini_tools_rag[0].function_declarations), 4)
                    self.assertIn(
                        "consultar_bibliografia",
                        agent_client.build_system_instruction(include_rag=True),
                    )

                    rag_res = await session.call_tool(
                        "consultar_bibliografia",
                        {"consulta": "SetProcessDPIAware escalado DPI Windows"},
                    )
                    rag_text = agent_client._extract_mcp_result_text(rag_res)
                    self.assertIn("apuntes_prueba.txt", rag_text)
                    self.assertIn("SetProcessDPIAware", rag_text)

                    oob_res = await session.call_tool(
                        "hacer_clic_en_opcion",
                        {"x": -10, "y": -10, "razonamiento": "Prueba de límites"},
                    )
                    oob_text = agent_client._extract_mcp_result_text(oob_res)
                    self.assertIn("fuera de los límites", oob_text)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main(verbosity=2)
