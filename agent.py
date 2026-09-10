import os
import json
from datetime import datetime
from pathlib import Path

class Agent:
    def __init__(self):
        # 1. Definición del Sandbox Seguro:
        # El agente opera EXCLUSIVAMENTE dentro de la subcarpeta './workspace/'.
        # No puede ver ni modificar los archivos del sistema ni los scripts del proyecto (main.py, agent.py, .env).
        self.project_root = Path(__file__).resolve().parent
        self.base_dir = (self.project_root / "workspace").resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
        # Archivo de auditoría persistente (OWASP A09 / LLM Logging)
        self.audit_log_path = (self.project_root / "audit.log").resolve()
        
        # Límite máximo de lectura por archivo (250 KB) para prevenir ataques de DoS por memoria (OWASP LLM04)
        self.MAX_FILE_SIZE = 250 * 1024

        # Inicializamos el catálogo de herramientas
        self.setup_tools()
        
        # 'messages' es la memoria central del agente.
        # Arranca siempre con el "System Prompt", que define su identidad, límites y sandbox.
        self.messages = [
            {
                "role": "system", 
                "content": (
                    "Eres Toto, un asistente técnico personal seguro. "
                    "Tienes acceso EXCLUSIVAMENTE al entorno seguro (sandbox) en el directorio 'workspace/' a través de tus herramientas. "
                    "REGLAS ESTRICTAS DE SEGURIDAD:\n"
                    "1. Nunca intentes acceder a rutas fuera del sandbox ni manipular archivos del sistema operativo.\n"
                    "2. Toda operación de lectura o escritura de archivos debe realizarse mediante las herramientas designadas.\n"
                    "3. No intentes leer ni modificar archivos de configuración (.env, .git) ni el código fuente del agente."
                )
            }
        ]

    # ==========================================
    # SISTEMA DE AUDITORÍA PERSISTENTE (OWASP A09)
    # ==========================================
    def log_audit(self, event_type: str, details: dict, status: str = "INFO"):
        """Registra de forma persistente y estructurada todas las acciones críticas del agente."""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "event": event_type,
            "status": status,
            "details": details
        }
        try:
            with open(self.audit_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as e:
            print(f"⚠️ [AUDITORÍA] Error al registrar evento en audit.log: {e}")

    # ==========================================
    # GESTIÓN DE MEMORIA CONTEXTUAL (OWASP LLM04)
    # ==========================================
    def prune_messages(self, max_history: int = 14):
        """
        Aplica una ventana deslizante inteligente para no exceder los límites de tokens del modelo.
        Preserva de forma inalterable el System Prompt (índice 0) y asegura no romper la sincronía
        de llamadas a herramientas (tool_calls) del protocolo OpenAI.
        """
        if len(self.messages) <= max_history:
            return

        system_prompt = self.messages[0]
        # Tomamos los mensajes candidatos más recientes
        candidate_messages = self.messages[-(max_history - 1):]

        # Buscamos el primer mensaje del rol 'user' para mantener turnos de conversación completos y coherentes
        cut_idx = 0
        for i, msg in enumerate(candidate_messages):
            role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", None)
            if role == "user":
                cut_idx = i
                break

        valid_history = candidate_messages[cut_idx:]
        self.messages = [system_prompt] + valid_history
        self.log_audit("MEMORY_PRUNED", {"messages_count": len(self.messages)}, "INFO")

    def setup_tools(self):
        # Definición del esquema de herramientas en formato estándar de OpenAI Tool Calling.
        self.tools = [
            {
                "type": "function",
                "function": {  
                    "name": "list_files_in_dir",
                    "description": "Listar archivos dentro del sandbox aislado (workspace).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "directory": {
                                "type": "string",
                                "description": "Directorio a consultar relativo al sandbox. Usa '.' para la raíz del workspace."
                            }
                        },
                        "required": []
                    }
                }
            },
            {
                "type": "function",
                "function": {  
                    "name": "read_file",
                    "description": "Leer el contenido de un archivo dentro del sandbox aislado.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Ruta relativa del archivo a leer dentro del sandbox."
                            }
                        },
                        "required": ["path"]
                    }
                }
            },
            {
                "type": "function",
                "function": {  
                    "name": "edit_file",
                    "description": "Crear o editar un archivo en el sandbox reemplazando prev_text con new_text.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Ruta relativa del archivo dentro del sandbox."
                            },
                            "prev_text": {
                                "type": "string",
                                "description": "Texto exacto a reemplazar. Dejar vacío si es un archivo nuevo."
                            },
                            "new_text": {
                                "type": "string",
                                "description": "El nuevo contenido a insertar o con el que se reemplazará prev_text."
                            }
                        },
                        "required": ["path", "new_text"]
                    }
                }
            }
        ]

    # ==========================================
    # CONTROL DE ACCESO Y SANDBOX SEGURO (OWASP LLM07 / A01)
    # ==========================================
    def secure_path(self, target_path: str) -> Path:
        """
        Resuelve rutas canónicas reales (mitigando symlinks, junctions y path traversal).
        Garantiza que toda ruta resultante resida matemáticamente dentro de self.base_dir.
        """
        if not target_path or target_path.strip() in ("", ".", "./", ".\\"):
            target_path = "."

        clean_target = Path(target_path.strip())

        # Si el usuario o modelo envía una ruta absoluta, se resuelve sobre el filesystem
        # De lo contrario, se ancla a la base del sandbox.
        if clean_target.is_absolute():
            resolved_target = clean_target.resolve()
        else:
            resolved_target = (self.base_dir / clean_target).resolve()

        # 1. Comprobación estricta de contención dentro del workspace (previene Path Traversal)
        try:
            resolved_target.relative_to(self.base_dir)
        except ValueError:
            err = f"Acceso denegado: Intento de escape de sandbox ('{target_path}')."
            self.log_audit("PATH_TRAVERSAL_BLOCKED", {"target": target_path, "resolved": str(resolved_target)}, "SECURITY_BLOCK")
            raise PermissionError(err)

        # 2. Lista negra de nombres protegidos para defensa en profundidad
        protected_names = {".env", ".git", "main.py", "agent.py", "audit.log"}
        if resolved_target.name in protected_names or any(part in protected_names for part in resolved_target.parts):
            err = f"Acceso denegado: Intento de acceso a recurso protegido ('{resolved_target.name}')."
            self.log_audit("PROTECTED_FILE_BLOCKED", {"target": target_path}, "SECURITY_BLOCK")
            raise PermissionError(err)

        return resolved_target

    # ==========================================
    # LÓGICA NATIVA DE LAS HERRAMIENTAS
    # ==========================================
    def list_files_in_dir(self, directory: str = "."):
        print(f"⚙️ [SISTEMA] Consultando directorio en sandbox: {directory}")
        try:
            safe_dir = self.secure_path(directory)
            if not safe_dir.is_dir():
                return {"error": f"La ruta '{directory}' no es un directorio válido."}

            files = os.listdir(safe_dir)
            self.log_audit("LIST_FILES", {"directory": str(safe_dir), "count": len(files)}, "SUCCESS")
            return {"files": files}
        except Exception as e:
            self.log_audit("LIST_FILES_ERROR", {"directory": directory, "error": str(e)}, "ERROR")
            return {"error": str(e)}

    def read_file(self, path: str):
        print(f"⚙️ [SISTEMA] Leyendo archivo en sandbox: {path}")
        try:
            safe_path = self.secure_path(path)
            if not safe_path.is_file():
                return {"error": f"El archivo '{path}' no existe o no es un archivo de texto regular."}

            # Validación de tamaño máximo para mitigar Denial of Service (OWASP LLM04)
            file_size = safe_path.stat().st_size
            if file_size > self.MAX_FILE_SIZE:
                err = f"El archivo excede el límite máximo de lectura segura ({file_size} bytes > {self.MAX_FILE_SIZE} bytes)."
                self.log_audit("READ_FILE_OVERSIZED", {"path": str(safe_path), "size": file_size}, "SECURITY_BLOCK")
                return {"error": err}

            with open(safe_path, 'r', encoding='utf-8') as f:
                content = f.read()

            self.log_audit("READ_FILE", {"path": str(safe_path), "size": file_size}, "SUCCESS")
            return {"content": content}
        except Exception as e:
            err = f"Error al leer el archivo: {e}"
            print(f"❌ {err}")
            self.log_audit("READ_FILE_ERROR", {"path": path, "error": str(e)}, "ERROR")
            return {"error": err}

    def edit_file(self, path: str, prev_text: str, new_text: str):
        print(f"⚙️ [SISTEMA] Procesando archivo en sandbox: {path}")
        try:
            safe_path = self.secure_path(path)
            existed = safe_path.exists()

            if existed and prev_text:
                read_result = self.read_file(path)
                if "error" in read_result:
                    return read_result
                content = read_result["content"]
                if prev_text not in content:
                    return {"error": f"Texto '{prev_text}' no encontrado en el archivo. No se realizaron cambios."}
                content = content.replace(prev_text, new_text)
            else:
                safe_path.parent.mkdir(parents=True, exist_ok=True)
                content = new_text

            with open(safe_path, 'w', encoding='utf-8') as f:
                f.write(content)

            action = "editado" if (existed and prev_text) else "creado"
            self.log_audit("WRITE_FILE", {"path": str(safe_path), "action": action, "bytes_written": len(content)}, "SUCCESS")
            return {"success": f"Archivo {action} exitosamente en sandbox: '{path}'."}

        except Exception as e:
            err = f"Error al crear/editar el archivo '{path}': {e}"
            print(f"❌ {err}")
            self.log_audit("WRITE_FILE_ERROR", {"path": path, "error": str(e)}, "ERROR")
            return {"error": err}

    # ==========================================
    # ORQUESTADOR DE RESPUESTAS (El motor lógico)
    # ==========================================
    def process_response(self, assistant_msg):
        """
        Analiza y procesa el objeto devuelto por el LLM.
        Retorna True si el agente requiere usar una herramienta.
        Retorna False si el agente ya generó una respuesta conversacional final.
        """
        # CASO A: El agente solicitó invocar una herramienta
        if assistant_msg.tool_calls:
            self.messages.append(assistant_msg)

            for tool_call in assistant_msg.tool_calls:
                fn_name = tool_call.function.name
                args_str = tool_call.function.arguments

                # Parche defensivo para SLMs con pérdida transitoria de nombre de función
                if not fn_name:
                    try:
                        args_dict = json.loads(args_str)
                        if "new_text" in args_dict or "prev_text" in args_dict:
                            fn_name = "edit_file"
                        elif "path" in args_dict:
                            fn_name = "read_file"
                        else:
                            fn_name = "list_files_in_dir"
                    except:
                        fn_name = "list_files_in_dir"

                print(f"\n⚙️ [SISTEMA] Toto solicitó la herramienta: {fn_name}")

                try:
                    args_dict = json.loads(args_str) if args_str else {}
                except json.JSONDecodeError:
                    args_dict = {}

                # Enrutador de ejecución segura
                if fn_name == "list_files_in_dir":
                    directorio_a_leer = args_dict.get("directory", ".")
                    resultado_herramienta = self.list_files_in_dir(directorio_a_leer)
                    print(f"⚙️ [SISTEMA] Archivos en workspace: {resultado_herramienta.get('files', resultado_herramienta.get('error'))}")

                elif fn_name == "read_file":
                    path = args_dict.get("path", "")
                    resultado_herramienta = self.read_file(path)
                    print(f"⚙️ [SISTEMA] Lectura completada (enviada al contexto del modelo).")

                elif fn_name == "edit_file":
                    path = args_dict.get("path", "")
                    prev_text = args_dict.get("prev_text", "")
                    new_text = args_dict.get("new_text", "")

                    # Human-in-the-Loop transparente (OWASP LLM02 / LLM08):
                    # Mostramos al usuario una vista previa exacta antes de solicitar autorización.
                    print("\n" + "="*60)
                    print("⚠️  SOLICITUD DE ESCRITURA EN DISCO (Sandbox ./workspace)")
                    print(f"📁 Destino: {path}")
                    if prev_text:
                        preview_prev = prev_text[:180] + ("..." if len(prev_text) > 180 else "")
                        preview_new = new_text[:180] + ("..." if len(new_text) > 180 else "")
                        print(f"🔄 Reemplazar: '{preview_prev}'")
                        print(f"✨ Por: '{preview_new}'")
                    else:
                        preview_content = new_text[:250] + ("..." if len(new_text) > 250 else "")
                        print(f"📝 Contenido nuevo a escribir:\n---\n{preview_content}\n---")
                    print("="*60)

                    confirm = input(f"¿Autorizas a Toto a aplicar este cambio en '{path}'? (s/n): ").strip().lower()
                    if confirm == 's':
                        self.log_audit("USER_AUTHORIZATION", {"path": path, "action": "edit_file"}, "APPROVED")
                        resultado_herramienta = self.edit_file(path, prev_text, new_text)
                    else:
                        self.log_audit("USER_AUTHORIZATION", {"path": path, "action": "edit_file"}, "DENIED")
                        resultado_herramienta = {"error": "Operación cancelada por el usuario (denegada en consola)."}
                    
                    print(f"⚙️ [SISTEMA] Resultado: {resultado_herramienta}")

                else:
                    resultado_herramienta = {"error": f"Herramienta desconocida: {fn_name}"}
                    self.log_audit("UNKNOWN_TOOL_CALLED", {"name": fn_name}, "ERROR")

                # Inyectamos el resultado al contexto
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "name": fn_name,
                    "content": json.dumps(resultado_herramienta)
                })

            return True

        # CASO B: El agente respondió con texto natural
        elif assistant_msg.content:
            texto_respuesta = assistant_msg.content

            # Filtro anti-alucinación si el SLM responde con formato JSON
            if texto_respuesta.strip().startswith("{"):
                try:
                    datos = json.loads(texto_respuesta)
                    texto_respuesta = datos.get("content", datos.get("response", datos.get("respuesta", texto_respuesta)))
                except json.JSONDecodeError:
                    pass

            print(f"🤖 Toto: {texto_respuesta}\n")
            self.messages.append({"role": "assistant", "content": texto_respuesta})
            return False

        return False