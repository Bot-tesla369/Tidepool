"""Capa de datos de Tidepool (SQLite local)."""
from __future__ import annotations

import os
from contextlib import closing, nullcontext
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from .special_calendars import peru_holidays

DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "tidepool"
DB_PATH = Path(os.environ.get("TIDEPOOL_DB", DATA_DIR / "tidepool.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    color TEXT DEFAULT '#ff1744',
    parent_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    archived INTEGER DEFAULT 0,
    deadline TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    notes TEXT DEFAULT '',
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
    priority INTEGER DEFAULT 1,          -- 0 baja, 1 normal, 2 alta, 3 urgente
    due_date TEXT,                       -- YYYY-MM-DD
    due_time TEXT,                       -- HH:MM
    done INTEGER DEFAULT 0,
    completed_at TEXT,
    position INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    location TEXT DEFAULT '',
    start TEXT NOT NULL,                 -- YYYY-MM-DDTHH:MM
    end TEXT NOT NULL,
    all_day INTEGER DEFAULT 0,
    color TEXT DEFAULT '#ff1744',
    recurrence TEXT DEFAULT 'none',      -- none/daily/weekly/monthly/yearly
    recurrence_until TEXT,
    reminder_minutes INTEGER DEFAULT -1, -- -1 sin recordatorio
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS pomodoro_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,                  -- work/short/long
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    seconds INTEGER NOT NULL,
    completed INTEGER DEFAULT 1,
    task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS reminders_sent (
    event_id INTEGER,
    occurrence TEXT,
    PRIMARY KEY (event_id, occurrence)
);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_parent ON tasks(parent_id);
CREATE INDEX IF NOT EXISTS idx_events_start ON events(start);
CREATE INDEX IF NOT EXISTS idx_pomo_started ON pomodoro_sessions(started_at);
"""

DEFAULT_SETTINGS = {
    "pomo_work": "25",
    "pomo_short": "5",
    "pomo_auto_breaks": "1",
    "pomo_auto_work": "0",
    "pomo_sound": "1",
    "bell_work": "campana",
    "bell_rest": "cuenco",
    "noise_work": "off",
    "noise_rest": "off",
    "bell_volume": "80",
    "noise_volume": "35",
    "pomo_notify": "1",
    "daily_goal_minutes": "120",
    "accent": "#ff1744",
    "timer_technique": "pomodoro",
    "flow_work_count": "4",
    "flow_break_count": "4",
    "focus_on_start": "0",
    "background_opacity": "72",
    "focus_blur": "12",
    "sidebar_visible": "1",
    "pomo_settings_visible": "1",
    "calendar_birthdays_visible": "1",
    "calendar_peru_holidays_visible": "1",
    "calendar_reminders_visible": "1",
}

SPECIAL_KINDS = ("birthdays", "reminders")  # calendarios especiales guardados en `events`
TITLE_ICONS = {"birthdays": "🎂 ", "reminders": "🔔 "}
REMINDER_RECURRENCE = ("none", "weekly", "biweekly", "monthly", "yearly")


class Database:
    def __init__(self, path: Path = DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        tables = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        # Migración aditiva: conserva tareas, eventos y sesiones existentes.
        columns = {r[1] for r in self.conn.execute("PRAGMA table_info(tasks)")}
        event_columns = {r[1] for r in self.conn.execute("PRAGMA table_info(events)")}
        if "calendar_kind" not in event_columns and self.one("SELECT COUNT(*) n FROM events")["n"]:
            backup_path = path.with_name(path.name + ".before-special-calendars-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".bak")
            with closing(sqlite3.connect(str(backup_path))) as backup:
                self.conn.backup(backup)
        if "recurrence" not in columns and self.one("SELECT COUNT(*) n FROM tasks")["n"]:
            backup_path = path.with_name(path.name + ".before-recurrence-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".bak")
            with closing(sqlite3.connect(str(backup_path))) as backup:
                self.conn.backup(backup)
        session_columns = {r[1] for r in self.conn.execute("PRAGMA table_info(pomodoro_sessions)")}
        if "sync_key" not in session_columns:
            if self.one("SELECT COUNT(*) n FROM pomodoro_sessions")["n"]:
                backup_path = path.with_name(path.name + ".before-bluetooth.bak")
                if not backup_path.exists():
                    with closing(sqlite3.connect(backup_path)) as backup:
                        self.conn.backup(backup)
        for name, definition in {
            "recurrence": "TEXT DEFAULT 'none'",
            "recurrence_until": "TEXT",
            "recurrence_anchor": "TEXT",
            "recurrence_index": "INTEGER DEFAULT 0",
            "recurrence_source_id": "INTEGER REFERENCES tasks(id) ON DELETE SET NULL",
        }.items():
            if name not in columns:
                self.conn.execute(f"ALTER TABLE tasks ADD COLUMN {name} {definition}")
        self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_task_recurrence_source ON tasks(recurrence_source_id)")
        if "calendar_kind" not in event_columns:
            self.conn.execute("ALTER TABLE events ADD COLUMN calendar_kind TEXT NOT NULL DEFAULT 'personal'")
        if "event_exceptions" not in tables:
            # La copia de calendarios especiales, si se acaba de hacer, ya cubre esta migración.
            if "calendar_kind" in event_columns and self.one("SELECT COUNT(*) n FROM events")["n"]:
                backup_path = path.with_name(path.name + ".before-reminders-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".bak")
                with closing(sqlite3.connect(str(backup_path))) as backup:
                    self.conn.backup(backup)
            # Fechas quitadas de una serie, sin borrar el resto de repeticiones.
            self.conn.execute("CREATE TABLE event_exceptions ("
                              "event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, "
                              "occurrence TEXT NOT NULL, PRIMARY KEY (event_id, occurrence))")
        if "sync_key" not in session_columns:
            with self.conn:
                if not self.conn.in_transaction:
                    self.conn.execute("BEGIN")
                self.conn.execute("ALTER TABLE pomodoro_sessions ADD COLUMN sync_key TEXT")
                self.conn.execute("ALTER TABLE pomodoro_sessions ADD COLUMN sync_remote INTEGER NOT NULL DEFAULT 0")
                self.conn.execute("UPDATE pomodoro_sessions SET sync_key=lower(hex(randomblob(16)))")
                self.conn.execute("CREATE UNIQUE INDEX idx_sync_session_key ON pomodoro_sessions(sync_key)")
                self.conn.execute("CREATE INDEX idx_sync_session_source ON pomodoro_sessions(sync_remote,id)")
        self.conn.commit()
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            for table in ("projects", "tasks", "events"):
                if "sync_key" not in {row[1] for row in self.conn.execute(f"PRAGMA table_info({table})")}:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN sync_key TEXT")
                    self.conn.execute(f"UPDATE {table} SET sync_key=lower(hex(randomblob(16)))")
                    self.conn.execute(f"CREATE UNIQUE INDEX {table}_sync_key ON {table}(sync_key)")
                    self.conn.execute(f"CREATE TRIGGER {table}_assign_sync_key AFTER INSERT ON {table} "
                                      f"WHEN new.sync_key IS NULL BEGIN UPDATE {table} "
                                      "SET sync_key=lower(hex(randomblob(16))) WHERE id=new.id; END")
            self.conn.execute("CREATE TABLE IF NOT EXISTS sync_applied (key TEXT PRIMARY KEY)")
        for k, v in DEFAULT_SETTINGS.items():
            self.conn.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        self.conn.commit()

    @classmethod
    def from_connection(cls, conn):
        db = cls.__new__(cls)
        db.conn = conn
        return db

    # ---------- helpers ----------
    def q(self, sql, params=()):
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql, params=()):
        r = self.conn.execute(sql, params).fetchone()
        return dict(r) if r else None

    def x(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur.lastrowid

    # ---------- settings ----------
    def get(self, key, default=None):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def get_int(self, key, default=0):
        try:
            return int(self.get(key, default))
        except (TypeError, ValueError):
            return default

    def set(self, key, value):
        self.x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, str(value)))

    # ---------- projects ----------
    def projects(self, include_archived=False):
        sql = "SELECT * FROM projects"
        if not include_archived:
            sql += " WHERE archived=0"
        return self.q(sql + " ORDER BY name COLLATE NOCASE")

    def project(self, pid):
        return self.one("SELECT * FROM projects WHERE id=?", (pid,))

    def add_project(self, name, description="", color="#ff1744", parent_id=None, deadline=None):
        return self.x("INSERT INTO projects(name,description,color,parent_id,deadline) VALUES(?,?,?,?,?)",
                      (name, description, color, parent_id, deadline))

    def update_project(self, pid, **fields):
        self._update("projects", pid, fields)

    def delete_project(self, pid):
        self.x("DELETE FROM projects WHERE id=?", (pid,))

    def project_tree_ids(self, pid):
        """Devuelve pid y todos los subproyectos (carpetas anidadas)."""
        ids, stack = [], [pid]
        while stack:
            cur = stack.pop()
            ids.append(cur)
            stack.extend(r["id"] for r in self.q("SELECT id FROM projects WHERE parent_id=?", (cur,)))
        return ids

    def project_stats(self, pid):
        ids = self.project_tree_ids(pid)
        marks = ",".join("?" * len(ids))
        r = self.one(f"SELECT COUNT(*) total, COALESCE(SUM(done),0) done FROM tasks WHERE project_id IN ({marks})", ids)
        secs = self.one(f"SELECT COALESCE(SUM(seconds),0) s FROM pomodoro_sessions WHERE kind IN ('work','flow_work') AND project_id IN ({marks})", ids)["s"]
        total, done = r["total"], r["done"]
        return {"total": total, "done": done, "pending": total - done,
                "progress": (done / total) if total else 0.0, "seconds": secs}

    # ---------- tasks ----------
    def tasks(self, project_id=None, parent_id=None, include_done=True, top_level=True):
        sql, params = "SELECT * FROM tasks WHERE 1=1", []
        if project_id == "inbox":
            sql += " AND project_id IS NULL"
        elif project_id is not None:
            sql += " AND project_id=?"
            params.append(project_id)
        if parent_id is not None:
            sql += " AND parent_id=?"
            params.append(parent_id)
        elif top_level:
            sql += " AND parent_id IS NULL"
        if not include_done:
            sql += " AND done=0"
        sql += " ORDER BY done, position, CASE WHEN due_date IS NULL THEN 1 ELSE 0 END, due_date, priority DESC, id"
        return self.q(sql, params)

    def subtasks(self, tid):
        return self.q("SELECT * FROM tasks WHERE parent_id=? ORDER BY done, position, id", (tid,))

    def task(self, tid):
        return self.one("SELECT * FROM tasks WHERE id=?", (tid,))

    def add_task(self, title, project_id=None, parent_id=None, priority=1, due_date=None, due_time=None, notes="",
                 recurrence="none", recurrence_until=None):
        if parent_id and project_id is None:
            parent = self.task(parent_id)
            project_id = parent["project_id"] if parent else None
        pos = self.one("SELECT COALESCE(MAX(position),0)+1 p FROM tasks")["p"]
        return self.x("INSERT INTO tasks(title,project_id,parent_id,priority,due_date,due_time,notes,position,recurrence,recurrence_until) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (title, project_id, parent_id, priority, due_date, due_time, notes, pos, recurrence, recurrence_until))

    def update_task(self, tid, **fields):
        self._update("tasks", tid, fields)

    def set_task_done(self, tid, done: bool, *, transaction=True):
        task = self.task(tid)
        if not task or bool(task["done"]) == done:
            return
        with (self.conn if transaction else nullcontext()):
            stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if done else None

            def complete_tree(task_id):
                self.conn.execute("UPDATE tasks SET done=?, completed_at=? WHERE id=?", (int(done), stamp, task_id))
                if done:
                    for child in self.subtasks(task_id):
                        complete_tree(child["id"])

            complete_tree(tid)
            if not done or task["recurrence"] == "none" or not task["due_date"]:
                return
            if self.one("SELECT id FROM tasks WHERE recurrence_source_id=?", (tid,)):
                return  # desmarcar y completar otra vez no duplica la siguiente tarea
            anchor = datetime.fromisoformat(task["recurrence_anchor"] or task["due_date"])
            index = task["recurrence_index"] or 0
            floor = max(date.today(), date.fromisoformat(task["due_date"]))
            nxt = anchor
            while nxt.date() <= floor:
                index += 1
                nxt = _advance(anchor, task["recurrence"], index)
            until = task["recurrence_until"]
            if until and nxt.date().isoformat() > until:
                return

            def clone(source, parent_id, root=False):
                fields = {key: source[key] for key in ("title", "notes", "project_id", "priority", "due_time", "position")}
                fields.update(parent_id=parent_id, due_date=nxt.date().isoformat() if root else None,
                              recurrence=source["recurrence"] if root else "none",
                              recurrence_until=until if root else None,
                              recurrence_anchor=anchor.date().isoformat() if root else None,
                              recurrence_index=index if root else 0,
                              recurrence_source_id=tid if root else None)
                cols = ",".join(fields)
                cur = self.conn.execute(f"INSERT INTO tasks({cols}) VALUES({','.join('?' * len(fields))})", tuple(fields.values()))
                for child in self.subtasks(source["id"]):
                    clone(child, cur.lastrowid)
                return cur.lastrowid

            clone(task, task["parent_id"], True)

    def delete_task(self, tid):
        self.x("DELETE FROM tasks WHERE id=?", (tid,))

    def tasks_due_between(self, d1: str, d2: str):
        return self.q("SELECT t.*, p.color pcolor, p.name pname FROM tasks t LEFT JOIN projects p ON p.id=t.project_id "
                      "WHERE due_date BETWEEN ? AND ? ORDER BY due_date, due_time", (d1, d2))

    def search_tasks(self, text):
        return self.q("SELECT * FROM tasks WHERE title LIKE ? OR notes LIKE ? ORDER BY done, due_date",
                      (f"%{text}%", f"%{text}%"))

    # ---------- events ----------
    def event(self, eid):
        return self.one("SELECT * FROM events WHERE id=?", (eid,))

    def add_event(self, **f):
        cols = ",".join(f.keys())
        return self.x(f"INSERT INTO events({cols}) VALUES({','.join('?' * len(f))})", tuple(f.values()))

    def update_event(self, eid, **fields):
        self._update("events", eid, fields)

    def delete_event(self, eid):
        self.x("DELETE FROM events WHERE id=?", (eid,))

    def birthdays(self):
        return self.q("SELECT * FROM events WHERE calendar_kind='birthdays' ORDER BY substr(start,6,5),title")

    def save_birthday(self, name, month, day, notes="", reminder_minutes=-1, eid=None):
        name = name.strip()
        if not name:
            raise ValueError("Escribe el nombre de la persona")
        # Año bisiesto de referencia: no hace falta registrar el año de nacimiento.
        birthday = date(2000, month, day)
        if eid is not None:
            event = self.event(eid)
            if not event or event["calendar_kind"] != "birthdays":
                raise ValueError("El registro no pertenece al calendario de cumpleaños")
        fields = dict(title=name, start=f"{birthday}T00:00", end=f"{birthday}T23:59", all_day=1,
                      calendar_kind="birthdays", recurrence="yearly", recurrence_until=None,
                      project_id=None, color="#ffb74d", location="", description=notes,
                      reminder_minutes=reminder_minutes)
        if eid is None:
            return self.add_event(**fields)
        self.update_event(eid, **fields)
        return eid

    # ---------- recordatorios recurrentes ----------
    def reminders(self):
        return self.q("SELECT * FROM events WHERE calendar_kind='reminders' ORDER BY title COLLATE NOCASE")

    def save_reminder(self, title, day: date, time=None, recurrence="monthly", times=None, until: date | None = None,
                      reminder_minutes=-1, notes="", color="#ffab00", restore=False, eid=None):
        """Crea o edita un recordatorio. La serie termina nunca, tras `times` fechas o en `until`."""
        title = title.strip()
        if not title:
            raise ValueError("Escribe un título")
        if recurrence not in REMINDER_RECURRENCE:
            raise ValueError("Repetición no admitida")
        if recurrence == "none":
            times = until = None
        elif times is not None:
            if times < 1:
                raise ValueError("La cantidad de veces debe ser al menos 1")
            until = _advance(datetime.combine(day, datetime.min.time()), recurrence, times - 1).date()
        if until and until < day:
            raise ValueError("La fecha final no puede ser anterior a la primera fecha")
        previous = None
        if eid is not None:
            previous = self.event(eid)
            if not previous or previous["calendar_kind"] != "reminders":
                raise ValueError("El registro no pertenece al calendario de recordatorios")
        start = f"{day}T{time or '00:00'}"
        fields = dict(title=title, start=start, end=start if time else f"{day}T23:59", all_day=0 if time else 1,
                      calendar_kind="reminders", recurrence=recurrence,
                      recurrence_until=until.isoformat() if until else None, project_id=None,
                      color=color, location="", description=notes, reminder_minutes=reminder_minutes)
        if previous is None:
            return self.add_event(**fields)
        # Las fechas quitadas dejan de tener sentido si cambia el calendario de la serie.
        if restore or previous["start"][:10] != day.isoformat() or previous["recurrence"] != recurrence:
            self.conn.execute("DELETE FROM event_exceptions WHERE event_id=?", (eid,))
        self.update_event(eid, **fields)
        return eid

    def skipped_dates(self, eid) -> set[str]:
        return {r["occurrence"] for r in self.q("SELECT occurrence FROM event_exceptions WHERE event_id=?", (eid,))}

    def series_dates(self, eid, since: date, limit=1) -> list[date]:
        """Hasta `limit` fechas vigentes de una serie a partir de `since` (inclusive)."""
        event = self.event(eid)
        if not event:
            return []
        skipped = self.skipped_dates(eid)
        out = []
        for current in _series(event):
            if len(out) >= limit:
                break
            if current.date() >= since and current.date().isoformat() not in skipped:
                out.append(current.date())
        return out

    def end_series_from(self, eid, day: date):
        """Quita `day` y todas las fechas siguientes, conservando las anteriores."""
        earlier = self.series_dates(eid, date.min, 1)
        if not earlier or earlier[0] >= day:
            self.delete_event(eid)
            return
        with self.conn:
            self.conn.execute("UPDATE events SET recurrence_until=? WHERE id=?",
                              ((day - timedelta(days=1)).isoformat(), eid))
            self.conn.execute("DELETE FROM event_exceptions WHERE event_id=? AND occurrence>=?", (eid, day.isoformat()))

    def skip_dates(self, eid, day: date, count=1):
        """Quita `count` fechas seguidas desde `day`; después la serie continúa."""
        dates = self.series_dates(eid, day, count)
        with self.conn:
            self.conn.executemany("INSERT OR IGNORE INTO event_exceptions VALUES(?,?)",
                                  [(eid, d.isoformat()) for d in dates])
        if not self.series_dates(eid, date.min, 1):
            self.delete_event(eid)

    def calendar_occurrences(self, d1: date, d2: date, special_only=False):
        """Eventos visibles y calendarios especiales; los feriados nunca se insertan en SQLite."""
        visible = {kind: self.get(f"calendar_{kind}_visible") != "0" for kind in SPECIAL_KINDS}
        out = [o for o in self.occurrences(d1, d2)
               if visible.get(o["calendar_kind"], not special_only)]
        if self.get("calendar_peru_holidays_visible") != "0":
            for year in range(d1.year, d2.year + 1):
                out.extend(o for o in peru_holidays(year) if d1 <= o["occ_start"].date() <= d2)
        return sorted(out, key=lambda o: (o["occ_start"], not o["all_day"], o["title"]))

    def occurrences(self, d1: date, d2: date):
        """Expande eventos (incluyendo recurrentes) entre d1 y d2 inclusive.
        Devuelve lista de dicts con 'occ_start'/'occ_end' (datetime)."""
        out = []
        lo = datetime.combine(d1, datetime.min.time())
        hi = datetime.combine(d2, datetime.max.time())
        skipped = {(r["event_id"], r["occurrence"]) for r in self.q("SELECT * FROM event_exceptions")}
        for ev in self.q("SELECT * FROM events"):
            ev["title"] = TITLE_ICONS.get(ev["calendar_kind"], "") + ev["title"]
            s = datetime.fromisoformat(ev["start"])
            e = datetime.fromisoformat(ev["end"])
            dur = e - s
            rec = ev["recurrence"] or "none"
            if rec == "none":
                if s <= hi and e >= lo:
                    out.append({**ev, "occ_start": s, "occ_end": e})
                continue
            for cur in _series(ev):
                if cur > hi:
                    break
                if cur + dur >= lo and (ev["id"], cur.date().isoformat()) not in skipped:
                    out.append({**ev, "occ_start": cur, "occ_end": cur + dur})
        out.sort(key=lambda o: (o["occ_start"], not o["all_day"]))
        return out

    # ---------- pomodoro ----------
    def add_session(self, kind, started_at: datetime, ended_at: datetime, seconds, completed=True,
                    task_id=None, project_id=None):
        if task_id and not project_id:
            t = self.task(task_id)
            project_id = t["project_id"] if t else None
        return self.x("INSERT INTO pomodoro_sessions(kind,started_at,ended_at,seconds,completed,task_id,project_id,sync_key) "
                      "VALUES(?,?,?,?,?,?,?,?)",
                      (kind, started_at.strftime("%Y-%m-%d %H:%M:%S"), ended_at.strftime("%Y-%m-%d %H:%M:%S"),
                       int(seconds), 1 if completed else 0, task_id, project_id, uuid4().hex))

    def focus_seconds_on(self, d: date):
        return self.one("SELECT COALESCE(SUM(seconds),0) s FROM pomodoro_sessions WHERE kind IN ('work','flow_work') AND date(started_at)=?",
                        (d.isoformat(),))["s"]

    def focus_by_day(self, days=7):
        today = date.today()
        res = []
        for i in range(days - 1, -1, -1):
            d = today - timedelta(days=i)
            res.append((d, self.focus_seconds_on(d)))
        return res

    def pomodoros_on(self, d: date):
        return self.one("SELECT COUNT(*) c FROM pomodoro_sessions WHERE kind='work' AND completed=1 AND date(started_at)=?",
                        (d.isoformat(),))["c"]

    def total_focus_seconds(self):
        return self.one("SELECT COALESCE(SUM(seconds),0) s FROM pomodoro_sessions WHERE kind IN ('work','flow_work')")["s"]

    def focus_streak(self):
        streak, d = 0, date.today()
        if self.focus_seconds_on(d) == 0:
            d -= timedelta(days=1)
        while self.focus_seconds_on(d) > 0:
            streak += 1
            d -= timedelta(days=1)
        return streak

    def recent_sessions(self, limit=20):
        return self.q("SELECT s.*, t.title task_title, p.name project_name FROM pomodoro_sessions s "
                      "LEFT JOIN tasks t ON t.id=s.task_id LEFT JOIN projects p ON p.id=s.project_id "
                      "ORDER BY s.started_at DESC LIMIT ?", (limit,))

    def focus_by_project(self, days=30):
        since = (date.today() - timedelta(days=days)).isoformat()
        return self.q("SELECT COALESCE(p.name,'Sin proyecto') name, COALESCE(p.color,'#555555') color, SUM(s.seconds) s "
                      "FROM pomodoro_sessions s LEFT JOIN projects p ON p.id=s.project_id "
                      "WHERE s.kind IN ('work','flow_work') AND date(s.started_at)>=? GROUP BY s.project_id ORDER BY s DESC", (since,))

    # ---------- reminders ----------
    def reminder_sent(self, eid, occ):
        return self.one("SELECT 1 FROM reminders_sent WHERE event_id=? AND occurrence=?", (eid, occ)) is not None

    def mark_reminder(self, eid, occ):
        self.x("INSERT OR IGNORE INTO reminders_sent VALUES(?,?)", (eid, occ))

    # ---------- generic ----------
    def _update(self, table, rid, fields):
        if not fields:
            return
        sets = ",".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE {table} SET {sets} WHERE id=?", (*fields.values(), rid))


def _series(event: dict):
    """Inicios de cada repetición, en orden (incluye las fechas quitadas)."""
    start = datetime.fromisoformat(event["start"])
    rec = event["recurrence"] or "none"
    if rec == "none":
        yield start
        return
    until = datetime.fromisoformat(event["recurrence_until"] + "T23:59") if event["recurrence_until"] else None
    cur, n = start, 0
    while n < 5000 and not (until and cur > until):
        yield cur
        n += 1
        cur = _advance(start, rec, n)


def _advance(start: datetime, rec: str, n: int) -> datetime:
    if rec == "daily":
        return start + timedelta(days=n)
    if rec == "weekdays":
        d, added = start, 0
        while added < n:
            d += timedelta(days=1)
            if d.weekday() < 5:
                added += 1
        return d
    if rec == "weekly":
        return start + timedelta(weeks=n)
    if rec == "biweekly":
        return start + timedelta(weeks=2 * n)
    if rec == "monthly":
        m = start.month - 1 + n
        y = start.year + m // 12
        m = m % 12 + 1
        day = min(start.day, _days_in_month(y, m))
        return start.replace(year=y, month=m, day=day)
    if rec == "yearly":
        y = start.year + n
        day = min(start.day, _days_in_month(y, start.month))
        return start.replace(year=y, day=day)
    return start + timedelta(days=36500)


def _days_in_month(y, m):
    nxt = date(y + (m // 12), m % 12 + 1, 1)
    return (nxt - timedelta(days=1)).day
