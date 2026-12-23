import ast
import asyncio
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fake_save import make_save

from erdc.save.locate import SAVE_GLOB

ROOT = Path(__file__).resolve().parent.parent


def load_plugin(folder: Path):
    """Load deck/main.py the way Decky does, with a stand-in for its module."""
    decky = types.ModuleType("decky")
    decky.logger = mock.Mock()
    decky.DECKY_PLUGIN_DIR = str(folder)
    decky.DECKY_PLUGIN_LOG_DIR = str(folder)
    with mock.patch.dict(sys.modules, decky=decky):
        spec = importlib.util.spec_from_file_location("_", ROOT / "deck/main.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class DeckBackendTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.module = load_plugin(self.folder)
        self.plugin = self.module.Plugin()

    def test_save_test_reports_deaths_and_problems(self):
        with mock.patch.dict("os.environ", HOME=str(self.folder)):
            self.assertFalse(asyncio.run(self.plugin.save_test())["ok"])
            save = self.folder / ".local/share/Steam" / SAVE_GLOB.replace("*", "76561190000000000")
            save.parent.mkdir(parents=True)
            save.write_bytes(make_save({1: {"name": "Ranni", "deaths": 42}}))
            result = asyncio.run(self.plugin.save_test())
        self.assertTrue(result["ok"], result)
        self.assertIn("Ranni: 42", result["detail"])

    def run_window(self, script, *calls):
        (self.folder / "overlay_window.py").write_text(script)

        async def run():
            results = [await self.plugin.set_window(lines) for lines in calls]
            process = self.plugin.window
            await self.plugin._unload()
            return results, process

        return asyncio.run(run())

    def test_window_gets_lines_and_ends_with_the_plugin(self):
        script = "import sys, pathlib\npathlib.Path(__file__).with_name('got').write_text(sys.stdin.read())\n"
        results, process = self.run_window(script, ["a"], ["a", "é"])
        self.assertEqual(results, ["", ""])
        self.assertEqual(process.returncode, 0)
        self.assertEqual((self.folder / "got").read_text(), '["a"]\n["a", "\\u00e9"]\n')

    def test_failing_window_is_reported_and_can_be_retried(self):
        results, _ = self.run_window("raise SystemExit(3)", ["a"], ["b"], [])
        self.assertIn("code 3", results[0])
        self.assertIn("code 3", results[1])
        self.assertEqual(results[2], "")


class SharedCodeTest(unittest.TestCase):
    def test_shared_code_needs_only_the_standard_library(self):
        """It also has to run inside Decky, without GTK or installed packages."""
        shared = [p for p in (ROOT / "src/erdc").rglob("*.py") if "desktop" not in p.parts]
        self.assertGreater(len(shared), 5)
        for path in shared:
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    self.assertIn(name.split(".")[0], sys.stdlib_module_names, path)


if __name__ == "__main__":
    unittest.main()
