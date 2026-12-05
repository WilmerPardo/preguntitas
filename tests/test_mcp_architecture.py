import asyncio
import sys
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_DIR = Path(__file__).resolve().parent.parent


class TestMcpArchitecture(unittest.TestCase):
    def test_tools_resources_and_prompts_are_exposed(self) -> None:
        async def _check() -> tuple[set[str], set[str], set[str]]:
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(PROJECT_DIR / "mcp_server.py")],
                cwd=str(PROJECT_DIR),
            )
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    resources = await session.list_resources()
                    prompts = await session.list_prompts()
                    return (
                        {tool.name for tool in tools.tools},
                        {str(resource.uri) for resource in resources.resources},
                        {prompt.name for prompt in prompts.prompts},
                    )

        tools, resources, prompts = asyncio.run(_check())

        self.assertEqual(
            tools,
            {
                "consultar_bibliografia",
                "buscar_en_internet",
                "hacer_clic_en_opcion",
                "escribir_respuesta",
            },
        )
        self.assertEqual(
            resources,
            {
                "agent://logs/latest",
                "agent://logs/executions",
                "agent://config/environment",
                "agent://captures/latest",
            },
        )
        self.assertEqual(
            prompts,
            {"seleccion_multiple", "respuesta_escrita", "validar_respuesta"},
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
