# Especificación de Proyecto: Agente Visual de Escritorio con Servidor MCP

## 1. Objetivo General
Construir un sistema automatizado local en Python que combine un **Servidor MCP (Model Context Protocol)** y un **Agente Cliente con Visión** corriendo en segundo plano en la laptop del usuario. 

El sistema debe activarse mediante un atajo de teclado, capturar la pantalla actual, leer una pregunta de opción múltiple (o consulta), investigar la respuesta correcta utilizando bibliografía local (PDFs/apuntes) e internet, y mover el cursor para hacer clic automáticamente sobre la opción correcta.

---

## 2. Arquitectura del Sistema

El proyecto debe dividirse en dos componentes principales desacoplados que se comunican mediante el protocolo estándar **MCP (transporte `stdio`)**:

1. **Servidor MCP (`mcp_server.py`):** Expone las herramientas (*Tools*) de acción e investigación utilizando `FastMCP`. No contiene lógica de interfaz ni bucles infinitos.
2. **Cliente Agente Visual (`agent_client.py`):** Script en segundo plano que escucha un atajo de teclado, captura la pantalla, envía la imagen y el contexto a un LLM multimodal con capacidad de *Function Calling* / MCP, y ejecuta las llamadas a herramientas solicitadas por el modelo.

---

## 3. Stack Tecnológico y Dependencias

Utilizar **Python 3.11+** y gestionar el entorno con `uv` (o `pip` en su defecto).

### Librerías requeridas:
* **MCP Framework:** `mcp[cli]` (usando `mcp.server.fastmcp`)
* **Captura de Pantalla:** `mss` y `Pillow` (para redimensionar/optimizar la captura antes de enviarla al LLM)
* **Control de Periféricos:** `pyautogui` (movimiento y clic del mouse) y `pynput` (escucha global del atajo de teclado sin bloquear el hilo principal)
* **Búsqueda en Internet:** `ddgs` (`duckduckgo-search`)
* **Base de Conocimiento Local (RAG):** `chromadb` y `pymupdf` (`fitz`) para indexar y consultar carpetas con documentos PDF/TXT/MD de estudio.
* **Cliente LLM Multimodal:** `google-genai` (ej. `gemini-2.5-flash` o `gemini-2.5-pro` por su precisión nativa en detección de coordenadas espaciales `[ymin, xmin, ymax, xmax]`).

---

## 4. Especificaciones de los Módulos

### Módulo A: Base de Conocimiento (`rag_indexer.py`)
* Debe leer todos los archivos `.pdf`, `.md` y `.txt` ubicados en una carpeta local `./bibliografia/`.
* Fragmentar el texto en bloques (*chunks*) de ~800 caracteres con solapamiento de 100 caracteres.
* Almacenar los embeddings en una base de datos persistente local de **ChromaDB** (`./chroma_db/`) para evitar re-indexar cada vez que se inicia el programa.

### Módulo B: Servidor MCP (`mcp_server.py`)
Debe implementar exactamente estas 3 herramientas con *type hints* estrictos y *docstrings* descriptivos:

1. `consultar_bibliografia(consulta: str) -> str`
   * Busca los 4 fragmentos más relevantes en ChromaDB relacionados con la consulta.
   * Devuelve el texto encontrado junto con el nombre del archivo fuente.
2. `buscar_en_internet(consulta: str) -> str`
   * Realiza una búsqueda web usando `DDGS().text()` limitando a los 4 mejores resultados.
   * Devuelve título, fragmento y URL de cada resultado.
3. `hacer_clic_en_opcion(x: int, y: int, razonamiento: str) -> str`
   * Registra en consola el `razonamiento` breve de por qué eligió esa respuesta.
   * Mueve el cursor suavemente (`duration=0.35`) hacia las coordenadas absolutas `(x, y)` de la pantalla y ejecuta un clic izquierdo.

### Módulo C: Cliente Visual y Disparador (`agent_client.py`)
1. **Atajo de Teclado:** Escuchar de forma no bloqueante la combinación `Ctrl + Shift + Space` mediante `pynput.keyboard.GlobalHotKeys`.
2. **Captura de Pantalla:** Al dispararse el atajo, capturar el monitor principal con `mss`, obtener la resolución real de pantalla (`width, height`) y guardar la imagen en memoria (`BytesIO` en formato JPEG/PNG).
3. **Resolución de Coordenadas (CRÍTICO):**
   * Si el modelo devuelve coordenadas normalizadas en escala `0-1000` (estándar en modelos Gemini), el cliente o el prompt debe garantizar la conversión exacta a píxeles reales de la pantalla:
     $$\text{pixel\_x} = \left(\frac{\text{norm\_x}}{1000}\right) \times \text{screen\_width}$$
     $$\text{pixel\_y} = \left(\frac{\text{norm\_y}}{1000}\right) \times \text{screen\_height}$$
4. **Flujo Agéntico:**
   * Conectar con `mcp_server.py` usando `mcp.client.stdio.stdio_client`.
   * Enviar la captura de pantalla al modelo con la instrucción de analizar la pregunta visible, consultar primero `consultar_bibliografia`, luego `buscar_en_internet` si falta certeza, y finalmente invocar `hacer_clic_en_opcion` en el centro del texto o radio-button de la opción correcta.

---

## 5. Reglas Estrictas de Implementación y Seguridad

1. **Compensación de DPI en Windows:** Incluir obligatoriamente al inicio de `mcp_server.py` y `agent_client.py` la detección de sistema operativo. Si es Windows (`os.name == 'nt'`), ejecutar `ctypes.windll.user32.SetProcessDPIAware()` para evitar desfases de coordenadas causados por el escalado de pantalla (125% / 150%).
2. **Failsafe de PyAutoGUI:** Mantener activo `pyautogui.FAILSAFE = True` (mover el mouse rápidamente a la esquina superior izquierda aborta cualquier acción).
3. **Gestión de Secretos:** Nunca hardcodear API Keys en el código. Leer la clave desde un archivo `.env` (`GEMINI_API_KEY`) usando `python-dotenv`.
4. **Feedback Visual/Consola:** Imprimir en la terminal cada paso del ciclo (`[1] Captura tomada`, `[2] Consultando bibliografía...`, `[3] Respuesta elegida: Opción B`, `[4] Clic en X, Y`) para facilitar la depuración.
5. **Manejo de Errores:** Si no se detecta ninguna pregunta en la pantalla, el modelo debe responder en consola `"No se detectó ninguna pregunta activa"` sin mover el mouse.

---

## 6. Estructura de Carpetas Esperada

```text
proyecto-mcp-escritorio/
├── .env                  # Variables de entorno (GEMINI_API_KEY)
├── pyproject.toml        # Dependencias del proyecto
├── bibliografia/         # Carpeta donde el usuario colocará sus PDFs y apuntes
├── chroma_db/            # Base de datos vectorial generada automáticamente
├── rag_indexer.py        # Script para indexar los documentos de ./bibliografia/
├── mcp_server.py         # Servidor MCP con las herramientas de RAG, Web y Mouse
└── agent_client.py       # Cliente principal con Hotkey, Captura de Pantalla y LLM
```

---

## 7. Instrucciones de Ejecución para AntiGravity
1. Crear la estructura de directorios y el entorno virtual con `uv init` e instalar todas las dependencias listadas.
2. Implementar los tres archivos Python (`rag_indexer.py`, `mcp_server.py`, `agent_client.py`) respetando las reglas de DPI y conversión de coordenadas.
3. Crear un documento de prueba `.txt` dentro de `./bibliografia/` y ejecutar una validación con `mcp dev mcp_server.py` o un test unitario para verificar que las herramientas del servidor MCP responden sin errores de sintaxis ni importación.
4. Dejar listo el archivo `.env.example` e indicar al usuario cómo agregar su API Key y ejecutar `agent_client.py`.