"""Comprueba el lanzador y la recarga con procesos Qt y datos aislados."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tidepool.db import Database


class DesktopTests(unittest.TestCase):
    def test_live_settings_restart_and_source_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(ROOT / "main.py", root)
            shutil.copytree(ROOT / "tidepool", root / "tidepool", ignore=shutil.ignore_patterns("__pycache__"))
            db = Database(root / "data.db")
            db.add_task("Conservar tras actualizar")
            db.set("pomo_work", 36)
            db.conn.close()
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "TIDEPOOL_DB": str(root / "data.db"),
                   "TIDEPOOL_SOCKET": str(root / "desktop.sock")}
            command = [sys.executable, str(root / "main.py")]
            with (root / "desktop.log").open("w+") as log:
                process = subprocess.Popen([*command, "--hidden", "--page", "calendar"], env=env, stdout=log, stderr=log)
                try:
                    def run(*args):
                        return subprocess.run([*command, *args], env=env, capture_output=True, text=True, timeout=6)

                    def wait_for(predicate):
                        deadline = time.monotonic() + 12
                        while time.monotonic() < deadline:
                            if process.poll() is not None:
                                log.seek(0)
                                self.fail(log.read())
                            result = run("--status")
                            if result.returncode == 0:
                                status = json.loads(result.stdout)
                                if predicate(status):
                                    return status
                            time.sleep(0.1)
                        self.fail("La instancia no llegó al estado esperado")

                    before = wait_for(lambda s: s["running"])
                    self.assertEqual(before["page"], "calendar")
                    self.assertFalse(before["visible"])
                    self.assertIn("special_calendars", before["sections"])
                    result = run("--settings")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    wait_for(lambda s: s["settings_visible"] and s["visible"])
                    result = run("--restart")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    # El proceso se reemplaza con exec; conserva la sección y vuelve a Configuración.
                    restarted = wait_for(lambda s: s["instance_id"] != before["instance_id"]
                                         and s["settings_visible"] and s["page"] == "calendar")
                    with (root / "tidepool" / "theme.py").open("a") as source:
                        source.write("\n# Cambio aislado para comprobar la actualización del escritorio.\n")
                    result = run()
                    self.assertEqual(result.returncode, 0, result.stderr)
                    after = wait_for(lambda s: s["revision"] != before["revision"])
                    self.assertNotEqual(after["instance_id"], restarted["instance_id"])
                    self.assertTrue(after["settings_visible"])
                    self.assertEqual(after["page"], "calendar")
                    db = Database(root / "data.db")
                    self.assertEqual(db.task(1)["title"], "Conservar tras actualizar")
                    self.assertEqual(db.get_int("pomo_work"), 36)
                    db.conn.close()
                finally:
                    process.terminate()
                    process.wait(timeout=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
