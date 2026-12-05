# Guía de Implementación: Arquitectura Híbrida y Protección del Cliente

Esta guía detalla el paso a paso para pasar de tu prototipo local a una aplicación distribuible, segura y sin costos de infraestructura o consumo de IA para ti (modelo **BYOK: Bring Your Own Key** + **PaaS de validación**).

---

## Parte 0: Qué tener en cuenta MIENTRAS optimizas tu código ahora

Si aplicas estas 4 reglas desde este momento mientras ajustas tus prompts y comandos, cuando termines solo tendrás que "conectar" las piezas sin refactorizar toda tu aplicación:

1. **Separa los *System Prompts* en un diccionario o archivo aislado:**
   * No escribas las instrucciones para Gemini mezcladas dentro de las funciones de captura o clic. Agrúpalas en un solo objeto (ej. `PROMPTS = {"opcion_multiple": "...", "respuesta_abierta": "..."}`).
   * *Por qué:* Cuando levantes tu PaaS, simplemente moverás ese diccionario al servidor y tu cliente local lo recibirá en memoria al iniciar sesión.
2. **Nunca uses rutas relativas fijas para archivos temporales:**
   * Si guardas capturas de pantalla en disco antes de enviarlas a Gemini, usa `tempfile` o `io.BytesIO` (en memoria RAM).
   * *Por qué:* Al compilar con Nuitka (`--onefile`), el ejecutable se descomprime en una carpeta temporal oculta de Windows y las rutas relativas tradicionales suelen fallar o dejar rastros visibles.
3. **Inyecta la API Key de Gemini dinámicamente (no en el código):**
   * Asegúrate de que la función que inicializa el cliente de Gemini reciba `api_key: str` como parámetro en lugar de leer un archivo `.env` fijo.
4. **Cero `print()` obligatorios para el funcionamiento:**
   * Cuando compiles sin ventana de consola (`--windows-console-mode=disable`), `sys.stdout` y `sys.stderr` pueden ser `None` en Windows. Si usas `print()` sin control o librerías que escriben en consola, el `.exe` puede cerrarse inesperadamente. Usa el módulo `logging` configurado hacia un archivo en `%LOCALAPPDATA%` o desactívalo en producción.

---

## Paso 1: Configurar el emisor de licencias únicas (Costo $0)

En lugar de programar un panel de administración de usuarios desde cero, delega la generación y el estado de las claves a una plataforma gratuita sin mensualidad.

1. Crea una cuenta en **Lemon Squeezy** o **Gumroad** (solo cobran comisión si decides vender el producto; si lo entregas gratis con cupón del 100%, el costo es $0).
2. Crea un producto digital y activa la opción **License Keys** (Claves de licencia).
3. Configura el límite de activaciones por clave en **1** (o el número de PCs que permitas por usuario).
4. Guarda tu `Product ID` y el endpoint público de verificación de licencias que te entrega la plataforma.

---

## Paso 2: Levantar tu backend de validación en un PaaS (Costo $0)

Este servidor ligero será el "cerebro" remoto. No procesará imágenes ni gastará tus tokens de Gemini; solo validará si la computadora tiene permiso y le entregará los *system prompts* secretos.

* **Herramientas recomendadas (capa gratuita):**
  * **Compute:** Cloudflare Workers o Render (FastAPI).
  * **Base de datos:** Supabase (PostgreSQL) o Cloudflare KV.
* **Lógica del endpoint `POST /api/v1/activar`:**
  1. Recibe un JSON con `{"license_key": "...", "hwid": "..."}`.
  2. Consulta la API de Lemon Squeezy / Gumroad para verificar que `license_key` sea válida y no esté revocada.
  3. Busca `license_key` en tu base de datos:
     * **Si no existe registro previo:** Guarda el par `(license_key, hwid)` como dispositivo autorizado.
     * **Si ya existe registro:** Compara el `hwid` guardado con el `hwid` entrante. Si son distintos, devuelve HTTP `403 Forbidden` (*"Licencia vinculada a otro equipo"*).
  4. **Si todo es válido:** Devuelve HTTP `200 OK` con un token de sesión temporal y el JSON de tus **System Prompts** actualizados.

---

## Paso 3: Adaptar el cliente local en Python (UX + Seguridad)

Prepara el punto de entrada (`main.py`) para que cualquier usuario (técnico o no) pueda configurarlo en segundos sin tocar archivos de texto ni consolas.

1. **Obtención del HWID en Windows (`winreg`):**
   * Lee el identificador único de instalación de Windows en `HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Cryptography` -> clave `MachineGuid`, y combínalo con un hash (`hashlib.sha256`) para generar una huella única de la PC.
2. **Almacenamiento cifrado (`keyring`):**
   * Usa la librería `keyring` (`pip install keyring`) para guardar tanto la `license_key` como la `gemini_api_key` directamente en el **Administrador de Credenciales de Windows**, evitando archivos `.env` o `.json` expuestos en la carpeta del programa.
3. **Interfaz inicial mínima (`tkinter`):**
   * Al ejecutar el programa, verifica si existen las credenciales en `keyring`.
   * Si no existen, abre una ventana limpia con:
     * Campo 1: **Clave de Licencia**.
     * Campo 2: **Gemini API Key** (con un enlace clicable a Google AI Studio para obtenerla).
     * Botón **"Verificar y Activar"**.
4. **Ejecución en segundo plano (`pystray`):**
   * Una vez validado contra tu PaaS, carga los prompts en una variable global en RAM (nunca los guardes en disco), oculta la ventana y deja un ícono en la bandeja del sistema (junto al reloj de Windows) con opciones básicas: *Estado: Activo*, *Cambiar API Key* y *Salir*.

---

## Paso 4: Compilar a binario nativo con Nuitka

Evita usar PyInstaller para la versión final, ya que sus ejecutables se descomprimen fácilmente dejando ver tus archivos `.py`. Usa **Nuitka**, que traduce tu código Python a C y lo compila a un binario nativo real.

1. **Instalación:**
   ```bash
   pip install nuitka ordered-set zstandard
   ```
   *(Nuitka descargará automáticamente un compilador C ligero como MinGW64 si no tienes Visual Studio Build Tools).*

2. **Comando de compilación para producción:**
   ```bash
   python -m nuitka ^
     --standalone ^
     --onefile ^
     --windows-console-mode=disable ^
     --enable-plugin=tk-inter ^
     --output-filename=AsistenteMCP.exe ^
     main.py
   ```

3. **Verificación:**
   * Prueba `AsistenteMCP.exe` en una carpeta vacía (o en otra PC/máquina virtual) para confirmar que inicia sin ventana negra, abre la interfaz de activación y responde a tus atajos de teclado.

---

## Paso 5: Distribución y actualización continua

* **Entrega:** Sube el archivo `AsistenteMCP.exe` a las descargas de tu producto en Gumroad / Lemon Squeezy o a un enlace directo de Google Drive / GitHub Releases. Cada usuario recibe el mismo ejecutable limpio, pero necesita su propia clave única para desbloquearlo.
* **Actualizaciones instantáneas sin reenviar el `.exe`:**
  * Como los *system prompts* y parámetros de comportamiento se descargan desde tu PaaS cada vez que el usuario abre el programa, cualquier mejora que hagas en la precisión de las respuestas o en el formato JSON se aplicará automáticamente a todos tus usuarios la próxima vez que inicien la app.
* **Control de versiones mínimo:** Agrega un campo `"min_version": "1.0.0"` en la respuesta de tu PaaS; si algún día cambias los atajos de teclado o el motor de captura y necesitas que todos actualicen el `.exe`, tu cliente mostrará un aviso automático de *"Nueva versión disponible"*.