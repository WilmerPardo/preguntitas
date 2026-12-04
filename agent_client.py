"""Cliente visual en segundo plano con atajo global, captura de pantalla, Gemini y MCP."""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import io
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Compensación obligatoria de DPI en Windows antes de inicializar librerías de captura/GUI.
if os.name == "nt":
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception as exc:  # pragma: no cover - solo entornos sin user32
        print(f"[Aviso] No se pudo activar DPI awareness: {exc}")

from dotenv import load_dotenv  # noqa: E402
from google import genai  # noqa: E402
from google.genai import errors as genai_errors  # noqa: E402
from google.genai import types  # noqa: E402
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402
import mss  # noqa: E402
from PIL import Image  # noqa: E402
from pynput import keyboard  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parent
SERVER_SCRIPT = PROJECT_DIR / "mcp_server.py"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-4-hydrogen"
HOTKEY_COMBO = "<ctrl>+<shift>+<space>"
MAX_IMAGE_WIDTH = 1600
MAX_AGENT_TURNS = 8
TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}
RETRY_DELAYS = (1.5, 3.5, 6.0)

SYSTEM_INSTRUCTION_TEMPLATE = """Eres un asistente visual de escritorio que ayuda a responder preguntas visibles en pantalla.

Analiza cuidadosamente la captura de pantalla proporcionada y sigue estas reglas estrictas:

1. Si NO hay ninguna pregunta de opción múltiple ni consulta activa visible en pantalla, NO llames a ninguna herramienta de clic y responde exactamente con el texto:
No se detectó ninguna pregunta activa

2. Si detectas una pregunta visible en pantalla:
{research_steps}
   c) Cuando estés seguro de la respuesta correcta, localiza visualmente el radio-button o el centro del texto de la opción elegida usando coordenadas normalizadas `[ymin, xmin, ymax, xmax]` en escala `0-1000`.
   d) Llama UNA sola vez a `hacer_clic_en_opcion` pasando:
      - `x`: coordenada horizontal normalizada `0-1000` (`round((xmin + xmax) / 2)`, donde `0` es el borde izquierdo y `1000` el borde derecho).
      - `y`: coordenada vertical normalizada `0-1000` (`round((ymin + ymax) / 2)`, donde `0` es el borde superior y `1000` el borde inferior).
      - `razonamiento`: la opción elegida (por ejemplo, `"Opción B"`) y una explicación breve del porqué.
   e) IMPORTANTE: Nunca intentes calcular píxeles reales; proporciona siempre `x` e `y` en escala normalizada `0-1000` (el cliente realiza la conversión exacta a píxeles de pantalla).
   f) Tras ejecutar el clic, responde en texto breve confirmando la opción elegida.
"""


def build_system_instruction(include_rag: bool = False) -> str:
    """Construye la instrucción del sistema según si se usa RAG local o solo internet."""
    if include_rag:
        research_steps = (
            "   a) Llama PRIMERO a `consultar_bibliografia` con los conceptos clave de la "
            "pregunta para buscar en los apuntes locales.\n"
            "   b) Si la bibliografía local no contiene información suficiente o no da certeza "
            "total, llama a `buscar_en_internet` para verificar la respuesta correcta."
        )
    else:
        research_steps = (
            "   a) Llama PRIMERO a `buscar_en_internet` con los conceptos clave de la "
            "pregunta para investigar y confirmar la respuesta correcta antes de hacer clic."
        )
    return SYSTEM_INSTRUCTION_TEMPLATE.format(research_steps=research_steps)


@dataclass(frozen=True)
class ScreenCapture:
    """Captura de pantalla codificada y metadatos de resolución real del monitor."""

    image_bytes: bytes
    mime_type: str
    screen_width: int
    screen_height: int
    origin_x: int
    origin_y: int
    sent_width: int
    sent_height: int


def normalized_to_screen_pixels(
    norm_x: float,
    norm_y: float,
    screen_width: int,
    screen_height: int,
    origin_x: int = 0,
    origin_y: int = 0,
) -> tuple[int, int]:
    """Convierte coordenadas normalizadas [0, 1000] a píxeles absolutos de pantalla."""
    if screen_width <= 0 or screen_height <= 0:
        raise ValueError("Las dimensiones de pantalla deben ser positivas.")

    clamped_x = max(0.0, min(1000.0, float(norm_x)))
    clamped_y = max(0.0, min(1000.0, float(norm_y)))

    rel_x = round((clamped_x / 1000.0) * screen_width)
    rel_y = round((clamped_y / 1000.0) * screen_height)

    pixel_x = origin_x + min(max(rel_x, 0), screen_width - 1)
    pixel_y = origin_y + min(max(rel_y, 0), screen_height - 1)
    return pixel_x, pixel_y


def capture_primary_screen(max_width: int = MAX_IMAGE_WIDTH) -> ScreenCapture:
    """Captura el monitor principal con mss y optimiza la imagen en memoria."""
    with mss.MSS() as sct:
        monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
        raw = sct.grab(monitor)

    screen_width = int(monitor["width"])
    screen_height = int(monitor["height"])
    origin_x = int(monitor.get("left", 0))
    origin_y = int(monitor.get("top", 0))

    image = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    if image.width > max_width:
        ratio = max_width / image.width
        target_size = (max_width, max(1, round(image.height * ratio)))
        image = image.resize(target_size, Image.Resampling.LANCZOS)

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90, optimize=True)

    return ScreenCapture(
        image_bytes=buffer.getvalue(),
        mime_type="image/jpeg",
        screen_width=screen_width,
        screen_height=screen_height,
        origin_x=origin_x,
        origin_y=origin_y,
        sent_width=image.width,
        sent_height=image.height,
    )


def _sanitize_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Limpia metadatos JSON Schema no necesarios para FunctionDeclaration."""
    allowed_keys = {"type", "description", "properties", "required", "items", "enum"}
    cleaned: dict[str, Any] = {}
    for key, value in schema.items():
        if key not in allowed_keys:
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {
                prop_name: _sanitize_json_schema(prop_schema)
                if isinstance(prop_schema, dict)
                else prop_schema
                for prop_name, prop_schema in value.items()
            }
        elif key == "items" and isinstance(value, dict):
            cleaned[key] = _sanitize_json_schema(value)
        else:
            cleaned[key] = value
    return cleaned


def build_gemini_tools(mcp_tools: list[Any], include_rag: bool = False) -> list[types.Tool]:
    """Convierte las herramientas descubiertas por MCP a FunctionDeclarations de Gemini."""
    declarations: list[types.FunctionDeclaration] = []

    for tool in mcp_tools:
        if not include_rag and tool.name == "consultar_bibliografia":
            continue
        schema = _sanitize_json_schema(dict(tool.inputSchema or {"type": "object"}))
        description = tool.description or ""

        if tool.name == "hacer_clic_en_opcion":
            props = dict(schema.get("properties") or {})
            props["x"] = {
                "type": "integer",
                "description": (
                    "Coordenada horizontal NORMALIZADA en escala 0-1000 "
                    "(0=borde izquierdo, 1000=borde derecho)."
                ),
            }
            props["y"] = {
                "type": "integer",
                "description": (
                    "Coordenada vertical NORMALIZADA en escala 0-1000 "
                    "(0=borde superior, 1000=borde inferior)."
                ),
            }
            schema["properties"] = props
            description = (
                "Mueve el cursor y hace clic izquierdo en la opción elegida. "
                "IMPORTANTE: pasa x e y en coordenadas normalizadas 0-1000; "
                "el cliente convertirá a píxeles de pantalla."
            )

        declarations.append(
            types.FunctionDeclaration(
                name=tool.name,
                description=description,
                parameters_json_schema=schema,
            )
        )

    return [types.Tool(function_declarations=declarations)]


def _extract_mcp_result_text(call_result: Any) -> str:
    """Extrae texto legible desde un CallToolResult de MCP."""
    parts: list[str] = []
    for item in getattr(call_result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            parts.append(text)
        else:
            parts.append(str(item))
    return "\n".join(parts) if parts else "(Sin contenido devuelto)"


def _log_tool_step(name: str, args: dict[str, Any], capture: ScreenCapture) -> dict[str, Any]:
    """Imprime trazabilidad en consola y transforma coordenadas si corresponde."""
    forward_args = dict(args)

    if name == "consultar_bibliografia":
        print(f'[2] Consultando bibliografía: "{forward_args.get("consulta", "")}"')
    elif name == "buscar_en_internet":
        print(f'[2] Buscando en internet: "{forward_args.get("consulta", "")}"')
    elif name == "hacer_clic_en_opcion":
        norm_x = forward_args.get("x", 0)
        norm_y = forward_args.get("y", 0)
        razonamiento = str(forward_args.get("razonamiento", ""))
        pixel_x, pixel_y = normalized_to_screen_pixels(
            norm_x=norm_x,
            norm_y=norm_y,
            screen_width=capture.screen_width,
            screen_height=capture.screen_height,
            origin_x=capture.origin_x,
            origin_y=capture.origin_y,
        )
        forward_args["x"] = pixel_x
        forward_args["y"] = pixel_y
        print(f"[3] Respuesta elegida: {razonamiento}")
        print(f"[4] Clic en {pixel_x}, {pixel_y} (normalizado: {norm_x}, {norm_y})")
    else:
        print(f"[*] Ejecutando herramienta {name} con {forward_args}")

    return forward_args


def _is_transient_api_error(exc: Exception) -> bool:
    """Detecta errores temporales de disponibilidad o cuota (503, 429, 5xx)."""
    if isinstance(exc, genai_errors.APIError) and exc.code in TRANSIENT_HTTP_CODES:
        return True
    msg = str(exc)
    return "503" in msg or "UNAVAILABLE" in msg


async def generate_with_retry(
    gemini_client: genai.Client,
    model_name: str,
    contents: list[types.Content],
    config: types.GenerateContentConfig,
    retry_delays: tuple[float, ...] | None = None,
) -> Any:
    """Ejecuta generate_content con reintentos exponenciales ante picos de demanda (503)."""
    delays = RETRY_DELAYS if retry_delays is None else retry_delays
    for attempt in range(len(delays) + 1):
        try:
            return await gemini_client.aio.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            if not _is_transient_api_error(exc) or attempt >= len(delays):
                raise
            delay = delays[attempt]
            code = getattr(exc, "code", "temporal")
            print(
                f"[Aviso] Modelo {model_name} saturado ({code}), "
                f"reintentando en {delay:.1f}s ({attempt + 1}/{len(delays)})..."
            )
            await asyncio.sleep(delay)


async def _run_model_conversation(
    session: ClientSession,
    gemini_client: genai.Client,
    gemini_tools: list[types.Tool],
    model_name: str,
    system_instruction: str,
    capture: ScreenCapture,
) -> None:
    """Ejecuta el diálogo de turnos entre Gemini y MCP para una captura ya tomada."""
    contents: list[types.Content] = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_bytes(
                    data=capture.image_bytes,
                    mime_type=capture.mime_type,
                ),
                types.Part.from_text(
                    text=(
                        "Analiza la pantalla actual. Si existe una pregunta activa, "
                        "investiga usando las herramientas MCP y haz clic en la opción "
                        "correcta usando coordenadas normalizadas 0-1000."
                    )
                ),
            ],
        )
    ]

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=gemini_tools,
        temperature=0.1,
    )

    for _turn in range(MAX_AGENT_TURNS):
        response = await generate_with_retry(
            gemini_client=gemini_client,
            model_name=model_name,
            contents=contents,
            config=config,
        )

        if response.candidates and response.candidates[0].content:
            contents.append(response.candidates[0].content)

        function_calls = response.function_calls or []
        if not function_calls:
            final_text = (response.text or "").strip()
            if final_text:
                print(f"[Resultado] {final_text}")
            else:
                print("[Resultado] Ciclo completado sin texto adicional.")
            return

        response_parts: list[types.Part] = []
        for call in function_calls:
            call_name = call.name or ""
            raw_args = dict(call.args or {})
            call_args = _log_tool_step(call_name, raw_args, capture)

            mcp_result = await session.call_tool(call_name, call_args)
            result_text = _extract_mcp_result_text(mcp_result)

            if getattr(mcp_result, "isError", False):
                print(f"[Error MCP en {call_name}] {result_text}")

            response_parts.append(
                types.Part.from_function_response(
                    name=call_name,
                    response={"result": result_text},
                    id=getattr(call, "id", None),
                )
            )

        contents.append(types.Content(role="user", parts=response_parts))

    print(f"[Aviso] Se alcanzó el límite máximo de {MAX_AGENT_TURNS} iteraciones.")


async def process_screen_cycle(
    session: ClientSession,
    gemini_client: genai.Client,
    gemini_tools: list[types.Tool],
    model_name: str,
    system_instruction: str,
    fallback_model: str | None = None,
) -> None:
    """Ejecuta un ciclo completo: captura -> razonamiento Gemini -> tools MCP -> clic."""
    capture = await asyncio.to_thread(capture_primary_screen)
    print(
        f"[1] Captura tomada ({capture.screen_width}x{capture.screen_height}, "
        f"enviada como {capture.sent_width}x{capture.sent_height})"
    )

    try:
        await _run_model_conversation(
            session=session,
            gemini_client=gemini_client,
            gemini_tools=gemini_tools,
            model_name=model_name,
            system_instruction=system_instruction,
            capture=capture,
        )
    except Exception as exc:
        if (
            _is_transient_api_error(exc)
            and fallback_model
            and fallback_model != model_name
        ):
            print(
                f"[Aviso] {model_name} sigue sin disponibilidad tras reintentos; "
                f"cambiando al modelo de respaldo {fallback_model}..."
            )
            await _run_model_conversation(
                session=session,
                gemini_client=gemini_client,
                gemini_tools=gemini_tools,
                model_name=fallback_model,
                system_instruction=system_instruction,
                capture=capture,
            )
            return
        raise


def list_supported_models(gemini_client: genai.Client) -> list[str]:
    """Lista los modelos Gemini disponibles para generateContent en la cuenta."""
    models: list[str] = []
    for model in gemini_client.models.list():
        name = getattr(model, "name", "") or ""
        actions = getattr(model, "supported_actions", None) or []
        short_name = name.removeprefix("models/")
        if "gemini" in short_name.lower() and (not actions or "generateContent" in actions):
            models.append(short_name)
    return models


@dataclass(frozen=True)
class AgentConfig:
    """Configuración cargada desde .env para el cliente Gemini."""

    api_key: str
    model_name: str
    fallback_model: str | None
    enable_rag: bool


def load_config() -> AgentConfig:
    """Carga GEMINI_API_KEY, modelos y modo RAG desde .env sin hardcodear secretos."""
    load_dotenv(PROJECT_DIR / ".env")
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model_name = (os.getenv("GEMINI_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL

    raw_fallback = os.getenv("GEMINI_FALLBACK_MODEL")
    if raw_fallback is None:
        fallback_model: str | None = (
            DEFAULT_FALLBACK_MODEL if model_name != DEFAULT_FALLBACK_MODEL else None
        )
    else:
        fallback_model = raw_fallback.strip() or None

    enable_rag_raw = (os.getenv("ENABLE_LOCAL_RAG") or "false").strip().lower()
    enable_rag = enable_rag_raw in {"1", "true", "yes", "si", "sí"}

    if not api_key or api_key == "tu_api_key_aqui":
        raise RuntimeError(
            "Falta GEMINI_API_KEY válida. Copia .env.example a .env y coloca tu clave."
        )
    return AgentConfig(
        api_key=api_key,
        model_name=model_name,
        fallback_model=fallback_model,
        enable_rag=enable_rag,
    )


async def run_agent_loop(force_rag: bool = False) -> None:
    """Conecta con mcp_server.py por stdio y escucha el atajo Ctrl+Shift+Space."""
    cfg = load_config()
    include_rag = force_rag or cfg.enable_rag
    gemini_client = genai.Client(api_key=cfg.api_key)
    system_instruction = build_system_instruction(include_rag=include_rag)

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
        cwd=str(PROJECT_DIR),
    )

    loop = asyncio.get_running_loop()
    trigger_queue: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
    processing_lock = asyncio.Lock()

    def on_hotkey() -> None:
        def _enqueue() -> None:
            if processing_lock.locked():
                print("[Aviso] Análisis anterior aún en curso; espera a que finalice.")
                return
            if trigger_queue.empty():
                trigger_queue.put_nowait(None)

        loop.call_soon_threadsafe(_enqueue)

    print(f"[Inicio] Conectando al servidor MCP ({SERVER_SCRIPT.name})...")
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            gemini_tools = build_gemini_tools(tools_result.tools, include_rag=include_rag)
            active_names = [
                decl.name for decl in (gemini_tools[0].function_declarations or [])
            ]
            mode_label = (
                "bibliografía local + búsqueda en internet"
                if include_rag
                else "solo búsqueda en internet (bibliografía local omitida)"
            )
            print(f"[Inicio] Herramientas activas: {', '.join(active_names)}")
            print(f"[Inicio] Modo de investigación: {mode_label}")
            fallback_info = f" (respaldo: {cfg.fallback_model})" if cfg.fallback_model else ""
            print(f"[Inicio] Modelo Gemini activo: {cfg.model_name}{fallback_info}")

            hotkey_listener = keyboard.GlobalHotKeys({HOTKEY_COMBO: on_hotkey})
            hotkey_listener.start()
            print("[Listo] Escuchando atajo Ctrl + Shift + Space (Ctrl+C para salir)...")

            try:
                while True:
                    try:
                        await asyncio.wait_for(trigger_queue.get(), timeout=0.5)
                    except asyncio.TimeoutError:
                        continue

                    async with processing_lock:
                        try:
                            await process_screen_cycle(
                                session=session,
                                gemini_client=gemini_client,
                                gemini_tools=gemini_tools,
                                model_name=cfg.model_name,
                                system_instruction=system_instruction,
                                fallback_model=cfg.fallback_model,
                            )
                        except Exception as exc:
                            print(f"[Error] Fallo durante el ciclo de análisis: {exc}")
                            if "NOT_FOUND" in str(exc) or "404" in str(exc):
                                try:
                                    available = await asyncio.to_thread(
                                        list_supported_models, gemini_client
                                    )
                                    if available:
                                        print(
                                            "[Sugerencia] Modelos disponibles para tu clave "
                                            "(actualiza GEMINI_MODEL en .env): "
                                            + ", ".join(available[:10])
                                        )
                                except Exception:
                                    pass
            finally:
                hotkey_listener.stop()


def main() -> None:
    """Punto de entrada principal del cliente visual."""
    parser = argparse.ArgumentParser(
        description="Cliente visual MCP con atajo Ctrl+Shift+Space y Gemini."
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="Lista los modelos Gemini compatibles con generateContent y termina.",
    )
    parser.add_argument(
        "--use-rag",
        action="store_true",
        help="Habilita la consulta a bibliografía local (./bibliografia/) antes de internet.",
    )
    args = parser.parse_args()

    try:
        if args.list_models:
            cfg = load_config()
            client = genai.Client(api_key=cfg.api_key)
            models = list_supported_models(client)
            print("Modelos disponibles para tu GEMINI_API_KEY:")
            for model_id in models:
                print(f" - {model_id}")
            return

        asyncio.run(run_agent_loop(force_rag=args.use_rag))
    except KeyboardInterrupt:
        print("\n[Salida] Agente detenido por el usuario.")
    except RuntimeError as exc:
        print(f"[Configuración] {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
