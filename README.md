# Agente de IA Personal - Toto / v1

Bienvenido al repositorio de la versión v1 de **Toto**, mi primer Agente de Inteligencia Artificial Personal.

Mi nombre es **Lautaro Ezequiel Álvarez**.  
Como desarrollador adentrándome en el mundo de la IA, me propuse realizar un proyecto: **construir un agente autónomo desde cero, 100% local, con arquitectura de ciberseguridad defensiva y sin utilizar frameworks pesados** (como LangChain o CrewAI). El objetivo de este proyecto es entender a bajo nivel cómo funciona el razonamiento de un modelo, el protocolo de ejecución de herramientas (*Tool Calling*), la inyección de memoria y la implementación de controles de seguridad basados en estándares internacionales como **OWASP Top 10 for LLMs**.

Este proyecto es la semilla de un ecosistema escalable diseñado con principios de Programación Orientada a Objetos (POO) y programación defensiva en profundidad (*Defense in Depth*).

---

## Características Principales

- **100% Privado y Local:** Funciona sin enviar datos a la nube utilizando [Ollama](https://ollama.com/) en local. Mis archivos y peticiones jamás salen de mi máquina.
- **Uso de Herramientas (Tool Calling Nativo):** Capacidad autónoma para interactuar con el sistema de archivos (listar, leer y crear/editar archivos) mediante el protocolo estándar de OpenAI.
- **Sandbox Estricto (`./workspace/`):** Aislamiento completo entre el código fuente del agente y el espacio de trabajo donde opero.
- **Human-in-the-Loop con Vista Previa:** Control interactivo donde yo visualizo el contenido exacto y el impacto antes de autorizar cualquier modificación.
- **Gestión Inteligente de Memoria Contextual:** Ventana deslizante atómica (*sliding window*) que previene el desbordamiento de tokens y saturación de la memoria RAM.
- **Registro de Auditoría Forense Persistente (`audit.log`):** Traza estructurada en JSON de cada acción, autorización y bloqueo de seguridad ejecutado.

---

## Arquitectura de Ciberseguridad & Cumplimiento OWASP

La seguridad no fue agregada como un parche, sino como un pilar central del diseño. Toto implementa mitigaciones concretas para el **OWASP Top 10 for Large Language Model Applications**:

### Matriz de Alineación OWASP LLM

| Categoría OWASP | Estado | Implementación en Toto v1 |
| :--- | :---: | :--- |
| **LLM01: Prompt Injection** | **Mitigado (Blast Radius = 0)** | Se neutraliza el impacto en el sistema operativo: aunque el modelo sufra *jailbreak*, el código Python confina la ejecución al sandbox sin permisos sobre el host. |
| **LLM02: Insecure Output Handling** | **Cumplido** | Las respuestas y argumentos del LLM se validan rigurosamente. No se evalúa código arbitrario y las escrituras requieren aprobación explícita con diff visual. |
| **LLM03: Training Data Poisoning** | **Cumplido** | Uso de modelos base verificados provistos por Ollama (`qwen3:1.7b`), sin reentrenamientos sobre datos externos no confiables. |
| **LLM04: Model Denial of Service** | **Cumplido** | Límite estricto de llamadas continuas (`MAX_TOOL_STEPS = 5`), tope de lectura de archivos (`MAX_FILE_SIZE = 250 KB`) y poda de memoria contextual. |
| **LLM05: Supply Chain Vulnerabilities**| **Cumplido** | Dependencias acotadas y versionadas en `requirements.txt`, y plantilla segura `.env.example`. |
| **LLM06: Sensitive Information Disclosure**| **Cumplido** | Aislamiento físico de credenciales (`.env`, `.git/`, claves) fuera del alcance de la carpeta del sandbox, reforzado con listas negras en `secure_path`. |
| **LLM07: Insecure Plugin / Tool Design** | **Cumplido** | Resolución de rutas canónicas (`pathlib.Path.resolve()`), mitigando *Path Traversal* (`../`) y vulnerabilidades de enlaces simbólicos (*symlinks*). |
| **LLM08: Excessive Agency** | **Cumplido** | El agente carece de permisos de modificación sobre su propio código (`main.py`, `agent.py`) o de ejecución de comandos de terminal de sistema. |
| **LLM09: Overreliance (Exceso de Confianza)**| **Mitigado** | Interfaz transparente que obliga al usuario a inspeccionar qué texto exacto se va a insertar antes de confirmar la operación. |
| **LLM10: Model Theft** | **Cumplido** | Despliegue 100% on-premise en local mediante pesos abiertos sin exposición de APIs privadas a internet. |

---

### Mecanismos Defensivos en Código

1. **Aislamiento en Sandbox (`Path.resolve()` + `relative_to`):**  
   Toda interacción con archivos se ejecuta en la subcarpeta `./workspace/`. La función `secure_path` resuelve la ruta física final (siguiendo enlaces simbólicos y normalizando `../`). Si la ruta no desciende de forma estricta del workspace, se aborta inmediatamente con un `PermissionError`.
2. **Defensa contra Autocirugía de Código:**  
   Toto tiene bloqueada la manipulación de `main.py`, `agent.py`, `.git` y `.env`. Un agente jamás debe tener permisos de escritura sobre su propio código ejecutable.
3. **Mitigación de DoS por Tool Loops:**  
   En `main.py`, el bucle de razonamiento cuenta con una guarda `MAX_TOOL_STEPS = 5`. Si el modelo entra en un bucle alucinatorio pidiendo herramientas sin parar, el sistema corta la ejecución de forma segura.
4. **Poda Atómica de Memoria Contextual:**  
   Para evitar que conversaciones largas agoten la memoria de contexto (VRAM) o provoquen caídas en Ollama, `prune_messages` aplica una ventana deslizante que siempre conserva el `System Prompt` original (reglas base) y corta en límites limpios de mensajes de usuario, preservando la integridad de pares `tool_call` / `tool_result`.
5. **Auditoría Forense (`audit.log`):**  
   Cada intento de acceso a rutas protegidas, autorizaciones denegadas, ejecuciones exitosas y errores se escribe con marca temporal ISO en `audit.log` para permitir inspección post-incidente.

---

## Decisiones de Arquitectura (El "Por Qué")

1. **Sin Frameworks:** Usar abstracciones ocultas dificulta auditar la seguridad y entender el ciclo de vida del agente. Construir el bucle de eventos, el enrutador de herramientas y el sandbox en Python puro permite control total sobre cada byte procesado.
2. **Estándar OpenAI como Abstracción Universal:** Aunque el modelo corre localmente en Ollama, se utiliza la librería oficial de `openai` modificando el `base_url`. Esto dota al proyecto de estándar industrial: puede pasar de un modelo local de 1.7B a un modelo en la nube cambiando una sola variable de entorno.
3. **Selección del Modelo (`qwen3:1.7b`):** Los Small Language Models (SLMs) frecuentemente sufren de *"Format Confusion"*. Tras pruebas con modelos alternativos, `qwen3:1.7b` demostró un rendimiento superior en seguimiento de instrucciones para estructuración de argumentos JSON y llamada a herramientas.

---

## Estructura del Proyecto

```text
Agente IA - Toto v1/
│
├── docs/                   # Documentación técnica y especificaciones del sistema
│   ├── architecture/       # Diseño de arquitectura de software y diagramas (01_system_architecture.md)
│   └── specs/              # Relevamiento funcional y criterios de aceptación (01_functional_spec.md)
│
├── tests/                  # Suite de pruebas unitarias automatizadas
│   └── test_agent_core.py  # Pruebas del núcleo (Sandboxing, herramientas, HITL y seguridad)
│
├── workspace/              # Sandbox aislado (Único directorio accesible para Toto)
│   └── .gitkeep            # Mantiene la carpeta viva en el repositorio
│
├── .agents/                # Definición de roles de agentes y skills (ignorado en Git)
├── .env.example            # Plantilla segura de variables de entorno
├── .gitignore              # Bloquea archivos
├── requirements.txt        # Dependencias oficiales con control de versiones
├── main.py                 # Orquestador: Bucle con streaming, interfaz Rich y guardas Anti-DoS
├── agent.py                # Núcleo: Sandbox, validación, herramientas y memoria
└── README.md               # Documentación integral de arquitectura, instalación y seguridad
```

---

## Flujo de Ejecución (Ciclo de Vida de una Petición)

1. **Petición del Usuario:** Se ingresa una solicitud por consola (ej: *"Crea un archivo llamado reporte.txt con un resumen"*).
2. **Gestión de Memoria:** `main.py` registra el mensaje y poda el historial si excede el tamaño seguro.
3. **Razonamiento:** Ollama analiza el contexto y emite una solicitud estructurada de *Tool Calling*.
4. **Validación Canónica en Sandbox:** `agent.py` comprueba que la ruta solicitada permanezca dentro de `./workspace/` y no toque archivos prohibidos.
5. **Human-in-the-Loop:** La terminal le muestra al usuario una vista previa clara del contenido a escribir y solicita confirmación `(s/n)`.
6. **Ejecución y Registro de Auditoría:** Si el usuario aprueba, la acción se ejecuta, se guarda el evento en `audit.log` y el resultado se reinyecta al modelo con rol `"tool"`.
7. **Respuesta Final:** Toto recibe la confirmación de la herramienta y responde en lenguaje natural al usuario.

---

## Instalación y Puesta en Marcha

### Requisitos previos
1. [Python 3.10+](https://www.python.org/) instalado.
2. [Ollama](https://ollama.com/) instalado y en ejecución con el modelo descargado:
   ```bash
   ollama run qwen3:1.7b
   ```

### Pasos de Instalación

1. **Clonar el repositorio:**
   ```bash
   git clone https://github.com/lautaroalvarez11/Agente-IA-Personal---Toto.git
   cd Agente-IA-Personal---Toto
   ```

2. **Crear y activar un entorno virtual:**
   - **Windows (PowerShell):**
     ```powershell
     python -m venv env
     .\env\Scripts\Activate.ps1
     ```
   - **Linux / macOS:**
     ```bash
     python3 -m venv env
     source env/bin/activate
     ```

3. **Instalar dependencias fijadas:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configurar el entorno:**
   Copia la plantilla `.env.example` a `.env` y cargar credenciales:
   ```bash
   # En Windows PowerShell:
   Copy-Item .env.example .env
   # En Linux / Mac:
   cp .env.example .env
   ```

5. **Iniciar a Toto:**
   ```bash
   python main.py
   ```

---

## Integraciones Futuras

1. **Integración con Model Context Protocol (MCP):** Conectar herramientas estandarizadas de la industria (browsing seguro, lectura de repositorios) bajo el mismo protocolo de autorización estricta.
2. **Memoria Semántica / RAG Local:** Incorporación de una base de datos vectorial local (ej. ChromaDB) para consulta de documentación técnica sin fuga de datos.
3. **Sandbox Dinámico (`Path.cwd()`):** Configurar `base_dir` para que Toto adopte el directorio de trabajo actual desde donde se invoque el comando en la terminal, manteniendo las defensas de seguridad confinadas a ese proyecto en particular.
4. **Instalación Global en el Sistema:** Empaquetar a Toto con un punto de entrada de consola (`entry_points` en un script `.bat` / `.ps1` accesible desde las Variables de Entorno del Sistema).
5. **Configuración Global de Usuario:** Mover la configuración por defecto (URL de Ollama, modelo) al directorio de usuario (por ejemplo, `~/.toto/config.json`), permitiendo opcionalmente sobrescribirla por proyecto.

---

## Autor
**Lautaro Ezequiel Álvarez**  
LinkedIn: [lautaro-ezequiel-álvarez](https://linkedin.com/in/lautaro-ezequiel-álvarez)