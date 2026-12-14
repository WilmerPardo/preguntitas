# Preguntitas - Agente visual MCP

Agente local para Windows que observa la pantalla, identifica una pregunta visible y puede investigar, seleccionar una opción o escribir una respuesta.

## EvaDestroyer para Windows

### Verificación de respuestas en la versión 1.4.0

La aplicación de Windows hace dos consultas independientes al mismo modelo. La segunda vuelve a resolver el ejercicio con otras instrucciones y recibe los fragmentos pertinentes de los apuntes cuando los hay. La primera propuesta permanece oculta durante esa revisión.

Si hay dudas o las respuestas difieren, Gemini 4 Hydrogen o GPT-6.1 Terra revisa las propuestas según el proveedor activado. El programa solo actúa si la revisión confirma una de ellas. Si ambas consultas se abstienen, tampoco hace clic. Las preguntas que requieren marcar varias casillas quedan para revisión manual.

La aplicación comprueba el texto de la opción con los controles de Windows o con el reconocimiento de texto. Conserva signos, unidades y exponentes. Tras el clic, vuelve a leer la selección cuando Windows lo permite. Si el sitio oculta el estado del botón, comprueba la marca en pantalla.

Cada respuesta aplicada descuenta una consulta de EvaDestroyer. Si la aplicación se abstiene o detecta un error, conserva el saldo. El proveedor puede cobrar las dos o tres llamadas de revisión y los reintentos técnicos según tu plan. La verificación puede tardar más y dos revisiones pueden coincidir en una respuesta incorrecta.

#### Añadir apuntes de una materia

1. Haz clic derecho en el icono de EvaDestroyer junto al reloj y elige **Abrir carpeta de apuntes**.
2. Guarda tus apuntes como archivos de texto UTF-8 con extensión `.txt` o `.md` en esa carpeta. Se leen en la siguiente consulta sin reiniciar. La app admite hasta 512 KB por archivo y lee hasta 4 MB de esa carpeta, en orden alfabético.
3. Retira los archivos que ya no quieras consultar. El instalador también incluye los apuntes del proyecto de minería de datos y arquitectura.

La búsqueda se realiza localmente. El programa puede enviar al proveedor de IA hasta tres fragmentos relevantes, con un máximo total de 2400 caracteres por llamada, además del enunciado o la captura. Añade solo material que puedas compartir con el proveedor. La versión instalable no necesita un índice de Chroma ni usa el buscador web del agente MCP.

### Instalar y activar

1. Envía `dist/EvaDestroyer-WhatsApp.zip` por WhatsApp. El cliente extrae el ZIP y abre `EvaDestroyer-Instalador.exe` en Windows de 64 bits.
2. En tu PC, abre `Crear-codigo-EvaDestroyer.cmd`, elige **1. Copiar código inicial** y envíale el código. Usa ese mismo código para las primeras activaciones.
3. El cliente pega el código, introduce su token de la API de Gemini u OpenAI y pulsa **Activar**. La app queda en la bandeja junto al reloj y vuelve a iniciar en segundo plano al entrar a Windows.

El código inicial habilita una vez las 55 consultas de una instalación. Cualquier persona que reciba ese código puede usarlo en una instalación nueva.

Windows cifra el token en el perfil del cliente. El panel oculta el código y el token mientras se ingresan. La app conserva el saldo y la información de la instalación. La consulta va al proveedor de IA con el token de ese cliente y requiere internet. Una persona que controla la misma cuenta de Windows puede recuperar el token, por lo que conviene usar una clave distinta por cliente.

### Cobrar y recargar

La activación cuesta **USD 10 e incluye 55 consultas**. Cada recarga de **USD 10 suma 50 consultas** al saldo disponible, incluso si aún quedan consultas.

1. El cliente abre **Recargar +50**, pulsa **Copiar ID** y te envía el ID con su comprobante.
2. En `Crear-codigo-EvaDestroyer.cmd`, elige **2. Generar código de recarga** y pega el ID. Envía al cliente el código que queda en el portapapeles.
3. El cliente pega el código y pulsa **Aplicar código**. El panel muestra **Recarga exitosa** y actualiza el saldo. El ID cambia para la siguiente recarga.

En **Configurar atajos** el cliente puede elegir la última tecla de cada combinación y pulsar **Guardar atajos**. Por ejemplo, puede cambiar **Ctrl + Shift + X** a **Ctrl + Shift + A**. El panel muestra las combinaciones activas y conserva las preferencias al reiniciar.

Los atajos predeterminados son **Ctrl + Shift + X** para opción múltiple y **Ctrl + Shift + C** para respuesta escrita. Si un atajo guardado está ocupado al abrir la app, el panel puede mostrar **Ctrl + Shift + F9** o **Ctrl + Shift + F10**, respectivamente, si están libres. El saldo cambia a tonos rojos animados cuando quedan 20 consultas o menos. El menú de la bandeja permite abrir el panel o salir del programa.

### Inicio y orden de respuesta

Al iniciar sesión en Windows, EvaDestroyer registra los atajos de la instalación activada mientras prepara el cliente de IA en segundo plano. Puedes usar el primer atajo sin abrir el panel. La primera consulta espera a que termine la carga si hace falta.

Cada pulsación responde **una pregunta visible del tipo elegido**. Si hay tres preguntas pendientes, pulsa el atajo una vez por pregunta y espera a que aparezca cada respuesta. La aplicación revisa la ventana de arriba abajo y omite los campos llenos y las preguntas con una opción marcada.

Si Windows permite identificar los controles, la aplicación aísla la primera pregunta pendiente. Si la página no expone los controles o tarda en responder, la IA recibe la captura de la ventana y debe identificar el orden visual. En ese caso, revisa el resultado antes de continuar.

### Volver a compilar

Instala las dependencias en el entorno del proyecto y ejecuta el empaquetador.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-premium.txt mss pyautogui pyperclip pyinstaller
.\crear_instalador.ps1
```

Si NSIS está instalado en otro directorio, indica la ruta a `makensis.exe` con `-NsisCompilerPath`. El compilador genera `dist/EvaDestroyer-Instalador.exe` y `dist/EvaDestroyer-WhatsApp.zip`. El generador usa la clave de firma guardada en el perfil de Windows que compiló el instalador. Conserva el acceso a esa cuenta para seguir emitiendo códigos compatibles con el mismo archivo.

Para probar la compilación local, abre `Iniciar-demo-EvaDestroyer.cmd`. El ejecutable de `dist/EvaDestroyer/` necesita la carpeta contigua `EvaDestroyer-runtime`. El instalador incluye ambos y los extrae una sola vez.

## Características

- Captura el monitor principal al pulsar `Ctrl + Shift + Espacio` para seleccionar una opción.
- Usa `Ctrl + Shift + Q` para responder en un campo de texto.
- Envía la captura a Gemini para analizar texto, opciones y campos.
- Consulta primero una base local de apuntes cuando `ENABLE_LOCAL_RAG=true`.
- Puede buscar información en internet como respaldo.
- Puede hacer clic en opciones de selección múltiple.
- Puede escribir texto en campos visibles mediante coordenadas y pegado con `Ctrl + V`.
- Puede manejar preguntas abiertas, respuestas breves y fórmulas expresadas como texto Unicode o Markdown.

## Inicio rápido

### 1. Configurar el entorno

Crea el archivo `.env` a partir del ejemplo:

```powershell
Copy-Item .env.example .env
```

Edita `.env` y configura al menos:

```dotenv
GEMINI_API_KEY=tu_clave_real
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_FALLBACK_MODEL=gemini-4-hydrogen
ENABLE_LOCAL_RAG=true
```

No publiques ni compartas el archivo `.env`, porque contiene la clave privada de la API.

### 2. Activar el agente

Desde la carpeta del proyecto, ejecuta:

```powershell
.\.venv\Scripts\python.exe agent_client.py
```

También puedes iniciar el lanzador silencioso:

```powershell
.\iniciar_en_segundo_plano.pyw
```

El lanzador `.pyw` ejecuta `agent_client.py` con Python en segundo plano y redirige su salida a:

- `.venv\agent-background.stdout.log`
- `.venv\agent-background.stderr.log`

El agente no se inicia automáticamente al arrancar Windows. Solo comienza cuando ejecutas `agent_client.py`, `iniciar_en_segundo_plano.pyw` o creas manualmente otro acceso directo de inicio.

No es necesario iniciar `mcp_server.py` por separado: `agent_client.py` lo inicia automáticamente mediante transporte MCP `stdio`.

## Uso diario

1. Deja el agente ejecutándose.
2. Abre la pregunta, el examen o el formulario en pantalla.
3. Para selección múltiple, pulsa una sola vez `Ctrl + Shift + Espacio`.
4. Para una respuesta escrita, pulsa una sola vez `Ctrl + Shift + Q`.
5. El agente captura, analiza y avisa por consola y sonido cuando la acción termina.

Para detenerlo, usa `Ctrl + C` en la terminal que lo ejecuta.

### Acciones disponibles

- **Opción múltiple:** identifica la opción confirmada y hace clic sobre su control o texto.
- **Respuesta abierta:** identifica un campo visible y pega la respuesta completa.
- **Sin pregunta:** no mueve el mouse ni escribe.
- **Evidencia insuficiente:** evita seleccionar una opción incierta.

## Flujo de trabajo

```text
Atajo Ctrl + Shift + Espacio
              |
              v
Captura optimizada de la pantalla
              |
              v
Gemini analiza pregunta, opciones y campos
              |
              v
Investigación opcional mediante MCP
       |                 |
       v                 v
Bibliografía local    Búsqueda web
       |                 |
       +--------+--------+
                |
                v
Acción MCP: hacer clic o escribir texto
```

### Coordinadas normalizadas

El modelo trabaja con coordenadas normalizadas de `0` a `1000`:

- `0,0` corresponde a la esquina superior izquierda.
- `1000,1000` corresponde a la esquina inferior derecha.

`agent_client.py` convierte esas coordenadas a píxeles reales de la pantalla. También compensa el DPI de Windows para reducir desfases en pantallas escaladas.

### Escritura de respuestas

Para una pregunta abierta, Gemini puede usar la herramienta MCP `escribir_respuesta` con:

- Coordenadas normalizadas del campo.
- Texto completo de la respuesta, limitado temporalmente a 100 caracteres.
- Razonamiento breve.

Al iniciar con `Ctrl + Shift + Q`, el agente reproduce un aviso, prepara la respuesta, la pega y reproduce otro sonido al terminar. La consola muestra:

```text
[Atajo] Análisis solicitado (escritura).
[1] Captura tomada...
[3] Respuesta preparada: ...
[4] Escritura en ...
[Resultado] Respuesta escrita en ...
```

El servidor MCP:

1. Convierte las coordenadas a píxeles absolutos.
2. Mueve el cursor al campo.
3. Hace clic dentro del campo.
4. Copia el texto al portapapeles.
5. Ejecuta `Ctrl + V`.

Puede escribir texto Unicode, Markdown básico, ecuaciones simples y fórmulas expresadas mediante notación textual.

Ejemplo de texto matemático:

```text
x = (-b ± √(b² - 4ac)) / (2a)
```

La precisión depende del campo y del editor. Puede escribir dentro de campos normales de texto o formularios web, pero no garantiza compatibilidad con editores visuales especializados, ecuaciones gráficas, canvas o funciones no basadas en texto.

## Investigación con bibliografía local

Coloca archivos `.pdf`, `.md` o `.txt` dentro de `bibliografia/`.

Indexa los archivos nuevos o modificados:

```powershell
.\.venv\Scripts\python.exe rag_indexer.py
```

Reconstruye toda la base vectorial:

```powershell
.\.venv\Scripts\python.exe rag_indexer.py --reindex
```

Los fragmentos se almacenan en `chroma_db/`. Cuando `ENABLE_LOCAL_RAG=true`, Gemini consulta primero esta fuente antes de recurrir a internet.

Para saltar directamente a internet:

```dotenv
ENABLE_LOCAL_RAG=false
```

También puedes activar temporalmente la bibliografía local aunque esté desactivada en `.env`:

```powershell
.\.venv\Scripts\python.exe agent_client.py --use-rag
```

## Herramientas MCP

El servidor `mcp_server.py` expone estas herramientas:

- `consultar_bibliografia(consulta)`: busca fragmentos relevantes en ChromaDB.
- `buscar_en_internet(consulta)`: busca resultados académicos o técnicos en internet.
- `hacer_clic_en_opcion(x, y, razonamiento)`: hace clic en una opción visible.
- `escribir_respuesta(x, y, texto, razonamiento)`: hace clic en un campo y pega una respuesta.

Puedes iniciar el servidor MCP directamente para otro cliente compatible:

```powershell
.\.venv\Scripts\python.exe mcp_server.py
```

## Configuración adicional

### Listar modelos disponibles

```powershell
.\.venv\Scripts\python.exe agent_client.py --list-models
```

Después puede cambiar `GEMINI_MODEL` en `.env` y reiniciar el agente.

### Ejecutar pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Las pruebas cubren captura, RAG, herramientas MCP, búsqueda web, conversiones de coordenadas y llamadas al modelo.

## Seguridad y límites

- El cursor tiene habilitado el Failsafe de PyAutoGUI: moverlo rápidamente a la esquina superior izquierda aborta la acción.
- El agente solo actúa cuando pulsas el atajo.
- No debe usarse para vulnerar reglas de exámenes, evaluaciones o plataformas que prohíban asistencia automática.
- Verifica siempre el texto generado antes de enviarlo en formularios importantes.
- El modelo puede equivocarse si la captura tiene baja resolución, superposición de ventanas o campos poco diferenciados.

## Arquitectura limpia

El proyecto aplica una arquitectura hexagonal ligera:

```text
Dominio
  - entidades y reglas independientes
  - puertos/protocolos

Aplicación
  - KnowledgeService
  - DesktopAutomationService

Infraestructura
  - mss / PyAutoGUI / pyperclip
  - Gemini
  - ChromaDB / DDGS
  - logs JSONL y capturas recientes

Interfaces
  - MCP Tools
  - MCP Resources
  - MCP Prompts
  - agent_client.py
```

Las capas internas no importan SDKs externos. `mcp_server.py` es el composition root que conecta puertos con adaptadores reales.

### Resources MCP

- `agent://logs/latest`: último resultado de ejecución.
- `agent://logs/executions`: historial reciente en JSON.
- `agent://config/environment`: configuración visible con claves secretas ocultas.
- `agent://captures/latest`: última captura guardada en JPEG.

### Prompts MCP

- `seleccion_multiple`: flujo para resolver una pregunta de opción múltiple.
- `respuesta_escrita`: flujo exclusivo para escribir una respuesta corta.
- `validar_respuesta`: contrasta una respuesta con bibliografía y fuentes web.

## Estructura principal

```text
preguntitas/
├── agent_client.py                 # Cliente visual, captura y atajo global
├── mcp_server.py                   # Herramientas MCP de búsqueda, clic y escritura
├── rag_indexer.py                  # Indexador de apuntes en ChromaDB
├── iniciar_en_segundo_plano.pyw   # Lanzador silencioso manual
├── instalar_inicio_automatico.ps1 # Desinstala una tarea automática previa
├── bibliografia/                   # Documentos PDF, MD y TXT
├── chroma_db/                      # Índice vectorial persistente
├── tests/                          # Pruebas automatizadas
├── .env                            # Variables privadas y configuración local
├── .env.example                    # Plantilla de configuración
└── pyproject.toml                  # Dependencias del proyecto
```
