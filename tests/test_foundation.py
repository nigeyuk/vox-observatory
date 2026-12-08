from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class FoundationTests(unittest.TestCase):
    def test_application_modules_compile(self):
        shared = ROOT / "runtime_files.py"
        compile(shared.read_bytes(), str(shared), "exec")
        for component in ("collectors", "database", "renderers"):
            for source in sorted((ROOT / component).glob("*.py")):
                with self.subTest(source=source.relative_to(ROOT)):
                    compile(source.read_bytes(), str(source), "exec")
