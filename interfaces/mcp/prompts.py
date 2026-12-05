"""Prompts MCP reutilizables que definen flujos agénticos predefinidos."""


def register_prompts(mcp) -> None:
    @mcp.prompt(
        name="seleccion_multiple",
        title="Resolver selección múltiple",
        description="Flujo para seleccionar una única opción confirmada en pantalla.",
    )
    def seleccion_multiple() -> str:
        return """Analiza la captura actual.
1. Si no hay pregunta activa, no ejecutes herramientas.
2. Resuelve cálculos o deducciones directamente.
3. Para dudas especializadas, consulta consultar_bibliografia.
4. Si la bibliografía no basta, usa buscar_en_internet.
5. Solo selecciona una opción confirmada con hacer_clic_en_opcion.
6. Usa coordenadas normalizadas 0-1000 y explica brevemente la elección.
"""

    @mcp.prompt(
        name="respuesta_escrita",
        title="Responder en un campo",
        description="Flujo exclusivo para escribir una respuesta corta en un campo visible.",
    )
    def respuesta_escrita(max_caracteres: int = 100) -> str:
        return f"""Analiza únicamente el campo de texto visible.
1. Investiga si hace falta mediante consultar_bibliografia o buscar_en_internet.
2. Genera una respuesta correcta y concisa.
3. Limita el texto a máximo {max(max_caracteres, 1)} caracteres.
4. No uses hacer_clic_en_opcion.
5. Identifica el campo y llama escribir_respuesta con coordenadas normalizadas 0-1000.
"""

    @mcp.prompt(
        name="validar_respuesta",
        title="Validar una respuesta",
        description="Contrasta una respuesta con contexto local y fuentes técnicas.",
    )
    def validar_respuesta(respuesta: str) -> str:
        return f"""Valida esta respuesta candidata: {respuesta}
1. Busca evidencia en consultar_bibliografia.
2. Si falta soporte, usa buscar_en_internet.
3. Prioriza fuentes académicas y documentación oficial.
4. Devuelve una confirmación o una corrección breve.
5. No ejecutes acciones de escritorio hasta que la evidencia sea suficiente.
"""
