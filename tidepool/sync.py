"""Intercambio local de sesiones y catálogo, independiente del transporte."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta

from .db import Database

SERVICE_UUID = "a3a1b4ad-921d-4cee-934e-87cace4c478e"
FRAME_LIMIT = 8 * 1024 * 1024
BATCH = 100
KINDS = {"work", "short", "long", "flow_work", "flow_break"}
SESSION_KEY = re.compile(r"[0-9a-f]{32}")


def encode(value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(data) > FRAME_LIMIT:
        raise ValueError("El mensaje Bluetooth superó el tamaño admitido")
    return data


def read_frame(stream):
    line = stream.readline(FRAME_LIMIT + 2)
    if not line:
        raise EOFError
    if len(line) > FRAME_LIMIT + 1 or not line.endswith(b"\n"):
        raise ValueError("Mensaje Bluetooth incompleto o demasiado grande")
    value = json.loads(line)
    if not isinstance(value, dict):
        raise ValueError("Mensaje Bluetooth inválido")
    return value


def millis(value):
    return round(datetime.fromisoformat(value).timestamp() * 1000)


def sql_time(value):
    if type(value) is not int or not 0 <= value < 253402214400000:
        raise ValueError("Fecha de sesión inválida")
    return datetime.fromtimestamp(value / 1000).strftime("%Y-%m-%d %H:%M:%S")


def key(value):
    if not isinstance(value, str) or not SESSION_KEY.fullmatch(value):
        raise ValueError("Identificador de sincronización inválido")
    return value


def text(value, limit):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("Texto de sincronización inválido")
    return value


def title(value):
    result = text(value, 512).strip()
    if not result:
        raise ValueError("Falta el título")
    return result


class Exchange:
    def __init__(self, conn):
        self.conn = conn
        self.db = Database.from_connection(conn)
        self.last_sent = 0
        self.last_received = 0
        self.catalog_version = None
        self.catalog = None
        self.revision = ""
        self.changed = set()

    def _catalog(self, version, force=False):
        snapshot = (version, self.conn.execute("PRAGMA data_version").fetchone()[0])
        if force or snapshot != self.catalog_version:
            project_fields = "id,name,description,color,parent_id,archived,deadline"
            task_fields = ("id,title,notes,project_id,parent_id,priority,due_date,due_time,done,position,"
                           "recurrence,recurrence_until,recurrence_source_id")
            if version == 2:
                project_fields += ",sync_key"
                task_fields += ",sync_key"
            catalog = {
                "projects": [dict(row) for row in self.conn.execute(f"SELECT {project_fields} FROM projects ORDER BY id")],
                "tasks": [dict(row) for row in self.conn.execute(f"SELECT {task_fields} FROM tasks ORDER BY id")],
            }
            if version == 2:
                skipped = {}
                for row in self.conn.execute("SELECT event_id,occurrence FROM event_exceptions ORDER BY occurrence"):
                    skipped.setdefault(row["event_id"], []).append(row["occurrence"])
                catalog["events"] = [
                    {**row, "skipped": skipped.get(row["id"], [])}
                    for row in self.conn.execute("SELECT * FROM events ORDER BY id")
                ]
            return snapshot, catalog, hashlib.sha256(encode(catalog)).hexdigest()
        return self.catalog_version, self.catalog, self.revision

    def _id(self, table, value):
        if value is None:
            return None
        row = self.conn.execute(f"SELECT id FROM {table} WHERE sync_key=?", (key(value),)).fetchone()
        return row["id"] if row else None

    def _event_fields(self, change, previous):
        fields = {}
        if "title" in change:
            fields["title"] = title(change["title"])
        if "notes" in change:
            fields["description"] = text(change["notes"], 65536)
        if "kind" in change:
            kind = change["kind"]
            if kind not in ("personal", "birthdays", "reminders"):
                raise ValueError("Calendario inválido")
            fields["calendar_kind"] = kind
        if "recurrence" in change:
            rec = change["recurrence"]
            if rec not in ("none", "daily", "weekdays", "weekly", "biweekly", "monthly", "yearly"):
                raise ValueError("Repetición inválida")
            fields["recurrence"] = rec
        if "color" in change:
            color = change["color"]
            if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise ValueError("Color inválido")
            fields["color"] = color
        if "date" in change or "time" in change:
            old_start = datetime.fromisoformat(previous["start"]) if previous else None
            old_end = datetime.fromisoformat(previous["end"]) if previous else None
            day = change.get("date", old_start.date().isoformat() if old_start else "")
            time = change.get("time", old_start.strftime("%H:%M") if old_start and not previous["all_day"] else "")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text(day, 10)) or not re.fullmatch(r"(?:\d{2}:\d{2})?", text(time, 5)):
                raise ValueError("Fecha u hora de evento inválida")
            start = datetime.fromisoformat(f"{day}T{time or '00:00'}")
            duration = old_end - old_start if old_start else timedelta()
            if not time:
                end = datetime.combine((start + duration).date(), datetime.max.time())
            elif old_start and not previous["all_day"]:
                end = start + duration
            elif old_start:
                end = start + timedelta(days=duration.days)
            else:
                end = start
            fields.update(start=start.isoformat(timespec="minutes"), end=end.isoformat(timespec="minutes"),
                          all_day=int(not time))
        return fields

    def _apply_change(self, change):
        operation = change.get("op")
        entity = key(change.get("key"))
        if operation == "project_create":
            fields = {"name": title(change.get("title")), "parent_id": self._id("projects", change.get("parent"))}
            table = "projects"
        elif operation == "task_create":
            parent = self._id("tasks", change.get("parent"))
            parent_task = self.db.task(parent) if parent else None
            project = parent_task["project_id"] if parent_task else self._id("projects", change.get("project"))
            position = self.conn.execute("SELECT COALESCE(MAX(position),0)+1 FROM tasks").fetchone()[0]
            fields = {"title": title(change.get("title")), "project_id": project,
                      "parent_id": parent, "position": position}
            due = change.get("due_date")
            if due is not None:
                fields["due_date"] = date.fromisoformat(text(due, 10)).isoformat()
            table = "tasks"
        elif operation == "task_done":
            done = change.get("done")
            if type(done) is not bool:
                raise ValueError("Estado de tarea inválido")
            tid = self._id("tasks", entity)
            if tid:
                self.db.set_task_done(tid, done, transaction=False)
            return "tasks" if tid else None
        elif operation in ("event_create", "event_edit", "event_delete"):
            eid = self._id("events", entity)
            if operation == "event_delete":
                if eid:
                    self.conn.execute("DELETE FROM events WHERE id=?", (eid,))
                return "events" if eid else None
            previous = self.db.event(eid) if eid else None
            if operation == "event_edit":
                if previous:
                    fields = self._event_fields(change, previous)
                    if fields:
                        dates_changed = ("start" in fields and fields["start"][:10] != previous["start"][:10]
                                         or "recurrence" in fields and fields["recurrence"] != previous["recurrence"])
                        if dates_changed:
                            self.conn.execute("DELETE FROM event_exceptions WHERE event_id=?", (eid,))
                            until = previous["recurrence_until"]
                            if until and fields.get("start", previous["start"])[:10] > until:
                                fields["recurrence_until"] = None
                        if dates_changed or "start" in fields:
                            self.conn.execute("DELETE FROM reminders_sent WHERE event_id=?", (eid,))
                        sets = ",".join(f"{column}=?" for column in fields)
                        self.conn.execute(f"UPDATE events SET {sets} WHERE id=?", (*fields.values(), eid))
                        return "events"
                return None
            fields = self._event_fields(change, None)
            if not {"start", "end", "title"} <= fields.keys():
                raise ValueError("Evento incompleto")
            table = "events"
        else:
            raise ValueError("Cambio de sincronización desconocido")
        fields["sync_key"] = entity
        columns = ",".join(fields)
        placeholders = ",".join("?" for _ in fields)
        result = self.conn.execute(
            f"INSERT INTO {table}({columns}) VALUES({placeholders}) ON CONFLICT(sync_key) DO NOTHING",
            tuple(fields.values()))
        return table if result.rowcount else None

    def _import_session(self, session, received, version):
        if not isinstance(session, dict):
            raise ValueError("Sesión inválida")
        sequence = session.get("seq")
        identifier = key(session.get("key"))
        kind = session.get("kind")
        seconds = session.get("seconds")
        completed = session.get("completed")
        start, end = session.get("start"), session.get("end")
        if (type(sequence) is not int or sequence <= received or not isinstance(kind, str) or kind not in KINDS
                or type(seconds) is not int or not 0 < seconds <= 2147483647 or type(completed) is not bool
                or type(start) is not int or type(end) is not int or start > end):
            raise ValueError("Sesión inválida")
        task_id = self._id("tasks", session.get("task_key")) if version == 2 else None
        project_id = self._id("projects", session.get("project_key")) if version == 2 else None
        if task_id and not project_id:
            project_id = self.db.task(task_id)["project_id"]
        cursor = self.conn.execute(
            "INSERT INTO pomodoro_sessions(kind,started_at,ended_at,seconds,completed,sync_key,sync_remote,task_id,project_id) "
            "VALUES(?,?,?,?,?,?,1,?,?) ON CONFLICT(sync_key) DO NOTHING",
            (kind, sql_time(start), sql_time(end), seconds, int(completed), identifier, task_id, project_id))
        return sequence, cursor.rowcount

    def respond(self, request):
        version = request.get("version")
        if type(version) is not int or version not in (1, 2):
            raise ValueError("Versiones de sincronización incompatibles")
        after = request.get("after")
        incoming = request.get("sessions")
        changes = request.get("changes", []) if version == 2 else []
        if (type(after) is not int or after != self.last_sent
                or not isinstance(incoming, list) or len(incoming) > BATCH
                or not isinstance(changes, list) or len(changes) > BATCH):
            raise ValueError("Lote de sincronización inválido")
        received = self.last_received
        imported = 0
        applied, changed = [], set()
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE" if incoming or changes else "BEGIN")
            for change in changes:
                if not isinstance(change, dict):
                    raise ValueError("Cambio de sincronización inválido")
                operation_key = key(change.get("change"))
                result = self.conn.execute("INSERT OR IGNORE INTO sync_applied(key) VALUES(?)", (operation_key,))
                if result.rowcount:
                    table = self._apply_change(change)
                    if table:
                        changed.add(table)
                applied.append(operation_key)
            for session in incoming:
                received, inserted = self._import_session(session, received, version)
                imported += inserted
            rows = self.conn.execute(
                "SELECT s.*, t.title AS task, p.name AS project, t.sync_key AS task_key, p.sync_key AS project_key "
                "FROM pomodoro_sessions s LEFT JOIN tasks t ON t.id=s.task_id LEFT JOIN projects p ON p.id=s.project_id "
                "WHERE s.sync_remote=0 AND s.id>? ORDER BY s.id LIMIT ?", (after, BATCH)).fetchall()
            outgoing = [{
                "seq": row["id"], "key": row["sync_key"], "kind": row["kind"],
                "start": millis(row["started_at"]), "end": millis(row["ended_at"]),
                "seconds": row["seconds"], "completed": bool(row["completed"]),
                "task": row["task"], "project": row["project"],
                **({field: row[field] for field in ("task_key", "project_key")} if version == 2 else {}),
            } for row in rows if row["kind"] in KINDS and row["seconds"] > 0]
            next_sent = rows[-1]["id"] if rows else after
            snapshot, catalog, revision = self._catalog(version, force=bool(changed))
            reply = {"version": version, "ack": received, "next": next_sent, "more": len(rows) == BATCH,
                     "sessions": outgoing, "revision": revision}
            if version == 2:
                reply["applied"] = applied
            if request.get("revision") != revision:
                reply["catalog"] = catalog
            encode(reply)
        self.last_sent, self.last_received = next_sent, received
        self.catalog_version, self.catalog, self.revision = snapshot, catalog, revision
        self.changed = changed | ({"sessions"} if imported else set())
        return reply, imported
