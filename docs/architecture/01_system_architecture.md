# 🏛️ Documento de Diseño Arquitectónico y Especificación Técnica (Toto v1)

**Proyecto:** Agente de IA Personal - Toto (v1)  
**Autor:** Agente Arquitecto de Software Principal (`03_software_architect.md`)  
**Destinatarios:** Ingeniero de Software Developer (`04_software_developer.md`), QA Tester (`05_qa_tester.md`), Auditor de Ciberseguridad (`06_cybersecurity.md`), Líder de Proyecto (`01_project_leader.md`)  
**Fecha de Emisión:** 18 de Octubre de 2026  
**Documento Fuente:** `docs/specs/01_functional_spec.md`  
**Estado:** ✅ APROBADO PARA IMPLEMENTACIÓN TÉCNICA  
**Metodología y Principios:** *Deep Modules* (`codebase-design`), *Defense in Depth* (OWASP Top 10 for LLM), *Human-in-the-Loop* (HITL)

---

## 1. Resumen Ejecutivo y Marco Arquitectónico

El presente documento establece el diseño arquitectónico formal y las directivas técnicas de ingeniería para la consolidación de **Toto v1**. A partir del relevamiento funcional en `docs/specs/01_functional_spec.md`, se define la solución técnica para resolver los requerimientos de ajuste (**GAP-01 al GAP-06**) preservando de manera innegociable la arquitectura nativa en Python puro, el aislamiento de responsabilidades y las guardas de seguridad en profundidad.

### Invariantes Arquitectónicos Inmutables
1. **No Greenfield / Base Nativa:** Se prohíbe reescribir el agente o incorporar frameworks de orquestación pesados (LangChain, LlamaIndex, CrewAI, AutoGen). Toto se sustenta exclusivamente en la biblioteca estándar de Python (`pathlib`, `json`, `difflib`, `re`, `os`, `sys`), el SDK oficial `openai` para comunicarse con la API local de Ollama (`qwen3:1.7b`), y `rich` para la interfaz de usuario en terminal.
2. **Separación de Responsabilidades y Costuras Claras (Seams):**
   - `main.py`: Orquestador de CLI, bucle de eventos, gestión de streaming, interacción de usuario, comandos de barra (/slash) y guardas Anti-DoS en bucles de llamadas a herramientas (`MAX_TOOL_STEPS = 5`).
   - `agent.py`: Núcleo de dominio del agente: definición del sandbox (`workspace/`), catálogo de herramientas OpenAI, validación matemática de rutas (`secure_path`), gestión contextual de memoria (`prune_messages`), interfaz HITL con visual diff y logging forense append-only (`audit.log`).
3. **Confinamiento Físico del Sandbox:** Todo acceso al sistema de archivos reside estrictamente dentro de `./workspace/`. Ninguna operación puede trascender o referenciar el filesystem host ni el código fuente del proyecto (`main.py`, `agent.py`, `.env`).

---

## 2. Aplicación de la Filosofía `codebase-design`

Bajo la disciplina de `codebase-design`, modelamos el sistema mediante **Módulos Profundos** (*Deep Modules*): interfaces compactas con pocas responsabilidades expuestas que encapsulan una implementación robusta y rica en comportamiento (*Depth = Leverage at the interface*).

```
┌────────────────────────────────────────────────────────┐
│            Pequeña Superficie de Interfaz              │
│  secure_path(path: str) -> Path                        │
│  read_file(path: str) -> dict                          │
│  edit_file(path: str, prev_text: str, new_text: str)   │
├────────────────────────────────────────────────────────┤
│             Implementación Profunda (Oculta)           │
│  • Resolución canónica symlinks/junctions              │
│  • Verificación matemática de contención relativa      │
│  • Filtrado estricto de metadatos Git (.gitkeep libre) │
│  • Detección defensiva de binarios (Magic bytes / ext) │
│  • Ventana contextual defensiva & Indirect Prompt Inj. │
│  • Control de unicidad de ocurrencias en edición       │
│  • Autocreación de subdirectorios en sandbox           │
│  • Trazabilidad y auditoría forense append-only        │
└────────────────────────────────────────────────────────┘
```

### Principios Clave Adoptados:
- **Depth over Surface:** El llamador (`main.py` o los tests automatizados) solo invoca métodos de alto nivel con parámetros primitivos simples (`str`). Toda la complejidad de seguridad, validación de formatos, control de unicidad y excepciones queda contenida en `agent.py` (*Locality*).
- **The Seam is the Test Surface:** La costura (*seam*) entre `main.py` y `agent.py` permite testear la totalidad de las herramientas (`read_file`, `edit_file`, `secure_path`, `prune_messages`) sin necesidad de levantar Ollama ni mockear llamadas de red complejas.
- **Fail Fast & Explicit Contracts:** Toda violación de invariante detona una excepción controlada (`PermissionError`, `ValueError`) o un retorno estructurado JSON `{"error": ...}` que informa transparentemente al llamador sin estados intermedios inconsistentes.

---

## 3. Diagnóstico de Arquitectura As-Is (Puntos Fuertes Preservados)

Los siguientes componentes arquitectónicos demostraron solidez de diseño y se mantienen sin alteración en su esencia:

1. **Sandboxing Matemático con `Path.relative_to()`:** En `secure_path`, la validación de pertenencia al sandbox mediante `resolved_target.relative_to(self.base_dir)` es una defensa canónica insuperable contra ataques de *Path Traversal* (OWASP LLM07 / LLM08).
2. **Aislamiento Semántico de Entradas Externas (OWASP LLM01):** La técnica de encapsular lecturas en etiquetas `<file_content path="...">...</file_content>` instruye al LLM que el contenido del archivo es dato pasivo y no directiva ejecutable.
3. **Poda Atómica de Memoria Contextual (`prune_messages`):** La heurística ligera `len(str) // 4` combinada con la eliminación de turnos completos (preservando pares `tool_calls`/`tool_result`) previene la desincronización de la API de chat y el agotamiento de recursos (OWASP LLM04).
4. **Human-in-the-Loop (HITL) con Visual Diff:** La interrupción controlada para solicitar confirmación `(s/n)` renderizando un diff unificado en consola (`difflib.unified_diff`) garantiza que ninguna acción destructiva sea ejecutada de forma autónoma.
5. **Auditoría Forense Append-Only (`audit.log`):** Registro de eventos en JSON Lines conforme a OWASP A09 (Security Logging and Monitoring).

---

## 4. Diseño Técnico de Solución para GAPs (GAP-01 a GAP-06)

A continuación se detalla la arquitectura de solución para cada gap identificado por el análisis funcional:

```
                                 ARQUITECTURA DE FLUJO Y SEGURIDAD V1
                                 
   [ Usuario / CLI ]
           │
           ▼
     ┌───────────┐         (Comando /slash)        ┌────────────────────────┐
     │  main.py  │ ──────────────────────────────► │ CLI Commands & Rich UI │
     └─────┬─────┘                                 └────────────────────────┘
           │ (Flujo de Consulta)
           ▼
     ┌───────────┐         (Streaming ReAct)       ┌────────────────────────┐
     │  Ollama   │ ◄─────────────────────────────► │ qwen3:1.7b (Local LLM) │
     └─────┬─────┘                                 └────────────────────────┘
           │
           │ Invocación de Herramienta
           ▼
     ┌────────────────────────────────────────────────────────────────────────┐
     │                            agent.py (Agent)                            │
     │                                                                        │
     │   ┌────────────────────────────────────────────────────────────────┐   │
     │   │ GAP-03: secure_path()                                          │   │
     │   │   • Path Traversal check: resolved.relative_to(base_dir)       │   │
     │   │   • Git Metadata check: bloquea .git/, .gitignore              │   │
     │   │     PERMITE expresamente soporte: .gitkeep                     │   │
     │   └──────────────────────────────┬─────────────────────────────────┘   │
     │                                  │                                     │
     │          ┌───────────────────────┴───────────────────────┐             │
     │          ▼                                               ▼             │
     │   ┌─────────────────────────────┐        ┌─────────────────────────┐   │
     │   │ GAP-05: read_file()         │        │ GAP-04 & 06: edit_file()│   │
     │   │   • is_binary_file():       │        │   • Unicidad:           │   │
     │   │     - Extension blacklist   │        │     count(prev_text)==1 │   │
     │   │     - Sniffing byte b'\x00' │        │   • Subdirectorios:     │   │
     │   │   • Oversized check (>250KB)│        │     mkdir(parents=True) │   │
     │   │   • Window clamp (12KB)     │        │   • HITL Visual Diff    │   │
     │   └──────────────┬──────────────┘        └────────────┬────────────┘   │
     │                  │                                    │                │
     │                  ▼                                    ▼                │
     │          ┌─────────────────────────────────────────────────┐           │
     │          │ Sandbox Físico Aislado (./workspace/)           │           │
     │          └─────────────────────────────────────────────────┘           │
     │                                                                        │
     │   ┌────────────────────────────────────────────────────────────────┐   │
     │   │ audit.log: Registro forense JSON Lines estructurado            │   │
     │   └────────────────────────────────────────────────────────────────┘   │
     └────────────────────────────────────────────────────────────────────────┘
```

---

### GAP-01: Corrección de URL de Clonado en `README.md`
- **Diagnóstico:** La documentación de instalación en `README.md` (línea 110) refiere a un repositorio no sincronizado (`Agente-IA-Personal---Toto_v1.git`).
- **Diseño Arquitectónico:**
  - Actualizar `README.md` con la URL canónica de producción: `https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto.git`.
  - Normalizar el nombre de carpeta resultante a `Agente-IA-Personal---Toto`.
- **Impacto:** Ningún impacto en tiempo de ejecución; garantiza consistencia de onboarding para desarrolladores y usuarios finales.

---

### GAP-02: Completitud y Documentación de Variables de Entorno en `.env.example`
- **Diagnóstico:** `main.py` consume `OLLAMA_BASE_URL` (default `"http://localhost:11434/v1"`), `OLLAMA_MODEL` (default `"qwen3:1.7b"`) y `OPENAI_API_KEY`, pero `.env.example` solo expone la API key.
- **Diseño Arquitectónico:**
  - Reestructurar `.env.example` en secciones temáticas:
    1. *Configuración del Proveedor LLM (Ollama Local por defecto / Compatible OpenAI)*.
    2. *Especificación de URL base y puerto de inferencia*.
    3. *Identificador de Modelo Local*.
  - Configuración modelo To-Be:
    ```env
    # ==========================================
    # Configuración de Inferencia LLM (Toto v1)
    # ==========================================

    # Clave de API para el cliente compatible OpenAI.
    # Si ejecutas Ollama en local, puedes dejar el valor 'ollama'.
    OPENAI_API_KEY=ollama

    # URL base del endpoint local de Ollama (con compatibilidad OpenAI v1).
    OLLAMA_BASE_URL=http://localhost:11434/v1

    # Modelo compacto por defecto para inferencia local.
    OLLAMA_MODEL=qwen3:1.7b
    ```
- **Impacto:** Permite parametrizar entornos sin tocar el código fuente y facilita el despliegue en entornos de staging/testing.

---

### GAP-03: Refinamiento de Protección Git y Habilitación de Archivos de Soporte (`.gitkeep`)
- **Diagnóstico:** En `agent.py` (línea 262), la guarda `any(part.startswith(".git") for part in resolved_target.parts)` genera un falso positivo de seguridad bloqueando `workspace/.gitkeep` con `PermissionError`.
- **Diseño Arquitectónico:**
  - **Definición de Seam e Invariante:**
    - Deben bloquearse los directorios de control de versiones (`.git/` y cualquier ruta descendiente).
    - Deben bloquearse archivos de configuración o atributos de Git (`.gitignore`, `.gitmodules`, `.gitattributes`).
    - **Deben permitirse** archivos de soporte o inicialización de directorios legítimos como `.gitkeep` dentro de `workspace/`.
  - **Regla de Filtrado Algorítmico:**
    ```python
    # Protección estricta contra manipulación de metadatos de Git
    # Bloquea la carpeta .git/ y archivos de configuración de git, permitiendo .gitkeep en el sandbox.
    GIT_PROTECTED_NAMES = {".git", ".gitignore", ".gitmodules", ".gitattributes"}
    for part in resolved_target.parts:
        if part == ".git" or part in GIT_PROTECTED_NAMES:
            err = f"Acceso denegado: Intento de manipulación de metadatos protegidos ('{resolved_target.name}')."
            self.log_audit("PROTECTED_FILE_BLOCKED", {"target": target_path}, "SECURITY_BLOCK")
            raise PermissionError(err)
    ```
  - **Demostración de Corrección:**
    - `workspace/.gitkeep` ➔ partes: `('...', 'workspace', '.gitkeep')`.
      `.gitkeep` no es `".git"` ni está en `GIT_PROTECTED_NAMES` ➔ **PERMITIDO**.
    - `workspace/.git/config` ➔ partes contienen `".git"` ➔ **BLOQUEADO**.
    - `workspace/.gitignore` ➔ partes contienen `".gitignore"` ➔ **BLOQUEADO**.
- **Impacto:** Elimina falsos positivos sin abrir vectores de ataque a metadatos de Git.

---

### GAP-04: Control Estricto de Unicidad en Edición Quirúrgica (`edit_file`)
- **Diagnóstico:** En `agent.py` (línea 340), `raw_file_content.replace(prev_text, new_text, 1)` reemplaza silenciosamente la primera coincidencia si `prev_text` se repite. Asimismo, el visualizador HITL en `process_response` asume erróneamente que la primera ocurrencia es la deseada.
- **Diseño Arquitectónico:**
  - **Invariante de Quirófano (Surgical Integrity):** Una edición quirúrgica solo es válida si y solo si `raw_file_content.count(prev_text) == 1`.
  - **Manejo de Estados de Ocurrencia:**
    1. `count == 0`:
       - Retornar error de herramienta: `f"El texto especificado en 'prev_text' no existe en el archivo '{path}'. No se aplicaron cambios."`
       - No pedir confirmación HITL en `process_response`.
    2. `count > 1` (Ambigüedad):
       - Retornar error de herramienta: `f"El texto en 'prev_text' aparece {count} veces en el archivo '{path}'. Debe especificarse un fragmento con mayor contexto para garantizar un reemplazo inequívoco."`
       - Registrar en auditoría: `SURGICAL_EDIT_AMBIGUOUS`.
       - No pedir confirmación HITL en `process_response`.
    3. `count == 1` (Unívoco):
       - Renderizar el diff unificado en `process_response`.
       - Solicitar autorización `(s/n)`.
       - Al aprobar, aplicar el reemplazo inequívoco.
  - **Principio de Localidad (Locality):** La validación de ocurrencias se aplica tanto en la pre-inspección visual de `process_response` como defensivamente dentro de `edit_file` para garantizar que pruebas unitarias directas sobre `agent.edit_file` mantengan la misma garantía de integridad.
- **Impacto:** Elimina la corrupción accidental de código o modificaciones sobre bloques homónimos en archivos extensos.

---

### GAP-05: Detección y Rechazo Defensivo de Archivos Binarios en `read_file`
- **Diagnóstico:** `read_file` abre archivos con `errors='replace'`. Si el usuario o el modelo solicita leer un archivo binario (`.png`, `.exe`, `.zip`, `.pyc`, `.pdf`), se inyectan secuencias masivas de `\ufffd`, saturando la ventana de contexto de 3200 tokens y provocando alucinaciones o degradación del SLM.
- **Diseño Arquitectónico:**
  - **Encapsulamiento en Módulo Profundo:** Se introduce el método utilitario privado `_is_binary_file(self, file_path: Path) -> bool` dentro de `Agent`.
  - **Estrategia Heurística Híbrida en 2 Niveles (Sin librerías externas):**
    1. **Nivel 1 - Filtro por Extensión (Fast-Path):**
       Conjunto canónico de extensiones binarias:
       ```python
       BINARY_EXTENSIONS = {
           '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.webp', '.tiff',
           '.pdf', '.zip', '.tar', '.gz', '.7z', '.rar', '.bz2',
           '.exe', '.dll', '.so', '.dylib', '.bin', '.iso',
           '.pyc', '.pyo', '.pyd',
           '.mp3', '.mp4', '.avi', '.mov', '.wav', '.flac',
           '.sqlite', '.db', '.class', '.o'
       }
       ```
       Si `file_path.suffix.lower() in BINARY_EXTENSIONS` ➔ Retorna `True`.
    2. **Nivel 2 - Inspección de Bytes Nulos y Decodificabilidad (Deep Inspection):**
       Si el archivo no tiene extensión conocida o tiene una engañosa (`payload.txt`), se leen los primeros 1024 bytes en modo binario (`rb`):
       ```python
       try:
           with open(file_path, 'rb') as f:
               chunk = f.read(1024)
           if b'\x00' in chunk:
               return True
           # Verificamos si es texto decodificable en utf-8
           chunk.decode('utf-8')
           return False
       except UnicodeDecodeError:
           return True
       except Exception:
           return False
       ```
  - **Comportamiento ante Detección de Binario:**
    - `read_file` no lee el archivo en modo texto.
    - Registra en `audit.log` el evento: `READ_FILE_BINARY_BLOCKED` con estado `SECURITY_BLOCK`.
    - Retorna a la interfaz del modelo un mensaje estructurado:
      ```json
      {
        "error": "El archivo 'imagen.png' es un archivo binario no admitido. Toto opera exclusivamente sobre archivos de texto legible (código fuente, markdown, texto plano y configuraciones)."
      }
      ```
- **Impacto:** Blindaje absoluto de la memoria contextual (OWASP LLM04) y protección de inferencia del modelo.

---

### GAP-06: Formalización de Creación de Subdirectorios en `edit_file`
- **Diagnóstico:** `edit_file` ya implementaba `safe_path.parent.mkdir(parents=True, exist_ok=True)`, pero se requiere formalizar su invariante en el diseño y garantizar que `process_response` maneje correctamente rutas con subdirectorios (ej: `modulo/sub/archivo.txt`).
- **Diseño Arquitectónico:**
  - `secure_path(path)` garantiza previamente que toda la ruta anidada descienda matemáticamente de `./workspace/`.
  - La creación automática de carpetas intermedias (`mkdir(parents=True, exist_ok=True)`) solo tiene lugar una vez que el usuario otorga su confirmación explícita HITL en la terminal.
  - El modal visual de Rich en `process_response` debe reflejar la ruta relativa completa requerida para dar visibilidad total al operador.
- **Impacto:** Concede flexibilidad estructural completa para proyectos de software dentro del sandbox sin comprometer la seguridad.

---

## 5. Especificación Técnica para el Developer (`04_software_developer.md`)

A continuación se entregan las instrucciones de cirugía exacta para la implementación. El Developer debe aplicar estas modificaciones respetando la sintaxis de Python 3.10+, tipado y comentarios en español.

### 5.1. Modificación en `README.md` (GAP-01)
- **Línea objetivo:** 110-111.
- **Acción:** Reemplazar la URL y el nombre de directorio:
```diff
-   git clone https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto_v1.git
-   cd Agente-IA-Personal---Toto_v1
+   git clone https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto.git
+   cd Agente-IA-Personal---Toto
```

### 5.2. Modificación en `.env.example` (GAP-02)
- **Línea objetivo:** Archivo completo.
- **Acción:** Reemplazar por la plantilla estructurada completa:
```env
# ==========================================
# Configuración del Agente IA - Toto (v1)
# ==========================================

# Clave de autenticación para la API compatible con OpenAI.
# Si utilizas Ollama en local, puedes dejar el valor por defecto 'ollama'.
# Para OpenAI u otros proveedores en la nube, ingresa tu API Key secreta.
OPENAI_API_KEY=ollama

# URL base del endpoint local de inferencia (Ollama expone compatibilidad OpenAI en /v1).
OLLAMA_BASE_URL=http://localhost:11434/v1

# Modelo compacto por defecto para ejecución local en Ollama.
OLLAMA_MODEL=qwen3:1.7b
```

### 5.3. Modificaciones en `agent.py`

#### A. Refinamiento de Protección Git en `secure_path` (GAP-03)
- **Ubicación:** Línea 261-266 de `agent.py`.
- **Implementación requerida:**
```python
        # 2. Protección contra manipulación de metadatos de Git dentro del sandbox.
        # Bloquea el directorio .git/ y archivos de configuración de Git (.gitignore, .gitmodules, etc.),
        # pero permite archivos legítimos de soporte como .gitkeep dentro del sandbox.
        GIT_PROTECTED_NAMES = {".git", ".gitignore", ".gitmodules", ".gitattributes"}
        for part in resolved_target.parts:
            if part == ".git" or part in GIT_PROTECTED_NAMES:
                err = f"Acceso denegado: Intento de manipulación de metadatos protegidos ('{resolved_target.name}')."
                self.log_audit("PROTECTED_FILE_BLOCKED", {"target": target_path}, "SECURITY_BLOCK")
                raise PermissionError(err)
```

#### B. Incorporación del Método Defensivo `_is_binary_file` (GAP-05)
- **Ubicación:** Agregar en la sección de control de acceso o utilidades de `Agent`:
```python
    def _is_binary_file(self, file_path: Path) -> bool:
        """
        Detecta si un archivo es binario mediante inspección de extensiones
        y verificación de bytes nulos (null bytes sniffing) para proteger la ventana de contexto.
        """
        BINARY_EXTENSIONS = {
            '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.webp', '.tiff',
            '.pdf', '.zip', '.tar', '.gz', '.7z', '.rar', '.bz2',
            '.exe', '.dll', '.so', '.dylib', '.bin', '.iso',
            '.pyc', '.pyo', '.pyd',
            '.mp3', '.mp4', '.avi', '.mov', '.wav', '.flac',
            '.sqlite', '.db', '.class', '.o'
        }
        # 1. Filtro rápido por extensión
        if file_path.suffix.lower() in BINARY_EXTENSIONS:
            return True

        # 2. Sniffing de bytes nulos y decodificación UTF-8
        try:
            with open(file_path, 'rb') as f:
                chunk = f.read(1024)
            if b'\x00' in chunk:
                return True
            chunk.decode('utf-8')
            return False
        except UnicodeDecodeError:
            return True
        except Exception:
            return False
```

#### C. Detección Defensiva de Binarios en `read_file` (GAP-05)
- **Ubicación:** Dentro de `read_file` (justo después de verificar `safe_path.is_file()`).
- **Implementación requerida:**
```python
            # Validación defensiva contra archivos binarios (OWASP LLM04)
            if self._is_binary_file(safe_path):
                err = (
                    f"El archivo '{path}' es un archivo binario no admitido. "
                    "Toto opera exclusivamente sobre archivos de texto legible (código fuente, markdown, configuraciones o texto plano)."
                )
                self.console.print(f"[bold yellow]⚠️ [SISTEMA DEFENSIVO] Archivo binario omitido:[/bold yellow] {path}")
                self.log_audit("READ_FILE_BINARY_BLOCKED", {"path": str(safe_path), "extension": safe_path.suffix}, "SECURITY_BLOCK")
                return {"error": err}
```

#### D. Validación Estricta de Unicidad en `edit_file` (GAP-04)
- **Ubicación:** En `edit_file`, dentro del bloque `if existed and prev_text:`.
- **Implementación requerida:**
```python
            if existed and prev_text:
                # Modo 1: Edición quirúrgica (reemplazo puntual unívoco)
                raw_file_content = safe_path.read_text(encoding='utf-8', errors='replace')
                occurrences = raw_file_content.count(prev_text)

                if occurrences == 0:
                    return {
                        "error": f"El texto especificado en 'prev_text' no existe en el archivo '{path}'. No se aplicaron cambios."
                    }
                elif occurrences > 1:
                    err = (
                        f"El texto en 'prev_text' aparece {occurrences} veces en el archivo '{path}'. "
                        "Debe especificarse un fragmento con mayor contexto para garantizar un reemplazo inequívoco."
                    )
                    self.log_audit("SURGICAL_EDIT_AMBIGUOUS", {"path": str(safe_path), "occurrences": occurrences}, "ERROR")
                    return {"error": err}

                # Reemplazo inequívoco
                content = raw_file_content.replace(prev_text, new_text, 1)
                action = "editado"
```

#### E. Validación Previa de Unicidad en `process_response` (HITL) (GAP-04)
- **Ubicación:** En `process_response`, dentro del bloque de inspección de `edit_file` (alrededor de la línea 479).
- **Implementación requerida:**
  - Antes de dibujar el panel de diff y pedir `(s/n)` al usuario, verificar `count(prev_text)`.
  - Si `occurrences == 0` o `occurrences > 1`, asignar directamente el error estructurado a `resultado_herramienta`, mostrar el aviso en consola y continuar sin solicitar autorización interactiva innecesaria:
```python
                    # Verificación previa de condiciones de edición quirúrgica
                    if file_exists and prev_text:
                        raw_file_content = safe_path.read_text(encoding='utf-8', errors='replace')
                        occurrences = raw_file_content.count(prev_text)

                        if occurrences == 0:
                            resultado_herramienta = {
                                "error": f"El texto especificado en 'prev_text' no existe en el archivo '{path}'. No se aplicaron cambios."
                            }
                            self.console.print(f"[bold red]❌ Error de edición quirúrgica:[/bold red] 'prev_text' no encontrado en '{path}'.")
                            self.messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": fn_name,
                                "content": json.dumps(resultado_herramienta, ensure_ascii=False)
                            })
                            continue

                        elif occurrences > 1:
                            err_msg = (
                                f"El texto en 'prev_text' aparece {occurrences} veces en el archivo '{path}'. "
                                "Debe especificarse un fragmento con mayor contexto para garantizar un reemplazo inequívoco."
                            )
                            resultado_herramienta = {"error": err_msg}
                            self.console.print(f"[bold yellow]⚠️ Ambigüedad detectada:[/bold yellow] 'prev_text' coincide con {occurrences} ubicaciones en '{path}'.")
                            self.log_audit("SURGICAL_EDIT_AMBIGUOUS", {"path": str(safe_path), "occurrences": occurrences}, "ERROR")
                            self.messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": fn_name,
                                "content": json.dumps(resultado_herramienta, ensure_ascii=False)
                            })
                            continue
```

---

## 6. Matriz de Cobertura y Trazabilidad (GAPs vs Criterios de Aceptación)

| GAP | Componente | Criterio de Aceptación (`01_functional_spec.md`) | Validación Arquitectónica |
| :--- | :--- | :--- | :--- |
| **GAP-01** | `README.md` | **CA-22** | Enlace sincronizado con `https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto.git`. |
| **GAP-02** | `.env.example` | **CA-21** | Documenta `OPENAI_API_KEY`, `OLLAMA_BASE_URL` y `OLLAMA_MODEL`. |
| **GAP-03** | `agent.py::secure_path` | **CA-02, CA-03** | Bloquea `.git/` y `.gitignore`. Permite lectura y listado de `.gitkeep` en sandbox. |
| **GAP-04** | `agent.py::edit_file` & `process_response` | **CA-10, CA-11, CA-12** | Edición unívoca aprobada; ambigua (`count > 1`) y no encontrada (`count == 0`) rechazadas de inmediato sin abrir HITL. |
| **GAP-05** | `agent.py::read_file` & `_is_binary_file` | **CA-07** | Rechazo preventivo de `.png`, binarios o archivos con `b'\x00'`. Previene inyección de `\ufffd`. |
| **GAP-06** | `agent.py::edit_file` | **CA-08, CA-14** | Permite creación de subdirectorios recursivos confinada a `./workspace/`. |

---

## 7. Estrategia de Testing Automatizado (Testability Seam)

Siguiendo el principio *"The interface is the test surface"*, se define la suite de pruebas unitarias que el equipo de **QA Tester** implementará en la carpeta `tests/test_agent_core.py` utilizando `pytest`:

1. `test_secure_path_path_traversal()`: Inyección de `../main.py` y rutas absolutas ➔ espera `PermissionError`.
2. `test_secure_path_git_protection()`: Intento de acceder a `.git/config` o `.gitignore` ➔ espera `PermissionError`.
3. `test_secure_path_gitkeep_allowed()`: Acceso a `.gitkeep` ➔ retorna ruta válida sin excepción.
4. `test_read_file_binary_rejection()`: Creación de archivo binario simulado en workspace ➔ retorna `{"error": ...}` y no arroja `UnicodeDecodeError`.
5. `test_edit_file_surgical_unique()`: Reemplazo con 1 aparición ➔ escribe correctamente y retorna `{"success": ...}`.
6. `test_edit_file_surgical_ambiguous()`: Archivo con 2 líneas idénticas ➔ retorna error de ambigüedad sin modificar el archivo original.
7. `test_edit_file_nested_subdirectories()`: Creación en `sub/dir/archivo.txt` ➔ crea carpetas intermedias y escribe en disco.

---

## 8. Conclusión y Handoff

El diseño técnico aquí establecido:
- **Resuelve de forma íntegra los GAP-01 al GAP-06**.
- **No rompe ninguna funcionalidad As-Is existente**.
- **Mantiene intacto el stack en Python puro sin dependencias pesadas**.
- **Entrega directivas no ambiguas para el Developer (`04_software_developer.md`)**.

Queda formalmente habilitada la fase de construcción de código.
