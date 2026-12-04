"""Pruebas de intercambio de Tidepool con bases desechables."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tidepool.db import Database, SCHEMA
from tidepool.sync import BATCH, Exchange


def request(sessions=(), after=0, revision=""):
    return {"version": 1, "after": after, "sessions": list(sessions), "revision": revision}


def session(sequence, key, kind="work"):
    return {"seq": sequence, "key": key * 32, "kind": kind, "start": 1796316000000,
            "end": 1796317500000, "seconds": 1500, "completed": True}


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "desktop.db"

    def open_db(self):
        db = Database(self.path)
        self.addCleanup(db.conn.close)
        return db

    def exchange(self):
        conn = sqlite3.connect(self.path)
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        return Exchange(conn)

    def test_old_session_is_preserved_and_assigned_stable_key(self):
        with sqlite3.connect(self.path) as legacy:
            legacy.executescript(SCHEMA)
            legacy.execute("INSERT INTO pomodoro_sessions(kind,started_at,ended_at,seconds) VALUES('work',?,?,1500)",
                           ("2026-12-03 09:00:00", "2026-12-03 09:25:00"))
        db = self.open_db()
        (row,) = db.recent_sessions()
        self.assertEqual(row["seconds"], 1500)
        self.assertRegex(row["sync_key"], r"^[0-9a-f]{32}$")
        self.assertEqual(self.open_db().recent_sessions()[0]["sync_key"], row["sync_key"])
        with sqlite3.connect(self.path.with_suffix(".db.before-bluetooth.bak")) as backup:
            self.assertEqual(backup.execute("SELECT seconds FROM pomodoro_sessions").fetchone()[0], 1500)

    def test_reconnect_combines_sessions_and_refreshes_recurring_task_hierarchy(self):
        db = self.open_db()
        project = db.add_project("Investigación")
        task = db.add_task("Revisar fuentes", project_id=project, due_date="2026-12-03", recurrence="weekly")
        child = db.add_task("Leer metodología", project_id=project, parent_id=task)
        db.add_session("work", datetime(2026, 12, 3, 9), datetime(2026, 12, 3, 9, 25), 1500, task_id=task)
        mobile = session(1, "a")

        first, imported = self.exchange().respond(request([mobile]))
        self.assertEqual(first["ack"], 1)
        self.assertEqual(imported, 1)
        self.assertEqual(len(first["sessions"]), 1)
        self.assertEqual(first["sessions"][0]["project"], "Investigación")
        self.assertEqual(first["catalog"]["tasks"][0]["recurrence"], "weekly")
        self.assertEqual(first["catalog"]["tasks"][1]["id"], child)
        self.assertEqual(first["catalog"]["tasks"][1]["parent_id"], task)
        self.assertEqual(db.total_focus_seconds(), 3000)

        reopened = self.exchange()
        retry, imported = reopened.respond(request([mobile], revision=first["revision"]))
        self.assertNotIn("catalog", retry)
        self.assertEqual(imported, 0)
        self.assertEqual(db.total_focus_seconds(), 3000)
        db.set_task_done(task, True)
        updated, _ = reopened.respond(request(after=retry["next"], revision=retry["revision"]))
        self.assertEqual(len(updated["catalog"]["tasks"]), 4)
        self.assertEqual(updated["catalog"]["tasks"][2]["due_date"], "2026-12-10")
        self.assertEqual(updated["catalog"]["tasks"][3]["parent_id"], updated["catalog"]["tasks"][2]["id"])

    def test_invalid_batch_rolls_back_and_large_history_pages(self):
        db = self.open_db()
        invalid = session(2, "b", kind="unknown")
        exchange = self.exchange()
        with self.assertRaises(ValueError):
            exchange.respond(request([session(1, "a"), invalid]))
        self.assertEqual(db.recent_sessions(), [])

        for _ in range(BATCH + 1):
            db.add_session("work", datetime(2026, 12, 3, 9), datetime(2026, 12, 3, 9, 25), 1500)
        first, _ = exchange.respond(request([session(1, "a")]))
        second, _ = exchange.respond(request(after=first["next"], revision=first["revision"]))
        self.assertTrue(first["more"])
        self.assertEqual(len(first["sessions"]), BATCH)
        self.assertFalse(second["more"])
        self.assertEqual(len(second["sessions"]), 1)
        self.assertNotIn("catalog", second)

    def test_mobile_task_can_carry_a_due_date(self):
        db = self.open_db()
        change = {"change": "1" * 32, "op": "task_create", "key": "a" * 32, "title": "Entregar",
                  "due_date": "2026-12-07"}
        reply, _ = self.exchange().respond(request() | {"version": 2, "changes": [change]})
        self.assertEqual(reply["catalog"]["tasks"][0]["due_date"], "2026-12-07")
        invalid = change | {"change": "2" * 32, "key": "b" * 32, "due_date": "mañana"}
        with self.assertRaises(ValueError):
            self.exchange().respond(request() | {"version": 2, "changes": [invalid]})
        self.assertEqual(len(db.q("SELECT id FROM tasks")), 1)

    def test_mobile_workspace_changes_preserve_hierarchy_and_focus_on_reconnect(self):
        db = self.open_db()
        desktop_project = db.add_project("De Fedora")
        desktop_key = db.one("SELECT sync_key FROM projects WHERE id=?", (desktop_project,))["sync_key"]
        def change(sequence, name, entity, **fields):
            return {"change": f"{sequence:032x}", "op": name, "key": entity * 32, **fields}

        changes = [
            change(1, "project_create", "a", title="De Android", parent=desktop_key),
            change(2, "task_create", "b", title="Tarea", project="a" * 32),
            change(3, "task_create", "c", title="Subtarea", parent="b" * 32),
            change(4, "task_done", "b", done=True),
            change(5, "event_create", "d", title="Cita del teléfono", date="2026-12-15",
                   time="11:30", kind="personal", recurrence="none", notes=""),
        ]
        focus = session(1, "e") | {"task_key": "c" * 32, "project_key": "a" * 32}
        first, imported = self.exchange().respond(request([focus]) | {"version": 2, "changes": changes})
        self.assertEqual(imported, 1)
        self.assertEqual(first["applied"], [item["change"] for item in changes])
        parent, child = first["catalog"]["tasks"]
        folder = next(project for project in first["catalog"]["projects"] if project["sync_key"] == "a" * 32)
        self.assertEqual(folder["parent_id"], desktop_project)
        self.assertEqual(child["parent_id"], parent["id"])
        self.assertEqual(child["project_id"], folder["id"])
        self.assertEqual([parent["done"], child["done"]], [1, 1])
        self.assertEqual(db.project_stats(desktop_project)["seconds"], 1500)
        self.assertEqual(db.recent_sessions()[0]["task_id"], child["id"])
        self.assertEqual(first["catalog"]["events"][0]["start"], "2026-12-15T11:30")

        db.set_task_done(parent["id"], False)
        db.delete_event(first["catalog"]["events"][0]["id"])
        resumed, imported = self.exchange().respond(request([focus]) | {"version": 2, "changes": changes})
        self.assertEqual(imported, 0)
        self.assertEqual(db.total_focus_seconds(), 1500)
        self.assertEqual(len(resumed["catalog"]["tasks"]), 2)
        self.assertEqual(resumed["catalog"]["tasks"][0]["done"], 0)
        self.assertEqual(resumed["catalog"]["events"], [])

    def test_event_edit_from_mobile_preserves_desktop_fields_and_bad_batch_rolls_back(self):
        db = self.open_db()
        project = db.add_project("Pruebas")
        event = db.add_event(title="Recordatorio", calendar_kind="reminders",
                             start="2026-12-03T09:00", end="2026-12-05T11:30", recurrence="weekly",
                             recurrence_until="2026-12-31", description="Nota", project_id=project,
                             location="Sala", reminder_minutes=5)
        db.skip_dates(event, date(2026, 12, 10))
        original, _ = self.exchange().respond(request() | {"version": 2})
        exported = original["catalog"]["events"][0]
        self.assertEqual(exported["skipped"], ["2026-12-10"])
        edit = {"change": "a" * 32, "op": "event_edit", "key": exported["sync_key"], "time": "13:00"}
        bad = {"change": "b" * 32, "op": "task_done", "key": "c" * 32, "done": "no"}
        with self.assertRaises(ValueError):
            self.exchange().respond(request() | {"version": 2, "changes": [edit, bad]})
        self.assertEqual(db.event(event)["start"], "2026-12-03T09:00")

        updated, _ = self.exchange().respond(request() | {"version": 2, "changes": [edit]})
        record = updated["catalog"]["events"][0]
        self.assertEqual(record["end"], "2026-12-05T15:30")
        self.assertEqual(record["skipped"], ["2026-12-10"])
        self.assertEqual(record["recurrence_until"], "2026-12-31")
        self.assertEqual(record["location"], "Sala")
        self.assertEqual(record["reminder_minutes"], 5)
        self.assertEqual(record["project_id"], project)


if __name__ == "__main__":
    unittest.main(verbosity=2)
