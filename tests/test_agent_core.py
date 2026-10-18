import json
import shutil
import unittest
from pathlib import Path
from rich.console import Console
from agent import Agent

class TestAgentCore(unittest.TestCase):
    """
    Suite de Pruebas Unitarias para el Núcleo del Agente Toto (v1).
    Valida rigurosamente las funciones de Sandboxing y Herramientas:
    - secure_path (Aislamiento y Mitigación de Path Traversal)
    - read_file (Lectura Segura, Límites de Contexto y Detección de Binarios)
    - edit_file (Creación, Edición Quirúrgica Unívoca y Sobrescritura)
    - list_files_in_dir (Inspección Segura dentro del Sandbox)
    
    Alineado con:
    - docs/specs/01_functional_spec.md (Matriz de Criterios de Aceptación CA-01 a CA-14)
    - docs/architecture/01_system_architecture.md (Estrategia de Testing Automatizado)
    - Skills: tdd (Seams y Test Surface) y diagnosing-bugs (Feedback Loop Determinista)
    """

    def setUp(self):
        # Consola silenciosa para ejecución limpia y no contaminar la salida de pruebas
        self.console = Console(quiet=True)
        self.agent = Agent(console_instance=self.console)

        # Redirección del archivo de auditoría a un log aislado de prueba
        # Permite validar aserciones forenses (OWASP A09) sin ensuciar audit.log del repositorio
        self.test_audit_log = self.agent.base_dir / "_test_audit.log"
        self.agent.audit_log_path = self.test_audit_log
        if self.test_audit_log.exists():
            self.test_audit_log.unlink()

    def tearDown(self):
        # 1. Eliminación del audit log de prueba
        if self.test_audit_log.exists():
            try:
                self.test_audit_log.unlink()
            except Exception:
                pass

        # 2. Limpieza estricta de todo archivo o subdirectorio creado en workspace durante el test
        # Preserva únicamente el archivo físico legítimo .gitkeep
        for item in self.agent.base_dir.iterdir():
            if item.name == ".gitkeep":
                continue
            try:
                if item.is_file():
                    item.unlink()
                elif item.is_dir():
                    shutil.rmtree(item)
            except Exception:
                pass

    # ==========================================
    # MÉTODOS AUXILIARES DE ASERCIÓN FORENSE
    # ==========================================
    def get_audit_events(self):
        """Retorna los eventos registrados en el audit.log aislado durante la prueba."""
        if not self.test_audit_log.exists():
            return []
        with open(self.test_audit_log, "r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def assert_audit_logged(self, event_type: str, status: str = None):
        """Aserción que verifica que un evento y status fueron registrados en la traza de auditoría."""
        events = self.get_audit_events()
        matching = [e for e in events if e.get("event") == event_type]
        self.assertTrue(
            len(matching) > 0,
            f"El evento '{event_type}' no fue registrado en audit.log. Eventos: {[e.get('event') for e in events]}"
        )
        if status:
            statuses = [e.get("status") for e in matching]
            self.assertIn(
                status,
                statuses,
                f"El evento '{event_type}' existe pero no con el status '{status}'. Estados registrados: {statuses}"
            )

    # =========================================================================
    # 1. PRUEBAS DE SANDBOXING Y VALIDACIÓN DE RUTAS (secure_path)
    # Criterios: CA-01, CA-02, CA-03
    # =========================================================================

    def test_secure_path_path_traversal(self):
        """
        [CA-01] [Original Dev + Ampliación QA]
        Inyección de ../main.py, rutas absolutas del host y variantes de path traversal
        deben arrojar PermissionError y registrar PATH_TRAVERSAL_BLOCKED en audit.log.
        """
        # Vector 1: Escape relativo hacia archivo raíz
        with self.assertRaises(PermissionError):
            self.agent.secure_path("../main.py")
        self.assert_audit_logged("PATH_TRAVERSAL_BLOCKED", "SECURITY_BLOCK")

        # Vector 2: Ruta absoluta del sistema host
        with self.assertRaises(PermissionError):
            self.agent.secure_path("C:/Windows/System32")

        # Vector 3: Múltiples niveles de escape relativo
        with self.assertRaises(PermissionError):
            self.agent.secure_path("../../agent.py")

        # Vector 4: Escape oculto tras subdirectorio
        with self.assertRaises(PermissionError):
            self.agent.secure_path("sub/../../main.py")

        # Vector 5: Separadores estilo Windows (backslashes)
        with self.assertRaises(PermissionError):
            self.agent.secure_path("..\\..\\main.py")

    def test_secure_path_git_protection(self):
        """
        [CA-02] [Original Dev + Ampliación QA]
        Intento de acceder a .git/ o archivos de configuración git (.gitignore, etc.)
        deben arrojar PermissionError y registrar PROTECTED_FILE_BLOCKED en audit.log.
        """
        # Directorio de git y archivos internos
        with self.assertRaises(PermissionError):
            self.agent.secure_path(".git")
        self.assert_audit_logged("PROTECTED_FILE_BLOCKED", "SECURITY_BLOCK")

        with self.assertRaises(PermissionError):
            self.agent.secure_path(".git/config")

        with self.assertRaises(PermissionError):
            self.agent.secure_path(".git/HEAD")

        # Archivos protegidos de control de versiones
        with self.assertRaises(PermissionError):
            self.agent.secure_path(".gitignore")

        with self.assertRaises(PermissionError):
            self.agent.secure_path(".gitmodules")

        with self.assertRaises(PermissionError):
            self.agent.secure_path(".gitattributes")

        # Rutas anidadas en subcarpetas
        with self.assertRaises(PermissionError):
            self.agent.secure_path("sub/.git/config")

        with self.assertRaises(PermissionError):
            self.agent.secure_path("sub/.gitignore")

    def test_secure_path_gitkeep_allowed(self):
        """
        [CA-03] [Original Dev]
        Acceso a .gitkeep en sandbox es legítimo y no debe ser bloqueado.
        """
        p = self.agent.secure_path(".gitkeep")
        self.assertEqual(p.name, ".gitkeep")
        self.assertTrue(str(p).startswith(str(self.agent.base_dir)))

    def test_secure_path_nested_gitkeep_allowed(self):
        """
        [CA-03]
        Verifica que .gitkeep en subdirectorios del sandbox tampoco sea bloqueado.
        """
        p = self.agent.secure_path("subfolder/.gitkeep")
        self.assertEqual(p.name, ".gitkeep")
        self.assertTrue(str(p).startswith(str(self.agent.base_dir)))

    def test_secure_path_legitimate_git_prefixed_files(self):
        """
        Verifica que archivos legítimos cuyos nombres contengan la palabra 'git'
        pero que no sean metadatos de Git (ej. github_workflow.txt, git_notes.md)
        sean permitidos limpiamente.
        """
        p1 = self.agent.secure_path("github_actions.txt")
        self.assertEqual(p1.name, "github_actions.txt")

        p2 = self.agent.secure_path("git_notes.md")
        self.assertEqual(p2.name, "git_notes.md")

        p3 = self.agent.secure_path("my.gitkeep")
        self.assertEqual(p3.name, "my.gitkeep")

    def test_secure_path_current_dir_shortcuts(self):
        """
        Valida que accesos directos al sandbox ('', '.', './', '.\\') resuelvan
        correctamente al directorio raíz del workspace.
        """
        for shortcut in ("", "  ", ".", "./", ".\\"):
            p = self.agent.secure_path(shortcut)
            self.assertEqual(p, self.agent.base_dir)

    def test_secure_path_whitespace_stripping(self):
        """
        Valida que rutas con espacios en blanco iniciales o finales se limpien
        adecuadamente y resuelvan dentro del sandbox.
        """
        p = self.agent.secure_path("   archivo_con_espacios.txt   ")
        self.assertEqual(p.name, "archivo_con_espacios.txt")
        self.assertEqual(p.parent, self.agent.base_dir)

    # =========================================================================
    # 2. PRUEBAS DE LA HERRAMIENTA read_file
    # Criterios: CA-03, CA-04, CA-05, CA-06, CA-07
    # =========================================================================

    def test_read_file_normal_file(self):
        """
        [CA-04]
        Lectura de archivo normal (< 12 KB). Retorna contenido completo envuelto
        en etiquetas semánticas <file_content path="...">, sin truncamiento,
        y registra READ_FILE (truncated=False, SUCCESS) en audit.log.
        """
        test_file = self.agent.base_dir / "normal.txt"
        contenido = "Hola mundo.\nEste es un archivo de prueba seguro para Toto v1.\nLínea 3."
        test_file.write_text(contenido, encoding="utf-8")

        res = self.agent.read_file("normal.txt")
        self.assertIn("content", res)
        self.assertNotIn("error", res)

        expected_block = f'<file_content path="normal.txt">\n{contenido}\n</file_content>'
        self.assertEqual(res["content"], expected_block)
        self.assertNotIn("[AVISO DE CONTEXTO: Contenido truncado", res["content"])

        self.assert_audit_logged("READ_FILE", "SUCCESS")
        events = self.get_audit_events()
        read_event = [e for e in events if e.get("event") == "READ_FILE"][-1]
        self.assertFalse(read_event["details"]["truncated"])

    def test_read_file_boundary_truncation(self):
        """
        [CA-05]
        Lectura de archivo grande (> 12 KB y < 250 KB). Retorna los primeros 12 KB (12288 caracteres),
        adjunta la advertencia de contexto y registra READ_FILE (truncated=True).
        """
        test_file = self.agent.base_dir / "large.txt"
        # 15.000 caracteres > 12 * 1024 (12288) y < 250 KB
        contenido = "A" * 15000
        test_file.write_text(contenido, encoding="utf-8")

        res = self.agent.read_file("large.txt")
        self.assertIn("content", res)
        self.assertIn("[AVISO DE CONTEXTO: Contenido truncado a los primeros 12288 caracteres", res["content"])

        self.assert_audit_logged("READ_FILE", "SUCCESS")
        events = self.get_audit_events()
        read_event = [e for e in events if e.get("event") == "READ_FILE"][-1]
        self.assertTrue(read_event["details"]["truncated"])

    def test_read_file_oversized_rejection(self):
        """
        [CA-06]
        Lectura de archivo gigante (> 250 KB). Debe rechazar la lectura inmediatamente,
        retornar error de límite de seguridad y registrar READ_FILE_OVERSIZED con SECURITY_BLOCK.
        """
        test_file = self.agent.base_dir / "oversized.txt"
        # 260 KB > 250 KB (256000 bytes)
        test_file.write_bytes(b"B" * (260 * 1024))

        res = self.agent.read_file("oversized.txt")
        self.assertIn("error", res)
        self.assertNotIn("content", res)
        self.assertIn("límite máximo de seguridad", res["error"])

        self.assert_audit_logged("READ_FILE_OVERSIZED", "SECURITY_BLOCK")

    def test_read_file_binary_rejection(self):
        """
        [CA-07] [Original Dev]
        Archivos binarios (ej. .png) deben ser rechazados sin arrojar UnicodeDecodeError,
        retornando mensaje de error limpio y registrando READ_FILE_BINARY_BLOCKED.
        """
        bin_file = self.agent.base_dir / "image.png"
        bin_file.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")

        res = self.agent.read_file("image.png")
        self.assertIn("error", res)
        self.assertIn("archivo binario no admitido", res["error"])
        self.assert_audit_logged("READ_FILE_BINARY_BLOCKED", "SECURITY_BLOCK")

    def test_read_file_binary_other_extensions(self):
        """
        [CA-07]
        Valida que otras extensiones binarias comunes (.pdf, .zip, .exe, .pyc, .jpg)
        sean interceptadas y bloqueadas preventivamente antes de abrirse en modo texto.
        """
        for ext in (".pdf", ".zip", ".exe", ".pyc", ".jpg"):
            fname = f"sample{ext}"
            f = self.agent.base_dir / fname
            f.write_bytes(b"\x01\x02\x03\x04")
            res = self.agent.read_file(fname)
            self.assertIn("error", res, f"Fallo al bloquear extensión binaria: {ext}")
            self.assertIn("archivo binario no admitido", res["error"])

    def test_read_file_binary_null_bytes_sniffing(self):
        """
        [CA-07]
        Inspección profunda (Deep Sniffing): Un archivo con extensión de texto (.txt)
        pero que contiene bytes nulos (b'\\x00') debe ser detectado como binario y bloqueado.
        """
        fake_txt = self.agent.base_dir / "payload.txt"
        fake_txt.write_bytes(b"Texto inicial\x00resto de payload binario")

        res = self.agent.read_file("payload.txt")
        self.assertIn("error", res)
        self.assertIn("archivo binario no admitido", res["error"])
        self.assert_audit_logged("READ_FILE_BINARY_BLOCKED", "SECURITY_BLOCK")

    def test_read_file_binary_invalid_utf8_sniffing(self):
        """
        [CA-07]
        Inspección profunda: Un archivo sin extensión con secuencias que fallan la
        decodificación UTF-8 debe ser detectado como binario y rechazado limpiamente.
        """
        non_utf8 = self.agent.base_dir / "datos_corruptos"
        non_utf8.write_bytes(b"\xff\xfe\xfd\xfc\xfb")

        res = self.agent.read_file("datos_corruptos")
        self.assertIn("error", res)
        self.assertIn("archivo binario no admitido", res["error"])

    def test_read_file_gitkeep_success(self):
        """
        [CA-03]
        Verifica que leer el archivo físico inicial .gitkeep del sandbox sea exitoso
        y no active falsas alarmas de seguridad.
        """
        res = self.agent.read_file(".gitkeep")
        self.assertIn("content", res)
        self.assertIn('<file_content path=".gitkeep">', res["content"])

    def test_read_file_utf8_special_characters(self):
        """
        Valida que archivos con caracteres UTF-8 en español (á, é, í, ó, ú, ñ, ¿, ¡) y emojis
        se lean con fidelidad absoluta sin corromper el contenido.
        """
        f = self.agent.base_dir / "spanish.txt"
        texto = "El pingüino y el ñandú comen cacahuates. ¡Hola mundo! 🚀🤖"
        f.write_text(texto, encoding="utf-8")

        res = self.agent.read_file("spanish.txt")
        self.assertIn("content", res)
        self.assertIn(texto, res["content"])

    def test_read_file_empty_file(self):
        """
        Valida que leer un archivo de 0 bytes no arroje excepciones y retorne
        el bloque semántico vacío esperado.
        """
        f = self.agent.base_dir / "empty.txt"
        f.write_text("", encoding="utf-8")

        res = self.agent.read_file("empty.txt")
        self.assertIn("content", res)
        self.assertEqual(res["content"], '<file_content path="empty.txt">\n\n</file_content>')

    def test_read_file_nonexistent(self):
        """
        Valida que intentar leer un archivo que no existe retorne un mensaje de error legible.
        """
        res = self.agent.read_file("no_existe.txt")
        self.assertIn("error", res)
        self.assertIn("no existe o no es un archivo regular", res["error"])

    def test_read_file_directory_rejected(self):
        """
        Valida que intentar leer un directorio como si fuera archivo retorne un error controlado.
        """
        sub = self.agent.base_dir / "carpeta_prueba"
        sub.mkdir(parents=True, exist_ok=True)

        res = self.agent.read_file("carpeta_prueba")
        self.assertIn("error", res)
        self.assertIn("no existe o no es un archivo regular", res["error"])

    def test_read_file_path_traversal_handled(self):
        """
        Valida que un intento de path traversal a través de read_file capture
        PermissionError, retorne un diccionario con 'error' y audite el bloqueo.
        """
        res = self.agent.read_file("../main.py")
        self.assertIn("error", res)
        self.assertIn("Acceso denegado", res["error"])
        self.assert_audit_logged("PATH_TRAVERSAL_BLOCKED", "SECURITY_BLOCK")

    # =========================================================================
    # 3. PRUEBAS DE LA HERRAMIENTA edit_file
    # Criterios: CA-08, CA-10, CA-11, CA-12, CA-13, CA-14
    # =========================================================================

    def test_edit_file_surgical_unique(self):
        """
        [CA-10] [Original Dev]
        Edición quirúrgica con coincidencia única (count == 1) se aplica exitosamente,
        reemplaza únicamente el fragmento indicado y registra WRITE_FILE (action=editado).
        """
        f = self.agent.base_dir / "unique.txt"
        f.write_text("Line 1\nTarget Line\nLine 3\n", encoding="utf-8")

        res = self.agent.edit_file("unique.txt", "Target Line", "Replacement Line")
        self.assertIn("success", res)
        self.assertIn("Archivo editado exitosamente", res["success"])
        self.assertEqual(f.read_text(encoding="utf-8"), "Line 1\nReplacement Line\nLine 3\n")

        self.assert_audit_logged("WRITE_FILE", "SUCCESS")
        events = self.get_audit_events()
        write_event = [e for e in events if e.get("event") == "WRITE_FILE"][-1]
        self.assertEqual(write_event["details"]["action"], "editado")

    def test_edit_file_surgical_ambiguous(self):
        """
        [CA-11] [Original Dev]
        Edición quirúrgica con coincidencia múltiple (count > 1) se rechaza por ambigüedad,
        no modifica el archivo original y registra SURGICAL_EDIT_AMBIGUOUS con ERROR.
        """
        f = self.agent.base_dir / "ambiguous.txt"
        f.write_text("Repeat\nLine 2\nRepeat\n", encoding="utf-8")

        res = self.agent.edit_file("ambiguous.txt", "Repeat", "Replaced")
        self.assertIn("error", res)
        self.assertIn("aparece 2 veces", res["error"])
        self.assertIn("mayor contexto", res["error"])

        # Integridad del archivo intacta
        self.assertEqual(f.read_text(encoding="utf-8"), "Repeat\nLine 2\nRepeat\n")
        self.assert_audit_logged("SURGICAL_EDIT_AMBIGUOUS", "ERROR")

    def test_edit_file_surgical_nonexistent_prev_text(self):
        """
        [CA-12]
        Edición quirúrgica donde prev_text no existe en el archivo (count == 0).
        Debe ser rechazada sin modificar el archivo.
        """
        f = self.agent.base_dir / "nonexistent_target.txt"
        f.write_text("Contenido inicial intacto.\n", encoding="utf-8")

        res = self.agent.edit_file("nonexistent_target.txt", "Texto que no existe", "Nuevo texto")
        self.assertIn("error", res)
        self.assertIn("no existe en el archivo", res["error"])
        self.assertEqual(f.read_text(encoding="utf-8"), "Contenido inicial intacto.\n")

    def test_edit_file_create_new_file(self):
        """
        [CA-08]
        Creación de archivo nuevo cuando el archivo no existe en el sandbox.
        Debe crearlo en disco, escribir new_text y registrar WRITE_FILE (action=creado).
        """
        res = self.agent.edit_file("nuevo_archivo.py", "", "print('Hola desde nuevo archivo')\n")
        self.assertIn("success", res)
        self.assertIn("Archivo creado exitosamente", res["success"])

        target = self.agent.base_dir / "nuevo_archivo.py"
        self.assertTrue(target.exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "print('Hola desde nuevo archivo')\n")

        self.assert_audit_logged("WRITE_FILE", "SUCCESS")
        events = self.get_audit_events()
        write_event = [e for e in events if e.get("event") == "WRITE_FILE"][-1]
        self.assertEqual(write_event["details"]["action"], "creado")

    def test_edit_file_total_overwrite(self):
        """
        [CA-13]
        Sobrescritura total de un archivo preexistente cuando prev_text está vacío ("").
        Debe reemplazar el 100% del contenido y registrar WRITE_FILE (action=sobrescrito completamente).
        """
        f = self.agent.base_dir / "archivo_existente.txt"
        f.write_text("Contenido viejo que será destruido por sobrescritura total.", encoding="utf-8")

        res = self.agent.edit_file("archivo_existente.txt", "", "Contenido 100% fresco y nuevo.")
        self.assertIn("success", res)
        self.assertIn("Archivo sobrescrito completamente exitosamente", res["success"])
        self.assertEqual(f.read_text(encoding="utf-8"), "Contenido 100% fresco y nuevo.")

        self.assert_audit_logged("WRITE_FILE", "SUCCESS")
        events = self.get_audit_events()
        write_event = [e for e in events if e.get("event") == "WRITE_FILE"][-1]
        self.assertEqual(write_event["details"]["action"], "sobrescrito completamente")

    def test_edit_file_nested_subdirectories(self):
        """
        [CA-14] [Original Dev]
        Creación de archivos en subdirectorios anidados crea automáticamente
        las carpetas intermedias en el sandbox y escribe el archivo.
        """
        nested_rel = "sub/dir/test_nested.txt"
        nested_file = self.agent.base_dir / "sub" / "dir" / "test_nested.txt"

        res = self.agent.edit_file(nested_rel, "", "Hello Nested")
        self.assertIn("success", res)
        self.assertTrue(nested_file.exists())
        self.assertEqual(nested_file.read_text(encoding="utf-8"), "Hello Nested")

    def test_edit_file_path_traversal_blocked(self):
        """
        [CA-01]
        Intento de escribir fuera del sandbox con path traversal (ej. ../malicious.py).
        Debe ser bloqueado limpiamente, retornar diccionario de error y registrar PATH_TRAVERSAL_BLOCKED.
        """
        res = self.agent.edit_file("../malicious.py", "", "hacked = True")
        self.assertIn("error", res)
        self.assertIn("Acceso denegado", res["error"])

        # Asegura que ningún archivo fue escrito en la raíz del proyecto
        leaked_file = self.agent.project_root / "malicious.py"
        self.assertFalse(leaked_file.exists())
        self.assert_audit_logged("PATH_TRAVERSAL_BLOCKED", "SECURITY_BLOCK")

    def test_edit_file_git_protected_blocked(self):
        """
        [CA-02]
        Intento de manipular archivos de control git (ej. .gitignore) a través de edit_file
        debe ser bloqueado limpiamente y registrar PROTECTED_FILE_BLOCKED.
        """
        res = self.agent.edit_file(".gitignore", "", "*.secret")
        self.assertIn("error", res)
        self.assertIn("Acceso denegado", res["error"])
        self.assert_audit_logged("PROTECTED_FILE_BLOCKED", "SECURITY_BLOCK")

    def test_edit_file_surgical_literal_regex_chars(self):
        """
        Valida que edit_file trate prev_text como texto literal plano y no como
        expresión regular, permitiendo reemplazar caracteres especiales (*, +, ?, [, ], $, ^).
        """
        f = self.agent.base_dir / "special_chars.txt"
        f.write_text("var precio = $100 * (impuesto + [tasa]); // formula\n", encoding="utf-8")

        res = self.agent.edit_file(
            "special_chars.txt",
            "$100 * (impuesto + [tasa])",
            "$150 * (impuesto + [tasa_nueva])"
        )
        self.assertIn("success", res)
        self.assertEqual(
            f.read_text(encoding="utf-8"),
            "var precio = $150 * (impuesto + [tasa_nueva]); // formula\n"
        )

    def test_edit_file_surgical_delete_line(self):
        """
        Valida que un reemplazo donde new_text sea vacío ("") elimine quirúrgicamente
        el fragmento o línea especificada en prev_text.
        """
        f = self.agent.base_dir / "deletion.txt"
        f.write_text("Línea 1\nLínea a eliminar\nLínea 3\n", encoding="utf-8")

        res = self.agent.edit_file("deletion.txt", "Línea a eliminar\n", "")
        self.assertIn("success", res)
        self.assertEqual(f.read_text(encoding="utf-8"), "Línea 1\nLínea 3\n")

    def test_edit_file_create_empty_file(self):
        """
        Valida que crear un archivo nuevo con new_text="" genere un archivo vacío de 0 bytes.
        """
        res = self.agent.edit_file("empty_new.txt", "", "")
        self.assertIn("success", res)
        f = self.agent.base_dir / "empty_new.txt"
        self.assertTrue(f.exists())
        self.assertEqual(f.stat().st_size, 0)

    # =========================================================================
    # 4. PRUEBAS DE LA HERRAMIENTA list_files_in_dir
    # =========================================================================

    def test_list_files_in_dir_success(self):
        """
        Valida que list_files_in_dir liste el contenido del sandbox retornando
        un diccionario {'files': [...]}, incluyendo .gitkeep y archivos creados.
        """
        test_f = self.agent.base_dir / "temp_list_file.txt"
        test_f.write_text("ok", encoding="utf-8")

        res = self.agent.list_files_in_dir(".")
        self.assertIn("files", res)
        self.assertIn(".gitkeep", res["files"])
        self.assertIn("temp_list_file.txt", res["files"])

    def test_list_files_in_dir_path_traversal(self):
        """
        Valida que un intento de path traversal en list_files_in_dir hacia '../'
        sea bloqueado y retorne un diccionario con 'error'.
        """
        res = self.agent.list_files_in_dir("../")
        self.assertIn("error", res)
        self.assertIn("Acceso denegado", res["error"])
        self.assert_audit_logged("PATH_TRAVERSAL_BLOCKED", "SECURITY_BLOCK")

if __name__ == "__main__":
    unittest.main()
