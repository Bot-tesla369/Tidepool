"""Regresiones con SQLite temporal y reloj controlado; no toca los datos personales."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import QDate, Qt
from PyQt6.QtWidgets import QApplication, QScrollArea, QLabel, QDialog
from tidepool.app import MainWindow
from tidepool.audio import SLOTS, sound_path
from tidepool.core import Bus, PomodoroEngine
from tidepool.db import Database, SCHEMA
from tidepool.views.calendar import CalendarView, EventDialog
from tidepool.views.settings import SettingsDialog
from tidepool.views.tasks import TaskPanel
from tidepool.views.special_calendars import BirthdayDialog
from tidepool.views.reminders import ReminderDialog, RemoveDialog
from tidepool.special_calendars import peru_holidays
from tidepool import theme

APP = QApplication.instance() or QApplication([])
APP.setStyle("Fusion")
APP.setPalette(theme.palette())
APP.setStyleSheet(theme.QSS)


class TidepoolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "test.db")
        self.db.set("pomo_sound", 0)
        self.db.set("pomo_notify", 0)
        self.bus = Bus()
        self.now = 10000.0
        self.clock = patch("tidepool.core.time.monotonic", lambda: self.now)
        self.clock.start()
        self.e = PomodoroEngine(self.db, self.bus)
        self.windows = []

    def tearDown(self):
        self.e.timer.stop()
        for w in self.windows:
            if isinstance(w, MainWindow):
                w.really_quit = True
            w.close()
            w.deleteLater()
        APP.processEvents()
        self.clock.stop()
        self.db.conn.close()
        self.tmp.cleanup()

    def advance(self, seconds, engine=None):
        self.now += seconds
        (engine or self.e)._on_timer()

    def flow(self):
        self.e.set_technique("flow")
        return self.e

    def test_flow_budget_and_pause(self):
        e = self.flow()
        self.assertEqual((e.flow["work_goal"], e.flow["break_left"]), (6000, 1200))
        e.start()
        self.advance(200)
        self.assertEqual(e.text(), "03:20")
        e.pause()
        self.advance(500)
        self.assertEqual(e.flow["work_done"], 200)
        self.assertEqual(e.flow["break_left"], 1200)
        e.set_mode("short")
        e.start()
        self.advance(40)
        e.pause()
        self.advance(500)
        self.assertEqual(e.flow["break_left"], 1160)
        e.set_mode("work")
        e.start()
        self.advance(20)
        e.pause()
        self.assertEqual(e.flow["work_done"], 220)
        self.assertEqual(e.flow["break_left"], 1160)

    def test_flow_never_negative_or_automatic(self):
        e = self.flow()
        e.set_mode("short")
        e.start()
        self.advance(5000)
        self.assertEqual(e.flow["break_left"], 0)
        self.assertEqual(e.mode, "work")
        self.assertFalse(e.running)
        e.start()
        self.advance(10000)
        self.assertEqual(e.flow["work_done"], 6000)
        self.assertFalse(e.running)
        e.start()
        self.assertFalse(e.running)
        self.assertEqual(self.db.pomodoros_on(date.today()), 0)
        self.assertEqual(self.db.focus_seconds_on(date.today()), 6000)

    def test_flow_resume_after_reopen(self):
        e = self.flow()
        e.start()
        self.advance(120)
        e.set_mode("short")
        e.start()
        self.advance(75)
        e.pause()
        e._record(False)
        restored = PomodoroEngine(self.db, self.bus)
        self.assertFalse(restored.running)
        self.assertEqual(restored.mode, "short")
        self.assertEqual(restored.flow["break_left"], 1125)
        self.assertEqual(restored.flow["work_done"], 120)

    def test_flow_budget_locked_until_new_block(self):
        e = self.flow()
        self.db.set("flow_work_count", 6)
        self.db.set("flow_break_count", 3)
        e.reload_durations()
        self.assertEqual((e.flow["work_goal"], e.flow["break_budget"]), (9000, 900))
        e.start()
        self.advance(60)
        e.pause()
        self.db.set("pomo_work", 50)
        e.reload_durations()
        self.assertEqual(e.flow["work_goal"], 9000)
        e.reset()
        self.assertEqual(e.flow["work_goal"], 18000)

    def test_switching_technique_preserves_flow(self):
        e = self.flow()
        e.start()
        self.advance(100)
        e.set_technique("pomodoro")
        e.set_mode("short")
        e.set_technique("flow")
        self.assertEqual(e.flow["work_done"], 100)
        self.assertEqual(e.remaining, 5900)

    def test_pomodoro_completion_and_pause_boundary(self):
        self.e.start()
        self.advance(1500)
        self.assertEqual(self.e.cycle, 1)
        self.assertEqual(self.e.mode, "short")
        self.assertTrue(self.e.running)
        self.e.pause()
        self.assertFalse(self.e.running)
        self.assertEqual(self.db.pomodoros_on(date.today()), 1)
        self.e.set_mode("work")
        self.e.start()
        self.now += 1500
        self.e.pause()
        self.assertFalse(self.e.running)
        self.assertEqual(self.db.pomodoros_on(date.today()), 2)

    def test_record_checkpoint_no_double_count_or_pause_time(self):
        e = self.flow()
        e.start()
        self.advance(60)
        e.pause()
        self.advance(100)
        e.checkpoint()
        e.checkpoint()
        self.assertEqual(self.db.focus_seconds_on(date.today()), 60)
        e.start()
        self.advance(60)
        e.pause()
        e._record(False)
        self.assertEqual(self.db.focus_seconds_on(date.today()), 120)

    def test_recurring_task_successor_once_with_subtasks(self):
        today = date.today().isoformat()
        tid = self.db.add_task("Informe", due_date=today, recurrence="daily", notes="Nota")
        self.db.add_task("Revisar", parent_id=tid)
        self.db.set_task_done(tid, True)
        nxt = self.db.one("SELECT * FROM tasks WHERE recurrence_source_id=?", (tid,))
        self.assertEqual(nxt["due_date"], (date.today() + timedelta(days=1)).isoformat())
        self.assertEqual(nxt["notes"], "Nota")
        self.assertEqual(self.db.subtasks(nxt["id"])[0]["done"], 0)
        self.assertEqual(self.db.subtasks(tid)[0]["done"], 1)
        self.db.set_task_done(tid, False)
        self.db.set_task_done(tid, True)
        self.assertEqual(len(self.db.q("SELECT * FROM tasks WHERE recurrence_source_id=?", (tid,))), 1)
        self.assertEqual(self.db.occurrences(date.today(), date.today() + timedelta(days=7)), [])

    def test_monthly_anchor_does_not_drift(self):
        tid = self.db.add_task("Mensual", due_date="2027-01-31", recurrence="monthly")
        self.db.set_task_done(tid, True)
        nxt = self.db.one("SELECT * FROM tasks WHERE recurrence_source_id=?", (tid,))
        self.assertEqual(nxt["due_date"], "2027-02-28")
        self.db.set_task_done(nxt["id"], True)
        nxt2 = self.db.one("SELECT * FROM tasks WHERE recurrence_source_id=?", (nxt["id"],))
        self.assertEqual(nxt2["due_date"], "2027-03-31")

    def test_repetition_until_and_overdue_skips_backlog(self):
        tid = self.db.add_task("Antigua", due_date="2020-01-01", recurrence="daily")
        self.db.set_task_done(tid, True)
        rows = self.db.q("SELECT * FROM tasks WHERE done=0")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["due_date"], (date.today() + timedelta(days=1)).isoformat())
        end = date.today().isoformat()
        tid = self.db.add_task("Fin", due_date=end, recurrence="daily", recurrence_until=end)
        self.db.set_task_done(tid, True)
        self.assertIsNone(self.db.one("SELECT id FROM tasks WHERE recurrence_source_id=?", (tid,)))

    def test_migration_preserves_existing_database(self):
        path = Path(self.tmp.name) / "old.db"
        conn = sqlite3.connect(path)
        conn.executescript(SCHEMA)
        conn.execute("INSERT INTO tasks(title,due_date) VALUES('Original','2026-12-01')")
        conn.execute("INSERT INTO settings VALUES('pomo_work','36')")
        conn.commit()
        conn.close()
        db = Database(path)
        self.assertEqual(db.task(1)["title"], "Original")
        self.assertEqual(db.task(1)["recurrence"], "none")
        self.assertEqual(db.get_int("pomo_work"), 36)
        db.conn.close()
        self.assertEqual(len(list(path.parent.glob("old.db.before-recurrence-*.bak"))), 1)
        db = Database(path)
        self.assertEqual(len(db.tasks()), 1)
        db.conn.close()

    def test_calendar_never_reads_tasks(self):
        self.db.add_task("No debe aparecer", due_date=date.today().isoformat(), due_time="12:00")
        self.db.add_event(title="Clase", start=date.today().isoformat() + "T10:00", end=date.today().isoformat() + "T11:00")
        with patch.object(self.db, "tasks_due_between", side_effect=AssertionError("Calendario consultó tareas")):
            view = CalendarView(self.db, self.bus)
            self.windows.append(view)
            for mode in ("month", "week", "day"):
                view.set_view(mode)
                view.resize(1200, 800)
                view.show()
                APP.processEvents()
                view.grab()
                texts = [view.agenda.item(i).text() for i in range(view.agenda.count())]
                self.assertTrue(any("Clase" in t for t in texts))
                self.assertFalse(any("No debe aparecer" in t for t in texts))

    def test_window_controls_task_save_focus_and_persistence(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        win.show()
        win.resize(900, 440)
        APP.processEvents()
        win.sidebar_btn.click()
        self.assertTrue(win.navigation_scroll.isHidden())
        win.sidebar_btn.click()
        self.assertFalse(win.navigation_scroll.isHidden())
        view = win.pages["pomodoro"]
        win.go("pomodoro")
        view.settings_btn.click()
        self.assertTrue(view.side_panel.isHidden())
        view.settings_btn.click()
        self.assertFalse(view.side_panel.isHidden())
        self.db.set("focus_on_start", 1)
        win.engine.start()
        APP.processEvents()
        self.assertFalse(win.focus_overlay.isHidden())
        self.assertTrue(win.blur.isEnabled())
        win.hide_focus()
        self.assertTrue(win.engine.running)
        self.assertFalse(win.blur.isEnabled())
        win.engine.pause()
        panel = win.pages["tasks"].panel
        panel.quick.setText("Guardar esta tarea")
        panel._quick_add()
        tid = self.db.one("SELECT id FROM tasks WHERE title='Guardar esta tarea'")["id"]
        panel.select_task(tid)
        detail = panel.detail
        detail.has_due.setChecked(True)
        detail.due.setDate(QDate(2027, 1, 31))
        detail.recurrence.setCurrentIndex(detail.recurrence.findData("monthly"))
        detail.notes.setPlainText("Notas nuevas")
        detail.save_btn.click()
        self.assertEqual(self.db.task(tid)["notes"], "Notas nuevas")
        self.assertEqual(self.db.task(tid)["recurrence"], "monthly")
        panel._toggle_detail()
        self.assertTrue(detail.isHidden())
        panel._toggle_detail()
        self.assertFalse(detail.isHidden())
        dialog = SettingsDialog(self.db, win.bus, win.engine, win)
        self.windows.append(dialog)
        dialog.show()
        APP.processEvents()
        self.assertLessEqual(win.width(), 900)
        if os.environ.get("TIDEPOOL_SCREENSHOTS"):
            dest = Path(os.environ["TIDEPOOL_SCREENSHOTS"])
            dest.mkdir(exist_ok=True)
            dialog.grab().save(str(dest / "settings.png"))
            dialog.hide()
            win.resize(1100, 800)
            win.engine.set_technique("flow")
            win.go("pomodoro")
            win.navigation_scroll.hide()
            APP.processEvents()
            win.grab().save(str(dest / "flow.png"))
            win.show_focus()
            APP.processEvents()
            win.grab().save(str(dest / "focus.png"))
            win.hide_focus()
            win.go("tasks")
            panel.select_task(tid)
            APP.processEvents()
            win.grab().save(str(dest / "tasks.png"))

    def test_changing_task_attributes_time_to_correct_task(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        a = self.db.add_task("A")
        b = self.db.add_task("B")
        view = win.pages["pomodoro"]
        win.engine.set_technique("flow")
        view.set_task(a)
        win.engine.start()
        self.advance(60, win.engine)
        view.set_task(b)
        self.advance(120, win.engine)
        win.engine.pause()
        win.engine._record(False)
        rows = self.db.q("SELECT task_id,seconds FROM pomodoro_sessions ORDER BY id")
        self.assertEqual(rows, [dict(task_id=a, seconds=60), dict(task_id=b, seconds=120)])

    def test_notes_saved_when_switching_before_autosave(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        a = self.db.add_task("A")
        b = self.db.add_task("B")
        panel = win.pages["tasks"].panel
        panel.select_task(a)
        panel.detail.notes.setPlainText("Borrador pendiente")
        panel.select_task(b)
        self.assertEqual(self.db.task(a)["notes"], "Borrador pendiente")
        self.assertEqual(self.db.task(b)["notes"], "")

    def test_task_panel_compact_width_and_persistent_folding(self):
        a = self.db.add_task("Primera")
        b = self.db.add_task("Segunda")
        panel = TaskPanel(self.db, self.bus)
        self.windows.append(panel)
        panel.resize(700, 600)
        panel.show()
        panel.select_task(a)
        APP.processEvents()
        panel.split.moveSplitter(panel.split.width() - 250 - panel.split.handleWidth(), 1)
        APP.processEvents()
        width = panel.split.sizes()[1]
        self.assertLess(width, 320)
        self.assertGreaterEqual(width, 220)
        panel.detail.notes.setPlainText("Conservar al plegar")
        panel.detail_btn.click()
        self.assertTrue(panel.detail.isHidden())
        self.assertEqual(self.db.task(a)["notes"], "Conservar al plegar")
        panel.select_task(b)
        self.assertTrue(panel.detail.isHidden())
        panel.quick.setText("Solo un título")
        panel._quick_add()
        self.assertTrue(panel.detail.isHidden())
        tid = self.db.one("SELECT id FROM tasks WHERE title='Solo un título'")["id"]
        reopened = TaskPanel(self.db, self.bus)
        self.windows.append(reopened)
        reopened.resize(700, 600)
        reopened.show()
        reopened.select_task(tid)
        APP.processEvents()
        self.assertTrue(reopened.detail.isHidden())
        reopened.detail_btn.click()
        APP.processEvents()
        self.assertFalse(reopened.detail.isHidden())
        self.assertAlmostEqual(reopened.split.sizes()[1], width, delta=2)
        scroll = reopened.detail.findChild(QScrollArea)
        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
        # También se puede plegar arrastrando hasta el borde y recuperar con el botón.
        reopened.split.moveSplitter(reopened.split.width(), 1)
        APP.processEvents()
        self.assertTrue(reopened.detail.isHidden())
        reopened.detail_btn.click()
        APP.processEvents()
        self.assertGreaterEqual(reopened.split.sizes()[1], 220)

    def test_calendar_agenda_width_and_visibility_persist(self):
        view = CalendarView(self.db, self.bus)
        self.windows.append(view)
        view.resize(900, 700)
        view.show()
        APP.processEvents()
        view.splitter.moveSplitter(view.splitter.width() - 210 - view.splitter.handleWidth(), 1)
        APP.processEvents()
        width = view.splitter.sizes()[1]
        self.assertLess(width, 300)
        self.assertGreaterEqual(width, 200)
        previous_calendar_width = view.stack.width()
        view.compact_agenda_btn.click()
        APP.processEvents()
        self.assertTrue(view.agenda_panel.isHidden())
        self.assertGreater(view.stack.width(), previous_calendar_width)
        for mode in ("month", "week", "day"):
            view.set_view(mode)
            view._select_day(date.today() + timedelta(days=2))
            self.assertTrue(view.agenda_panel.isHidden())
        reopened = CalendarView(self.db, self.bus)
        self.windows.append(reopened)
        reopened.resize(900, 700)
        reopened.show()
        APP.processEvents()
        self.assertTrue(reopened.agenda_panel.isHidden())
        reopened.agenda_btn.click()
        APP.processEvents()
        self.assertAlmostEqual(reopened.splitter.sizes()[1], width, delta=2)
        self.assertFalse(reopened.agenda_panel.isHidden())

    def test_calendar_starts_on_sunday_and_keeps_event_dates(self):
        for day in (date(2026, 11, 28), date(2026, 11, 29), date(2026, 12, 5), date(2026, 12, 6)):
            self.db.add_event(title=day.isoformat(), start=f"{day}T10:00", end=f"{day}T11:00")
        view = CalendarView(self.db, self.bus)
        self.windows.append(view)
        view.resize(900, 700)
        view.show()
        for selected, first in ((date(2026, 11, 29), date(2026, 11, 29)),
                                (date(2026, 11, 28), date(2026, 11, 22)),
                                (date(2027, 1, 1), date(2026, 12, 27))):
            view.anchor = selected
            view.set_view("week")
            self.assertEqual(view.week.days()[0], first)
            self.assertEqual(view.week.days()[-1], first + timedelta(days=6))
        view.anchor = date(2026, 11, 29)
        view.set_view("week")
        self.assertEqual({o["title"] for o in view.week.occ}, {"2026-11-29", "2026-12-05"})
        view.shift(1)
        self.assertEqual(view.week.days()[0], date(2026, 12, 6))
        view.shift(-1)
        self.assertEqual(view.week.days()[0], date(2026, 11, 29))
        view.set_view("month")
        self.assertEqual(view.month.days()[0], date(2026, 11, 1))
        view.month.set_month(2027, 1)
        self.assertEqual(view.month.days()[0], date(2026, 12, 27))
        APP.processEvents()
        view.month.grab()
        self.assertEqual(view.month._day_at(view.month._cells[0][0].center()), date(2026, 12, 27))
        dialog = EventDialog(self.db)
        self.windows.append(dialog)
        for field in (dialog.start, dialog.end, dialog.until):
            self.assertEqual(field.calendarWidget().firstDayOfWeek(), Qt.DayOfWeek.Sunday)

    def test_compact_tasks_and_calendar_fit_without_horizontal_scroll(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        win.show()
        win.resize(900, 440)
        view = win.pages["tasks"]
        win.go("tasks")
        view.lists_btn.click()
        tid = self.db.add_task("Tarea rápida")
        view.panel.select_task(tid)
        APP.processEvents()
        view.panel.split.moveSplitter(view.panel.split.width() - 220 - 10, 1)
        APP.processEvents()
        area = view.parentWidget().parentWidget()
        self.assertEqual(area.horizontalScrollBar().maximum(), 0)
        view.panel.detail_btn.click()
        view.refresh()
        APP.processEvents()
        self.assertEqual(area.horizontalScrollBar().maximum(), 0)
        self.assertTrue(view.panel.detail.isHidden())
        self.assertEqual(self.db.get("task_lists_visible"), "0")
        win.go("calendar")
        cal = win.pages["calendar"]
        for mode in ("month", "week", "day"):
            cal.set_view(mode)
            APP.processEvents()
            area = cal.parentWidget().parentWidget()
            self.assertEqual(area.horizontalScrollBar().maximum(), 0)

    def test_peru_holidays_are_local_and_do_not_create_projects_or_events(self):
        for year, thursday, friday in ((2026, "2026-04-02", "2026-04-03"),
                                      (2027, "2027-03-25", "2027-03-26")):
            holidays = peru_holidays(year)
            self.assertEqual(len(holidays), 16)
            self.assertEqual(len({o["id"] for o in holidays}), 16)
            by_name = {o["title"]: o["start"][:10] for o in holidays}
            self.assertEqual(by_name["🇵🇪 Jueves Santo"], thursday)
            self.assertEqual(by_name["🇵🇪 Viernes Santo"], friday)
            for month, day in ((6, 7), (7, 23), (8, 6), (12, 9)):
                self.assertTrue(any(o["occ_start"].date() == date(year, month, day) for o in holidays))
        first = self.db.calendar_occurrences(date(2026, 12, 25), date(2027, 1, 1))
        second = self.db.calendar_occurrences(date(2026, 12, 25), date(2027, 1, 1))
        self.assertEqual([o["title"] for o in first], ["🇵🇪 Navidad", "🇵🇪 Año Nuevo"])
        self.assertEqual(first, second)
        self.assertEqual(self.db.q("SELECT * FROM events"), [])
        self.assertEqual(self.db.projects(), [])
        self.assertEqual(peru_holidays(2023), [])

    def test_birthdays_repeat_and_survive_project_deletion_and_reopening(self):
        project = self.db.add_project("Proyecto independiente")
        tid = self.db.add_task("Tarea original", project_id=project)
        eid = self.db.save_birthday("Familiar de prueba", 2, 29, notes="Una nota")
        for year, day in ((2027, 28), (2028, 29), (2029, 28)):
            events = self.db.occurrences(date(year, 2, 1), date(year, 3, 1))
            birthday = next(o for o in events if o["id"] == eid)
            self.assertEqual(birthday["occ_start"].date(), date(year, 2, day))
            self.assertEqual(birthday["title"], "🎂 Familiar de prueba")
            self.assertEqual(birthday["occ_end"].date(), date(year, 2, day))
        self.assertEqual(self.db.project_stats(project)["total"], 1)
        self.assertEqual(self.db.task(tid)["title"], "Tarea original")
        self.db.save_birthday("Nombre corregido", 12, 30, notes="Nota nueva", eid=eid)
        self.db.delete_project(project)
        reopened = Database(self.db.path)
        try:
            self.assertEqual(len(reopened.birthdays()), 1)
            birthday = reopened.birthdays()[0]
            self.assertEqual(birthday["title"], "Nombre corregido")
            self.assertEqual(birthday["description"], "Nota nueva")
            self.assertIsNone(birthday["project_id"])
            self.assertEqual(birthday["recurrence"], "yearly")
            reopened.delete_event(eid)
            self.assertEqual(reopened.birthdays(), [])
        finally:
            reopened.conn.close()

    def test_special_calendar_migration_preserves_old_events(self):
        path = Path(self.tmp.name) / "old-events.db"
        conn = sqlite3.connect(path)
        conn.executescript(SCHEMA)
        conn.execute("INSERT INTO events(title,start,end,recurrence) VALUES('Evento original','2026-12-01T10:00','2026-12-01T11:00','weekly')")
        conn.commit()
        conn.close()
        db = Database(path)
        try:
            self.assertEqual(db.event(1)["calendar_kind"], "personal")
            self.assertEqual(db.event(1)["title"], "Evento original")
            self.assertEqual(db.event(1)["recurrence"], "weekly")
            self.assertEqual(db.q("PRAGMA foreign_key_check"), [])
            self.assertEqual(len(list(path.parent.glob("old-events.db.before-special-calendars-*.bak"))), 1)
        finally:
            db.conn.close()
        db = Database(path)
        self.assertEqual(len(db.q("SELECT * FROM events")), 1)
        db.conn.close()

    def test_special_calendars_ui_and_dashboard(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        win.show()
        win.resize(900, 700)
        dashboard = win.pages["dashboard"]
        titles = {l.text().upper() for l in dashboard.findChildren(QLabel)}
        for removed in ("ENFOQUE HOY", "RACHA", "ESTA SEMANA", "POMODOROS HOY", "OBJETIVO DIARIO"):
            self.assertNotIn(removed, titles)
        self.assertEqual(len(dashboard.stat_cards), 2)
        self.assertIsNone(dashboard.chart.goal)
        view = win.pages["special_calendars"]
        win.go("special_calendars")
        self.assertEqual(view.holidays.count(), 16)

        def add_family(dialog):
            dialog.name.setText("Familiar de ejemplo")
            dialog.month.setCurrentIndex(11)
            dialog.day.setValue(25)
            return QDialog.DialogCode.Accepted

        with patch.object(BirthdayDialog, "exec", add_family):
            view.add_btn.click()
        birthday = self.db.birthdays()[0]
        self.assertEqual(birthday["title"], "Familiar de ejemplo")
        self.assertIn("Familiar de ejemplo", view.birthday_list.item(0).text())
        self.assertEqual(self.db.projects(), [])
        win.go("calendar")
        cal = win.pages["calendar"]
        cal.anchor = date(2026, 12, 25)
        cal.refresh()
        APP.processEvents()
        self.assertTrue(any("🎂 Familiar de ejemplo" in o["title"] for o in cal.month.occ))
        cal.special_toggles["birthdays"].setChecked(False)
        self.assertFalse(any(o["calendar_kind"] == "birthdays" for o in cal.month.occ))
        self.assertEqual(len(self.db.birthdays()), 1)
        cal.special_toggles["peru_holidays"].setChecked(False)
        self.assertFalse(any(o["calendar_kind"] == "peru_holidays" for o in cal.month.occ))
        win.go("special_calendars")
        self.assertFalse(view.birthdays_visible.isChecked())
        self.assertFalse(view.holidays_visible.isChecked())
        view.birthdays_visible.setChecked(True)
        self.assertEqual(self.db.get("calendar_birthdays_visible"), "1")
        # Ocultar un calendario cambia su presentación, sin borrar sus registros.
        self.assertEqual(len(self.db.occurrences(date(2027, 12, 25), date(2027, 12, 25))), 1)
        win.go("dashboard")
        self.assertFalse(any("Calendarios especiales" in lbl.text() for lbl in dashboard.findChildren(QLabel)))
        cal = win.pages["calendar"]
        holiday = peru_holidays(2026)[0]
        with patch("tidepool.views.calendar.QMessageBox.information") as info, patch.object(EventDialog, "exec") as editor:
            cal.edit_event(holiday["id"])
            info.assert_called_once()
            editor.assert_not_called()
        self.assertEqual(len(self.db.birthdays()), 1)

    def reminder_days(self, eid, first=date(2027, 1, 1), last=date(2027, 12, 31)):
        return [o["occ_start"].date() for o in self.db.occurrences(first, last) if o["id"] == eid]

    def test_monthly_reminder_removal_options(self):
        eid = self.db.save_reminder("Suscripción", date(2027, 1, 31))
        self.assertEqual(self.reminder_days(eid)[:3], [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)])
        self.db.skip_dates(eid, date(2027, 3, 31), 2)  # la serie continúa después
        self.assertEqual([d.month for d in self.reminder_days(eid)], [1, 2, 5, 6, 7, 8, 9, 10, 11, 12])
        self.db.skip_dates(eid, date(2027, 2, 28), 2)  # cuenta solo fechas vigentes
        self.assertEqual([d.month for d in self.reminder_days(eid)][:3], [1, 6, 7])
        self.db.end_series_from(eid, date(2027, 8, 31))
        self.assertEqual([d.month for d in self.reminder_days(eid)], [1, 6, 7])
        self.assertEqual(self.reminder_days(eid, date(2028, 1, 1), date(2028, 12, 31)), [])
        # Quitar desde la primera fecha vigente elimina el registro y sus excepciones.
        self.db.end_series_from(eid, date(2027, 1, 31))
        self.assertIsNone(self.db.event(eid))
        self.assertEqual(self.db.q("SELECT * FROM event_exceptions"), [])

    def test_reminder_fixed_count_edit_and_restore(self):
        eid = self.db.save_reminder("Cuota", date(2027, 1, 10), times=3)
        self.assertEqual([d.month for d in self.reminder_days(eid)], [1, 2, 3])
        self.db.skip_dates(eid, date(2027, 2, 10))
        keep = dict(until=date(2027, 3, 10), eid=eid)
        self.db.save_reminder("Cuota nueva", date(2027, 1, 10), **keep)
        self.assertEqual([d.month for d in self.reminder_days(eid)], [1, 3])
        self.db.save_reminder("Cuota nueva", date(2027, 1, 10), restore=True, **keep)
        self.assertEqual([d.month for d in self.reminder_days(eid)], [1, 2, 3])
        self.db.skip_dates(eid, date(2027, 1, 10), 99)  # sin fechas restantes: desaparece
        self.assertIsNone(self.db.event(eid))
        once = self.db.save_reminder("Cita médica", date(2027, 4, 5), time="16:30", recurrence="none", times=9)
        self.assertEqual(self.reminder_days(once), [date(2027, 4, 5)])
        self.assertEqual(self.db.event(once)["all_day"], 0)
        with self.assertRaises(ValueError):
            self.db.save_reminder("Mal", date(2027, 4, 5), until=date(2027, 4, 1))

    def test_reminders_migration_backs_up_events(self):
        path = Path(self.tmp.name) / "previous.db"
        db = Database(path)
        db.save_birthday("Familiar", 5, 4)
        db.conn.execute("DROP TABLE event_exceptions")
        db.conn.commit()
        db.conn.close()
        for _ in range(2):
            db = Database(path)
            self.assertEqual(len(db.birthdays()), 1)
            db.conn.close()
        self.assertEqual(len(list(path.parent.glob("previous.db.before-reminders-*.bak"))), 1)

    def test_reminder_dialogs_and_calendar_ui(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        win.show()
        win.resize(900, 700)
        view = win.pages["special_calendars"]
        win.go("special_calendars")
        today = date.today()

        def create(dialog):
            dialog.name.setText("Alquiler")
            return QDialog.DialogCode.Accepted

        with patch.object(ReminderDialog, "exec", create):
            view.add_reminder_btn.click()
        event = self.db.reminders()[0]
        self.assertEqual((event["recurrence"], event["recurrence_until"], event["reminder_minutes"]),
                         ("monthly", None, 1440))
        self.assertIn("Alquiler", view.reminder_list.item(0).text())
        second = self.db.series_dates(event["id"], today, 2)[1]

        def skip_one(dialog):
            self.assertEqual(dialog.since.currentData(), second)
            dialog.some.setChecked(True)
            return QDialog.DialogCode.Accepted

        def open_and_remove(dialog):
            dialog.remove_btn.click()
            return dialog.result()

        win.go("calendar")
        cal = win.pages["calendar"]
        with patch.object(ReminderDialog, "exec", open_and_remove), patch.object(RemoveDialog, "exec", skip_one):
            cal.edit_event(event["id"], second)
        self.assertNotIn(second, self.db.series_dates(event["id"], today, 6))
        self.assertTrue(any("Alquiler" in o["title"] for o in cal.month.occ))
        cal.special_toggles["reminders"].setChecked(False)
        self.assertFalse(any(o["calendar_kind"] == "reminders" for o in cal.month.occ))
        cal.special_toggles["reminders"].setChecked(True)
        for mode in ("week", "day", "month"):
            win.go("calendar")
            cal.set_view(mode)
            APP.processEvents()
            self.assertEqual(cal.parentWidget().parentWidget().horizontalScrollBar().maximum(), 0)
        win.go("special_calendars")
        view.reminder_list.setCurrentRow(0)
        with patch.object(RemoveDialog, "exec", lambda dialog: QDialog.DialogCode.Accepted):
            view.remove_reminder_btn.click()  # opción inicial: esta y las siguientes
        self.assertEqual(self.db.reminders(), [])

    def test_reminder_notifications(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        today = date.today()
        self.db.save_reminder("Hoy", today, reminder_minutes=0)
        self.db.save_reminder("En una semana", today + timedelta(days=7), reminder_minutes=10080)
        with patch("tidepool.app.datetime") as clock, patch("tidepool.app.notify") as notify, \
                patch("tidepool.app.play_sound"):
            clock.combine, clock.min, clock.max = datetime.combine, datetime.min, datetime.max
            clock.fromisoformat = datetime.fromisoformat
            clock.now.return_value = datetime.combine(today, time(18, 0))  # Tidepool abierto por la tarde
            win._check_reminders()
            win._check_reminders()
        sent = sorted((c.args[0], c.args[1]) for c in notify.call_args_list)
        week = today + timedelta(days=7)
        self.assertEqual(sent, [("🔔 En una semana", f"{week:%d/%m} (en 7 días)"), ("🔔 Hoy", "Todo el día (hoy)")])

    def test_phase_bells_and_background_noise(self):
        rung = []
        self.e.bell.connect(rung.append)
        self.e.set_mode("work")  # ya estaba en trabajo: sin campana
        self.e.set_mode("short")
        self.e.set_mode("work")
        self.e.start()
        self.advance(self.e.remaining + 1)
        self.assertEqual(rung, ["rest", "work", "rest"])
        for slot in SLOTS:
            catalog, prefix = SLOTS[slot][1], SLOTS[slot][2]
            for choice in catalog:
                self.db.set(slot, choice)
                self.assertEqual(sound_path(self.db, slot).name, f"{prefix}_{choice}.wav")
            self.db.set(slot, "off")
            self.assertIsNone(sound_path(self.db, slot))
            self.db.set(slot, "file")
            self.db.set(slot + "_file", "/no/existe.mp3")
            self.assertIsNone(sound_path(self.db, slot))

    def test_noise_follows_timer_and_mode(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        self.db.set("noise_work", "lluvia")
        self.db.set("noise_rest", "olas")
        played = []
        win.audio.noise.play = lambda path, volume, loop: (played.append(path.name),
                                                            setattr(win.audio.noise, "path", path))
        win.engine.start()
        APP.processEvents()
        win.engine.set_mode("short", autostart=True)
        APP.processEvents()
        win.engine.pause()
        APP.processEvents()
        self.assertEqual(played, ["noise_lluvia.wav", "noise_olas.wav"])
        self.assertIsNone(win.audio.noise.path)

    def test_work_and_rest_look_different(self):
        win = MainWindow(self.db)
        self.windows.append(win)
        view = win.pages["pomodoro"]
        self.assertIn("MODO TRABAJO", view.banner.text())
        work = view.ring.color.name()
        win.engine.set_mode("short")
        self.assertIn("MODO DESCANSO", view.banner.text())
        self.assertNotEqual(view.ring.color.name(), work)
        self.assertIn("DESCANSO", win.mini_mode.text())
        win.show_focus()
        self.assertIn("DESCANSO", win.focus_overlay.heading.text())

    def test_birthday_dialog_accepts_february_29_and_bounds_other_months(self):
        dialog = BirthdayDialog(self.db)
        self.windows.append(dialog)
        dialog.month.setCurrentIndex(1)
        dialog.day.setValue(29)
        self.assertEqual(dialog.values()["day"], 29)
        dialog.month.setCurrentIndex(0)
        dialog.day.setValue(31)
        dialog.month.setCurrentIndex(3)
        self.assertEqual(dialog.values()["day"], 30)


if __name__ == "__main__":
    unittest.main(verbosity=2)
