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
from unittest.mock import AsyncMock, MagicMock, patch

import pymupdf
from chromadb.api.client import SharedSystemClient
from ddgs.exceptions import DDGSException
from google.genai import errors as genai_errors
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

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


class TestMcpServerTools(unittest.TestCase):
    """Valida el servidor MCP real por stdio y el comportamiento de sus herramientas."""

    def test_hacer_clic_en_opcion_uses_smooth_move_and_stderr_log(self) -> None:
        stderr_buf = io.StringIO()
        with (
            patch.object(mcp_server.pyautogui, "size", return_value=(1920, 1080)),
            patch.object(mcp_server.pyautogui, "moveTo") as mock_move,
            patch.object(mcp_server.pyautogui, "click") as mock_click,
            redirect_stderr(stderr_buf),
        ):
            result = mcp_server.hacer_clic_en_opcion(
                x=420,
                y=640,
                razonamiento="Opción B coincide con los apuntes.",
            )

        mock_move.assert_called_once_with(420, 640, duration=0.35)
        mock_click.assert_called_once_with(button="left")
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
        with patch("mcp_server.DDGS") as mock_ddgs_cls:
            mock_ddgs_cls.return_value.text.return_value = fake_results[:4]
            output = mcp_server.buscar_en_internet("Model Context Protocol")

        mock_ddgs_cls.return_value.text.assert_called_once_with(
            "Model Context Protocol", max_results=4
        )
        self.assertIn("Resultado 1", output)
        self.assertIn("https://example.com/4", output)
        self.assertNotIn("Resultado 5", output)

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
                        },
                    )

                    gemini_tools_web = agent_client.build_gemini_tools(tools_res.tools)
                    web_names = {
                        d.name for d in gemini_tools_web[0].function_declarations
                    }
                    self.assertEqual(
                        web_names,
                        {"buscar_en_internet", "hacer_clic_en_opcion"},
                    )
                    self.assertNotIn(
                        "consultar_bibliografia",
                        agent_client.build_system_instruction(include_rag=False),
                    )

                    gemini_tools_rag = agent_client.build_gemini_tools(
                        tools_res.tools, include_rag=True
                    )
                    self.assertEqual(len(gemini_tools_rag[0].function_declarations), 3)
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
