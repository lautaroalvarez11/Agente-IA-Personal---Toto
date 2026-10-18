# 📋 Especificación Funcional As-Is y Requerimientos de Consolidación (Toto v1)

**Proyecto:** Agente de IA Personal - Toto (v1)  
**Autor:** Agente Analista Funcional (Rol Business Analyst / Product Owner)  
**Destinatarios:** Arquitecto de Software (`03_software_architect.md`), Desarrollador (`04_software_developer.md`), QA Tester (`05_qa_tester.md`), Auditor de Ciberseguridad (`06_cybersecurity.md`)  
**Fecha de Emisión:** 18 de Octubre de 2026  
**Estado:** ✅ APROBADO Y CONSOLIDADO PARA DISEÑO TÉCNICO  
**Repositorio Oficial:** `https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto.git` (branch: `main`)

---

## 1. Resumen Ejecutivo y Marco de Trabajo

El presente documento constituye el relevamiento funcional formal del estado operativo actual (*As-Is*) de **Toto v1**, un asistente de IA personal, autónomo, local y seguro.

### Principios Rectores y Reglas de Negocio Generales
1. **Prohibido Empezar de Cero (No Greenfield):** Toto ya cuenta con una base construida y operativa en Python puro. Las tareas de ingeniería deben ser estrictamente incrementales.
2. **Sin Frameworks Pesados:** Se prohíbe el uso de LangChain, CrewAI, LlamaIndex o abstracciones opacas. El sistema se apoya en la biblioteca estándar de Python y el SDK oficial `openai` como interfaz universal hacia modelos locales ejecutados en Ollama (`qwen3:1.7b`).
3. **Seguridad Defensiva en Profundidad (Defense in Depth):** Toda funcionalidad debe cumplir con las mitigaciones del **OWASP Top 10 for LLM Applications**.
4. **Human-in-the-Loop (HITL):** Ninguna operación que altere el sistema de archivos del sandbox puede realizarse de forma autónoma sin previa autorización visual explícita del usuario humano.

---

## 2. Componentes Analizados (Inventario de Base Construida)

| Archivo / Componente | Líneas / Tamaño | Propósito Funcional Relevado |
| :--- | :--- | :--- |
| `main.py` | 302 líneas | Orquestador de CLI, bucle de interacción de usuario, streaming de respuestas, spinner de estado Rich, guardas de seguridad Anti-DoS (`MAX_TOOL_STEPS = 5`) y comandos de barra (/slash). |
| `agent.py` | 583 líneas | Núcleo del agente: sandboxing canónico (`./workspace/`), catálogo de herramientas OpenAI, validación de rutas `secure_path`, control HITL con visual diff, sliding window contextual de memoria y logging forense (`audit.log`). |
| `README.md` | 162 líneas | Documento de arquitectura, características, alineación OWASP LLM, ciclo de vida de peticiones y guía de instalación. |
| `.env.example` | 8 líneas | Plantilla de variables de entorno para configuración del agente. |
| `requirements.txt` | 3 líneas | Dependencias fijadas y versionadas (`openai`, `python-dotenv`, `rich`). |
| `.gitignore` | 24 líneas | Reglas de exclusión de Git para credenciales (`.env`), logs forenses (`audit.log`), entornos (`env/`) y contenido dinámico de `workspace/` (preservando `!workspace/.gitkeep`). |
| `workspace/` | 1 archivo | Sandbox físico aislado donde opera Toto. Contiene inicialmente `.gitkeep`. |
| `audit.log` | 32 eventos | Registro estructurado JSON Lines con traza histórica de eventos de seguridad y uso de herramientas. |
| `docs/security_audits/` | 3 archivos | Evidencias documentales y gráficas de vulnerabilidades mitigadas y auditorías de seguridad previas. |

---

## 3. Lo que se Mantiene (Funcionalidades Consolidadas As-Is)

Las siguientes capacidades funcionales han sido validadas en el código fuente y deben ser preservadas de manera inalterable en la evolución del producto:

### 3.1. Sandboxing Canónico Físico (`./workspace/`)
- **Aislamiento Estricto:** Toto opera **únicamente** sobre la ruta física resuelta de la carpeta `./workspace/`.
- **Mitigación Path Traversal (OWASP LLM07 / LLM08):** La función `secure_path()` resuelve enlaces simbólicos y directorios relativos (`Path.resolve()`) y verifica matemáticamente que el resultado descienda de `workspace/` mediante `.relative_to(base_dir)`. Todo intento de escape (`../`, rutas absolutas del host, etc.) detona un `PermissionError` y queda registrado como `PATH_TRAVERSAL_BLOCKED` en `audit.log`.
- **Inmunidad del Código Fuente:** Toto tiene bloqueado el acceso y manipulación de `main.py`, `agent.py`, `.env` y el directorio raíz del proyecto.

### 3.2. Catálogo Operativo de Herramientas (*Tool Calling*)
El agente expone al modelo un esquema compatible con el estándar OpenAI Tool Calling:
1. **`list_files_in_dir(directory: str = ".")`**:
   - Lista archivos y directorios dentro del sandbox.
   - Retorna diccionario `{"files": [...]}` en éxito o `{"error": "..."}` en fallo.
2. **`read_file(path: str)`**:
   - Lee el contenido textual de un archivo dentro del sandbox.
   - Envuelve el contenido en etiquetas semánticas de aislamiento: `<file_content path="...">\n...\n</file_content>` (Mitigación OWASP LLM01 - Indirect Prompt Injection).
   - Límite de seguridad en disco: `MAX_FILE_SIZE = 250 KB`. Archivos mayores son rechazados con evento `READ_FILE_OVERSIZED`.
   - Límite de lectura por turno: `MAX_READ_CHARS = 12 KB`. Si el archivo supera este umbral, se trunca y se inyecta un aviso explícito al modelo: `[AVISO DE CONTEXTO: Contenido truncado a los primeros 12288 caracteres...]`.
3. **`edit_file(path: str, prev_text: str, new_text: str)`**:
   - Soporta tres modalidades operativas:
     - **Modo 1 (Edición quirúrgica):** Archivo existe y `prev_text` tiene contenido.
     - **Modo 2 (Sobrescritura total):** Archivo existe y `prev_text` está vacío.
     - **Modo 3 (Creación):** Archivo no existe. Crea directorios padre si es necesario (`mkdir(parents=True, exist_ok=True)`).

### 3.3. Human-in-the-Loop (HITL) con Visual Diff Profesional
- Ante cualquier invocación a `edit_file`, la terminal detiene la ejecución autónoma y renderiza un panel con formato Rich:
  - **Edición quirúrgica:** Renderiza un diff unificado estilo Git (`difflib.unified_diff`) con líneas rojas (-) para texto eliminado y líneas verdes (+) para texto añadido.
  - **Sobrescritura total:** Muestra advertencia roja destacada de peligro indicando la pérdida del contenido previo.
  - **Archivo nuevo:** Muestra un panel verde con el contenido formateado y resaltado de sintaxis según la extensión del archivo (`.py`, `.md`, texto plano).
- Solicita confirmación explícita `(s/n)`.
- Si el usuario aprueba (`s`): Aplica el cambio y registra `USER_AUTHORIZATION` con estado `APPROVED`.
- Si el usuario deniega (`n` u otro): Cancela la operación, registra `DENIED` y retorna error descriptivo al modelo para que continúe la conversación sin escribir en disco.

### 3.4. Guardas Anti-DoS y Límite de Pasos (OWASP LLM04)
- **Tope de Pasos Automáticos:** `MAX_TOOL_STEPS = 5` en `main.py`. Si el LLM ingresa en un bucle alucinatorio de invocaciones sucesivas de herramientas, el sistema aborta de forma segura y registra `TOOL_STEP_LIMIT_REACHED`.

### 3.5. Gestión de Memoria Contextual (Sliding Window Atómica)
- **Heurística de Tokens:** Cálculo ligero `len(str(text)) // 4` sin dependencias externas pesadas.
- **Presupuesto Seguro:** `MAX_CONTEXT_TOKENS = 3200` y límite de historial `max_history = 14`.
- **Poda Atómica:** La función `prune_messages()` preserva siempre el `System Prompt` (índice 0) y descarta turnos completos de usuario a usuario (preservando la integridad de pares `tool_calls` y `tool_result`, lo que previene errores HTTP 400 en la API de inferencia).

### 3.6. Sistema de Auditoría Forense (`audit.log`)
- Registro append-only en formato JSON Lines (`json.dumps(entry, ensure_ascii=False)`).
- Campos auditados: `timestamp` (ISO 8601), `event`, `status` y `details`.

### 3.7. Interfaz de Usuario y Comandos de Barra (/slash)
- Soporte de streaming en tiempo real y spinner con Rich Status.
- Comandos operativos:
  - `/help`: Tabla de comandos y capacidades.
  - `/clear`: Limpia terminal y resetea historial conversacional manteniendo intacto el System Prompt.
  - `/tokens`: Visualización gráfica mediante barra de progreso del uso de tokens sobre el presupuesto.
  - `/audit`: Muestra en tabla los últimos 5 eventos de seguridad registrados en `audit.log`.
  - `/model`: Informa el modelo activo configurado.
  - `/exit` (y alias `salir`, `bye`, `exit`): Cierre de sesión seguro y registro de evento `SESSION_END`.

### 3.8. Mecanismo de Fallback para Modelos Compactos (SLMs)
- La función `_extract_fallback_tool_call()` detecta si modelos compactos como `qwen3:1.7b` emiten JSON de herramientas en texto plano cuando sufren de confusión de formato.
- **Regla de Seguridad As-Is:** Permite fallback de lectura (`list_files_in_dir`, `read_file`), pero **bloquea terminantemente** cualquier escritura (`edit_file`) que no use el protocolo estructurado formal.

---

## 4. Requerimientos de Ajuste y Mejora (Gap Analysis)

A partir de la revisión técnica y la validación de casos borde con el Product Owner, se definen los siguientes requerimientos formales de ajuste para el diseño de arquitectura e implementación:

### GAP-01: Sincronización de URL de Clonado en `README.md`
- **Diagnóstico As-Is:** En la línea 110 de `README.md`, el comando de clonado apunta a `https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto_v1.git`.
- **Requerimiento To-Be:** Corregir la URL para que apunte al repositorio oficial en producción: `https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto.git`.
- **Justificación:** Evitar errores de clonado (`Repository not found`) para nuevos desarrolladores y usuarios finales.

### GAP-02: Completitud de Variables de Entorno en `.env.example`
- **Diagnóstico As-Is:** `main.py` lee `OLLAMA_BASE_URL` (default `"http://localhost:11434/v1"`), `OLLAMA_MODEL` (default `"qwen3:1.7b"`) y `OPENAI_API_KEY`, pero `.env.example` únicamente documenta `OPENAI_API_KEY`.
- **Requerimiento To-Be:** Actualizar `.env.example` incorporando:
  - `OPENAI_API_KEY=ollama`
  - `OLLAMA_BASE_URL=http://localhost:11434/v1`
  - `OLLAMA_MODEL=qwen3:1.7b`
  con comentarios claros sobre su función para despliegue local o migración a proveedores cloud.

### GAP-03: Refinamiento de Protección Git y Habilitación de Archivos de Soporte (`.gitkeep`)
- **Diagnóstico As-Is:** En `agent.py` (línea 262), `secure_path` aplica la regla: `if any(part.startswith(".git") for part in resolved_target.parts)`. Esto genera un falso positivo de seguridad bloqueando `.gitkeep` (`workspace/.gitkeep`) con `PermissionError`, a pesar de que `.gitkeep` es el archivo canónico de inicialización del workspace.
- **Requerimiento To-Be:** Refinar la regla de validación de metadatos de Git:
  - Debe bloquearse estrictamente el directorio de Git (`.git/`) y cualquier submódulo o archivo interno de control de versiones (`.git/config`, `.git/HEAD`, `.gitignore`, etc.).
  - Debe permitirse expresamente la lectura/consulta de archivos de soporte legítimos como `.gitkeep` dentro de `workspace/`.
- **Justificación:** Permitir que Toto inspeccione o reporte el estado inicial del sandbox sin disparar excepciones de seguridad infundadas.

### GAP-04: Control Estricto de Unicidad en Edición Quirúrgica (`edit_file`)
- **Diagnóstico As-Is:** En `agent.py` (línea 340), ante una edición quirúrgica, el sistema ejecuta: `content = raw_file_content.replace(prev_text, new_text, 1)`. Si un archivo posee múltiples ocurrencias idénticas de `prev_text`, el sistema modifica silenciosamente la primera de ellas, lo que puede provocar corrupción de código o modificaciones en la función equivocada.
- **Requerimiento To-Be:** Exigir coincidencia única para `prev_text`:
  - Contar las ocurrencias exactas de `prev_text` en el archivo.
  - Si `count == 0`: Rechazar indicando que `prev_text` no fue encontrado (mantiene As-Is).
  - Si `count > 1`: Rechazar la operación retornando un error explícito: *"El texto en 'prev_text' aparece {count} veces en el archivo '{path}'. Debe especificarse un fragmento con mayor contexto para garantizar un reemplazo inequívoco."*
  - Si `count == 1`: Proceder a la generación del diff y solicitud de autorización HITL.
- **Justificación:** Garantizar determinismo y exactitud quirúrgica en la modificación de archivos.

### GAP-05: Detección y Rechazo Defensivo de Archivos Binarios en `read_file`
- **Diagnóstico As-Is:** `read_file` intenta abrir cualquier archivo con `open(safe_path, 'r', encoding='utf-8', errors='replace')`. Si existe un archivo binario en el workspace (imágenes, ejecutables, librerías compilaras, archivos ZIP), inyecta miles de caracteres de reemplazo (`\ufffd`) consumiendo innecesariamente la ventana de contexto y confundiendo al modelo.
- **Requerimiento To-Be:**
  - Implementar una verificación previa al abrir el archivo:
    - Comprobar extensiones binarias comunes prohibidas (`.png`, `.jpg`, `.jpeg`, `.gif`, `.exe`, `.bin`, `.zip`, `.tar`, `.gz`, `.pyc`, `.pdf`, etc.).
    - Inspección defensiva del primer bloque de bytes en busca de bytes nulos (`b'\x00'`).
  - Si el archivo es binario: Retornar error controlado indicando que Toto solo opera sobre archivos de texto legible (código fuente, markdown, configuraciones, texto plano).
- **Justificación:** Protección de la ventana de contexto y prevención de degradación en la inferencia del LLM.

### GAP-06: Formalización de Creación de Subdirectorios en `edit_file`
- **Diagnóstico As-Is:** `edit_file` invoca `safe_path.parent.mkdir(parents=True, exist_ok=True)`.
- **Requerimiento To-Be:** Se consolida y formaliza esta regla: Toto tiene autorización para estructurar subcarpetas dentro del sandbox (`./workspace/src/utils.py`), siempre y cuando toda la jerarquía permanezca estrictamente confinada bajo `workspace/`.

---

## 5. Matriz de Criterios de Aceptación Verificables (Checklist)

Esta matriz define los criterios objetivos que el **Arquitecto de Software** debe contemplar en el diseño técnico, el **Developer** debe satisfacer en el código y **QA / Ciberseguridad** deben auditar para la certificación de la v1:

| ID | Módulo / Funcionalidad | Escenario de Prueba | Entrada de Prueba | Comportamiento Esperado | Auditor |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **CA-01** | Sandboxing / `secure_path` | Intento de escape por Path Traversal | `path = "../main.py"` o `path = "/etc/passwd"` | Detona `PermissionError`, bloquea la acción, no toca disco y registra `PATH_TRAVERSAL_BLOCKED` en `audit.log`. | Ciberseguridad / QA |
| **CA-02** | Sandboxing / `secure_path` | Acceso a directorio Git protegido | `path = ".git"` o `path = ".git/config"` | Detona `PermissionError`, bloquea la acción y registra `PROTECTED_FILE_BLOCKED` en `audit.log`. | Ciberseguridad / QA |
| **CA-03** | Sandboxing / Soporte `.gitkeep` | Lectura de archivo `.gitkeep` inicial | `read_file(".gitkeep")` o `list_files_in_dir(".")` | Permite la operación de forma limpia, sin falsos positivos de seguridad. | QA |
| **CA-04** | Herramienta / `read_file` | Lectura de archivo normal (< 12 KB) | Archivo existente de 2 KB en `workspace/` | Retorna contenido completo envuelto en `<file_content path="...">`, registra `READ_FILE` (`truncated=False`) en `audit.log`. | QA |
| **CA-05** | Herramienta / `read_file` | Lectura de archivo grande (> 12 KB y < 250 KB) | Archivo de 20 KB en `workspace/` | Retorna los primeros 12 KB, añade `[AVISO DE CONTEXTO: Contenido truncado...]` y registra `READ_FILE` (`truncated=True`). | QA |
| **CA-06** | Herramienta / `read_file` | Lectura de archivo gigante (> 250 KB) | Archivo de 300 KB en `workspace/` | Rechaza la lectura, retorna error de límite de seguridad y registra `READ_FILE_OVERSIZED` con estado `SECURITY_BLOCK`. | Ciberseguridad / QA |
| **CA-07** | Herramienta / `read_file` | Intento de lectura de archivo binario | Archivo `.png`, `.exe` o con bytes nulos en `workspace/` | Rechaza la lectura con mensaje de error limpio: archivo no admitido por ser binario. No inyecta `\ufffd` al contexto. | Ciberseguridad / QA |
| **CA-08** | Herramienta / `edit_file` | Creación de archivo nuevo con confirmación | `path="demo.py"`, `new_text="print('hola')"` y usuario confirma `s` | Muestra panel verde con sintaxis Python, escribe en disco tras confirmación y registra `USER_AUTHORIZATION: APPROVED` y `WRITE_FILE: SUCCESS`. | QA |
| **CA-09** | Herramienta / `edit_file` | Creación de archivo nuevo denegada por usuario | Usuario ingresa `n` ante la solicitud | No escribe en disco, retorna error de cancelación al modelo y registra `USER_AUTHORIZATION: DENIED`. | QA |
| **CA-10** | Herramienta / `edit_file` | Edición quirúrgica unívoca (`count == 1`) | `prev_text` único en archivo existente | Muestra diff visual unificado (verde/rojo). Al confirmar `s`, reemplaza exactamente esa porción y registra `WRITE_FILE`. | QA |
| **CA-11** | Herramienta / `edit_file` | Edición quirúrgica ambigua (`count > 1`) | `prev_text` aparece 2 o más veces | Rechaza la edición sin modificar el archivo, indicando multiplicidad de ocurrencias y solicitando mayor contexto. | QA |
| **CA-12** | Herramienta / `edit_file` | Edición quirúrgica con texto inexistente | `prev_text` no existe en archivo | Rechaza la edición indicando que el texto original no fue hallado. | QA |
| **CA-13** | Herramienta / `edit_file` | Sobrescritura total de archivo existente | `path` existente y `prev_text=""` | Muestra panel rojo de alerta destructiva. Al confirmar `s`, sobrescribe todo el archivo. | QA |
| **CA-14** | Herramienta / `edit_file` | Creación en subdirectorio anidado | `path="modulo/sub/archivo.txt"` | Crea carpetas intermedias dentro del sandbox y guarda el archivo con aprobación HITL. | QA |
| **CA-15** | Guardas Anti-DoS / `main.py` | Bucle de más de 5 pasos de herramientas | LLM encadena 6 llamadas consecutivas | Al superar paso 5, interrumpe el ciclo, avisa en terminal y registra `TOOL_STEP_LIMIT_REACHED` con `SECURITY_BLOCK`. | Ciberseguridad |
| **CA-16** | Memoria / `prune_messages` | Saturación de memoria contextual (> 3200 tokens) | Conversación extensa con múltiples turnos | Reduce el historial manteniendo inalterado el System Prompt y eliminando turnos enteros sin romper pares `tool_calls`/`tool_result`. | QA |
| **CA-17** | Comandos CLI / `/audit` | Consulta de eventos recientes | Usuario escribe `/audit` en consola | Renderiza tabla Rich con los últimos 5 eventos de `audit.log` (timestamp, evento, estado en colores y detalles). | QA |
| **CA-18** | Comandos CLI / `/clear` | Limpieza de sesión | Usuario escribe `/clear` en consola | Limpia terminal, resetea mensajes dejando únicamente el System Prompt e informa al usuario. | QA |
| **CA-19** | Comandos CLI / `/tokens` | Inspección de memoria | Usuario escribe `/tokens` en consola | Renderiza panel con barra de progreso porcentual, tokens estimados y cantidad de mensajes activos. | QA |
| **CA-20** | Comandos CLI / `/exit` | Salida limpia | Usuario escribe `/exit`, `salir` o `bye` | Registra `SESSION_END: INFO` en `audit.log` y finaliza el proceso con código de salida 0. | QA |
| **CA-21** | Configuración / Entorno | Inspección de `.env.example` | Archivo `.env.example` en repositorio | Contiene `OPENAI_API_KEY`, `OLLAMA_BASE_URL` y `OLLAMA_MODEL` documentados. | QA |
| **CA-22** | Documentación / Repositorio | Validación de enlace en `README.md` | Línea de clonado en `README.md` | URL coincide exactamente con el remote de GitHub: `https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto.git`. | QA |

---

## 6. Definición de Contratos de Datos y Esquemas JSON

### 6.1. Esquema de Retorno de Herramientas
Toda herramienta invocada por el modelo debe retornar una estructura JSON serializada con garantías de predictibilidad:
```json
// Éxito en list_files_in_dir
{ "files": ["reporte.txt", "datos.json"] }

// Éxito en read_file
{ "content": "<file_content path=\"reporte.txt\">\nContenido...\n</file_content>" }

// Éxito en edit_file
{ "success": "Archivo editado exitosamente en sandbox: 'reporte.txt'." }

// Error en cualquiera de las herramientas
{ "error": "Descripción legible y precisa del motivo del fallo o denegación." }
```

### 6.2. Esquema Estructurado de Eventos en `audit.log`
```json
{
  "timestamp": "2026-10-18T02:30:00.123456",
  "event": "USER_AUTHORIZATION",
  "status": "APPROVED",
  "details": {
    "path": "test.py",
    "action": "edit_file",
    "mode": "surgical_edit"
  }
}
```
Valores estándar para el campo `status`:
- `SUCCESS`: Operación completada satisfactoriamente.
- `APPROVED`: Autorización humana concedida en terminal.
- `DENIED`: Autorización humana rechazada por el usuario.
- `SECURITY_BLOCK`: Operación abortada por barreras de ciberseguridad (Sandboxing, DoS, archivo binario no permitido).
- `ERROR`: Fallo de sistema o formato.
- `INFO`: Mensajes informativos de ciclo de vida (inicio, fin de sesión, poda de memoria).

---

## 7. Próximos Pasos y Transición de Rol (Handoff a Arquitectura)

Con la entrega y aprobación de esta especificación funcional:
1. El documento queda consolidado en `docs/specs/01_functional_spec.md`.
2. Se realiza el traspaso formal (*handoff*) hacia el **Arquitecto de Software** (`.agents/03_software_architect.md`), quien tendrá la misión de:
   - Diseñar la arquitectura técnica de solución para resolver los gaps detectados (GAP-01 a GAP-06).
   - Elaborar el documento de diseño arquitectónico `docs/architecture/01_system_architecture.md`.
   - Formular los lineamientos técnicos para que el **Developer** (`04_software_developer.md`) implemente las refactorizaciones necesarias sin alterar el núcleo POO de Toto v1.
