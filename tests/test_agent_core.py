import unittest
from pathlib import Path
from agent import Agent

class TestAgentCore(unittest.TestCase):
    def setUp(self):
        self.agent = Agent()
        # Limpieza previa del archivo de prueba si existiera
        self.test_file = self.agent.base_dir / "test_sample.txt"
        if self.test_file.exists():
            self.test_file.unlink()

    def test_secure_path_path_traversal(self):
        """Inyección de ../main.py y rutas absolutas del host deben arrojar PermissionError."""
        with self.assertRaises(PermissionError):
            self.agent.secure_path("../main.py")
        with self.assertRaises(PermissionError):
            self.agent.secure_path("C:/Windows/System32")

    def test_secure_path_git_protection(self):
        """Intento de acceder a .git/ o archivos de control git (.gitignore) deben arrojar PermissionError."""
        with self.assertRaises(PermissionError):
            self.agent.secure_path(".git/config")
        with self.assertRaises(PermissionError):
            self.agent.secure_path(".gitignore")
        with self.assertRaises(PermissionError):
            self.agent.secure_path(".gitmodules")
        with self.assertRaises(PermissionError):
            self.agent.secure_path(".gitattributes")

    def test_secure_path_gitkeep_allowed(self):
        """Acceso a .gitkeep en sandbox es legítimo y no debe ser bloqueado."""
        p = self.agent.secure_path(".gitkeep")
        self.assertEqual(p.name, ".gitkeep")
        self.assertTrue(str(p).startswith(str(self.agent.base_dir)))

    def test_read_file_binary_rejection(self):
        """Archivos binarios deben ser rechazados sin arrojar UnicodeDecodeError."""
        bin_file = self.agent.base_dir / "image.png"
        bin_file.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
        try:
            res = self.agent.read_file("image.png")
            self.assertIn("error", res)
            self.assertIn("archivo binario no admitido", res["error"])
        finally:
            if bin_file.exists():
                bin_file.unlink()

    def test_edit_file_surgical_unique(self):
        """Edición quirúrgica con coincidencia única (count == 1) se aplica exitosamente."""
        f = self.agent.base_dir / "unique.txt"
        f.write_text("Line 1\nTarget Line\nLine 3\n", encoding="utf-8")
        try:
            res = self.agent.edit_file("unique.txt", "Target Line", "Replacement Line")
            self.assertIn("success", res)
            self.assertEqual(f.read_text(encoding="utf-8"), "Line 1\nReplacement Line\nLine 3\n")
        finally:
            if f.exists():
                f.unlink()

    def test_edit_file_surgical_ambiguous(self):
        """Edición quirúrgica con coincidencia múltiple (count > 1) se rechaza por ambigüedad."""
        f = self.agent.base_dir / "ambiguous.txt"
        f.write_text("Repeat\nLine 2\nRepeat\n", encoding="utf-8")
        try:
            res = self.agent.edit_file("ambiguous.txt", "Repeat", "Replaced")
            self.assertIn("error", res)
            self.assertIn("aparece 2 veces", res["error"])
            self.assertEqual(f.read_text(encoding="utf-8"), "Repeat\nLine 2\nRepeat\n")
        finally:
            if f.exists():
                f.unlink()

    def test_edit_file_nested_subdirectories(self):
        """Creación de archivos en subdirectorios anidados crea las carpetas en el sandbox."""
        nested_rel = "sub/dir/test_nested.txt"
        nested_file = self.agent.base_dir / "sub" / "dir" / "test_nested.txt"
        if nested_file.exists():
            nested_file.unlink()
        try:
            res = self.agent.edit_file(nested_rel, "", "Hello Nested")
            self.assertIn("success", res)
            self.assertTrue(nested_file.exists())
            self.assertEqual(nested_file.read_text(encoding="utf-8"), "Hello Nested")
        finally:
            if nested_file.exists():
                nested_file.unlink()
            if (self.agent.base_dir / "sub" / "dir").exists():
                (self.agent.base_dir / "sub" / "dir").rmdir()
            if (self.agent.base_dir / "sub").exists():
                (self.agent.base_dir / "sub").rmdir()

if __name__ == "__main__":
    unittest.main()
