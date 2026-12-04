"""Bus de eventos, Pomodoro y Flowmodoro con bolsa finita de descanso."""
from __future__ import annotations

import json
import time
from datetime import datetime

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .audio import phase_of
from .db import Database
from .widgets import notify


class Bus(QObject):
    dataChanged = pyqtSignal(str)
    navigate = pyqtSignal(str, object)
    startPomodoroForTask = pyqtSignal(int)


MODES = {
    "work": ("Enfoque", "pomo_work"),
    "short": ("Descanso", "pomo_short"),
}


class PomodoroEngine(QObject):
    tick = pyqtSignal()
    stateChanged = pyqtSignal()
    finished = pyqtSignal(str)
    bell = pyqtSignal(str)  # "work" o "rest": fase a la que se pasa

    def __init__(self, db: Database, bus: Bus):
        super().__init__()
        self.db, self.bus = db, bus
        self.technique = db.get("timer_technique", "pomodoro")
        self.mode = "work"
        self.running = False
        self._started_at = None
        self._segment_initial = 0
        self._end_ts = None
        self._persist_at = time.monotonic()
        self.cycle = 0
        self.task_id = None
        self.project_id = None
        self.timer = QTimer(self, interval=250, timeout=self._on_timer)
        self._new_flow()
        try:
            saved = json.loads(db.get("flow_state", "null"))
            if isinstance(saved, dict) and all(isinstance(saved.get(k), (int, float)) and saved[k] >= 0
                                              for k in self.flow):
                if saved["work_goal"] > 0 and saved["break_budget"] > 0:
                    self.flow = saved
                    self.flow["work_done"] = min(saved["work_done"], saved["work_goal"])
                    self.flow["break_left"] = min(saved["break_left"], saved["break_budget"])
        except (ValueError, TypeError):
            pass
        self.mode = db.get("flow_phase", "work") if self.is_flow else "work"
        if self.mode not in ("work", "short"):
            self.mode = "work"
        self.total = self.remaining = self.duration_for(self.mode)

    @property
    def is_flow(self):
        return self.technique == "flow"

    def _new_flow(self):
        goal = max(1, self.db.get_int("flow_work_count", 4)) * max(1, self.db.get_int("pomo_work", 25)) * 60
        budget = max(1, self.db.get_int("flow_break_count", 4)) * max(1, self.db.get_int("pomo_short", 5)) * 60
        self.flow = dict(work_goal=goal, break_budget=budget, work_done=0, break_left=budget)

    def duration_for(self, mode):
        if self.is_flow:
            return (self.flow["work_goal"] - self.flow["work_done"]) if mode == "work" else self.flow["break_left"]
        return max(1, self.db.get_int(MODES[mode][1], 25)) * 60

    def label(self):
        if self.is_flow:
            return "Trabajo acumulado" if self.mode == "work" else "Bolsa de descanso"
        return MODES[self.mode][0]

    def set_technique(self, technique):
        if technique not in ("pomodoro", "flow") or technique == self.technique:
            return
        self.pause()
        self._record(False)
        self.persist()
        self.technique = technique
        self.db.set("timer_technique", technique)
        self.mode = "work"
        self.total = self.remaining = self.duration_for("work")
        self.stateChanged.emit()
        self.tick.emit()

    def set_mode(self, mode, autostart=False):
        if mode not in MODES:
            return
        self.pause()
        self._record(False)
        changed = mode != self.mode
        self.mode = mode
        self.total = self.remaining = self.duration_for(mode)
        self.persist()
        if changed:
            self.bell.emit(phase_of(mode))
        self.stateChanged.emit()
        self.tick.emit()
        if autostart:
            self.start()

    def reload_durations(self):
        # Un bloque iniciado conserva su presupuesto. Los ajustes se aplican al siguiente.
        if self.is_flow:
            if not self.running and self.flow["work_done"] == 0 and self.flow["break_left"] == self.flow["break_budget"]:
                self._new_flow()
                self.total = self.remaining = self.duration_for(self.mode)
                self.persist()
            self.tick.emit()
        elif not self.running and self._started_at is None:
            self.total = self.remaining = self.duration_for(self.mode)
            self.tick.emit()

    def start(self):
        if self.running or self.remaining <= 0:
            return
        if self._started_at is None:
            self._started_at = datetime.now()
            self._segment_initial = self.remaining
        self._end_ts = time.monotonic() + self.remaining
        self.running = True
        self.timer.start()
        self.stateChanged.emit()

    def pause(self):
        if not self.running:
            return
        self._update_remaining()
        self.running = False
        self.timer.stop()
        if self.remaining <= 0:
            self._complete()
            # Una pausa explícita nunca deja corriendo una fase automática.
            if self.running:
                self.pause()
            return
        if self.mode == "work":
            self._record(False)
        self.persist()
        self.stateChanged.emit()
        self.tick.emit()

    def toggle(self):
        self.pause() if self.running else self.start()

    def reset(self):
        self.pause()
        self._record(False)
        if self.is_flow:
            self._new_flow()
            self.mode = "work"
        self.total = self.remaining = self.duration_for(self.mode)
        self.persist()
        self.stateChanged.emit()
        self.tick.emit()

    def skip(self):
        self.pause()
        self._record(False)
        before = self.mode
        self._advance(auto=False)
        if self.mode != before:
            self.bell.emit(phase_of(self.mode))

    def progress(self):
        if self.is_flow:
            return (self.flow["work_done"] / self.flow["work_goal"] if self.mode == "work" else
                    1 - self.flow["break_left"] / self.flow["break_budget"])
        return 1 - self.remaining / self.total if self.total else 0

    def text(self):
        value = self.flow["work_done"] if self.is_flow and self.mode == "work" else self.remaining
        m, s = divmod(max(0, int(value + 0.5)), 60)
        return f"{m:02d}:{s:02d}"

    def _update_remaining(self):
        self.remaining = max(0, self._end_ts - time.monotonic())
        if self.is_flow:
            if self.mode == "work":
                self.flow["work_done"] = self.flow["work_goal"] - self.remaining
            else:
                self.flow["break_left"] = self.remaining

    def _on_timer(self):
        if not self.running:
            return
        self._update_remaining()
        self.tick.emit()
        if self.remaining <= 0:
            self._complete()
        elif self.is_flow and time.monotonic() - self._persist_at >= 15:
            self.persist()

    def _complete(self):
        self.running = False
        self.timer.stop()
        done_mode = self.mode
        self._record(True)
        if done_mode == "work" and not self.is_flow:
            self.cycle += 1
        self.bell.emit("rest" if done_mode == "work" else "work")
        if self.db.get("pomo_notify") == "1":
            if done_mode == "work":
                title, body = "☕ Hora de descansar", ("Meta de trabajo completada." if self.is_flow
                                                      else "Terminaste un bloque de trabajo.")
            else:
                title, body = "🔥 Hora de trabajar", ("Bolsa de descanso agotada." if self.is_flow
                                                     else "Terminó el descanso.")
            notify(title, body)
        self.finished.emit(done_mode)
        self._advance(auto=True)

    def _advance(self, auto):
        if self.is_flow:
            nxt = "short" if self.mode == "work" else "work"
            if self.duration_for(nxt) <= 0:
                nxt = self.mode
            self.mode = nxt
            self.total = self.remaining = self.duration_for(nxt)
            self.persist()
            self.stateChanged.emit()
            self.tick.emit()
            return  # En Flowmodoro eliges cuándo empezar cada fase.
        if self.mode == "work":
            nxt = "short"
            start = auto and self.db.get("pomo_auto_breaks") == "1"
        else:
            nxt = "work"
            start = auto and self.db.get("pomo_auto_work") == "1"
        self.mode = nxt
        self.total = self.remaining = self.duration_for(nxt)
        self.stateChanged.emit()
        self.tick.emit()
        if start:
            self.start()

    def _record(self, completed):
        if self._started_at is None:
            return
        spent = self._segment_initial - self.remaining
        if spent >= (1 if self.is_flow or self.mode == "work" else 30) or (completed and spent > 0):
            kind = f"flow_{'work' if self.mode == 'work' else 'break'}" if self.is_flow else self.mode
            self.db.add_session(kind, self._started_at, datetime.now(), max(1, int(spent)), completed,
                                self.task_id, self.project_id)
            self.bus.dataChanged.emit("sessions")
        self._started_at = None
        self._segment_initial = self.remaining

    def persist(self):
        self.db.set("flow_state", json.dumps(self.flow))
        self.db.set("flow_phase", self.mode if self.is_flow else self.db.get("flow_phase", "work"))
        self._persist_at = time.monotonic()

    def checkpoint(self):
        """Guarda tiempo real antes de cambiar tarea o cerrar, sin contar pausas."""
        running = self.running
        self.pause()
        self._record(False)
        self.persist()
        if running:
            self.start()
