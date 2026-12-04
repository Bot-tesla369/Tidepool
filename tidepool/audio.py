"""Campanas de cambio de fase y ruido de fondo para trabajo y descanso."""
from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, QUrl

from .widgets import play_file

SOUND_DIR = Path(__file__).resolve().parent.parent / "assets" / "sounds"

BELLS = {"campana": "Campana clásica", "cuenco": "Cuenco tibetano", "marimba": "Marimba",
         "campanillas": "Campanillas", "digital": "Pitido digital", "gong": "Gong"}
NOISES = {"lluvia": "Lluvia", "olas": "Olas del mar", "viento": "Viento", "fogata": "Fogata",
          "marron": "Ruido marrón", "rosa": "Ruido rosa", "blanco": "Ruido blanco", "reloj": "Tic-tac de reloj"}
OFF, CUSTOM = "off", "file"
# Ajuste -> (título, catálogo, prefijo de archivo)
SLOTS = {
    "bell_work": ("Campana al pasar a trabajo", BELLS, "bell"),
    "bell_rest": ("Campana al pasar a descanso", BELLS, "bell"),
    "noise_work": ("Ruido de fondo en trabajo", NOISES, "noise"),
    "noise_rest": ("Ruido de fondo en descanso", NOISES, "noise"),
}


def phase_of(mode: str) -> str:
    return "work" if mode == "work" else "rest"


def sound_path(db, slot: str) -> Path | None:
    _, catalog, prefix = SLOTS[slot]
    choice = db.get(slot, OFF)
    if choice == CUSTOM:
        path = Path(db.get(slot + "_file", ""))
    elif choice in catalog:
        path = SOUND_DIR / f"{prefix}_{choice}.wav"
    else:
        return None
    return path if path.is_file() else None


class _Voice(QObject):
    """Un canal de audio. WAV usa QSoundEffect (bucle sin cortes); el resto QMediaPlayer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = None
        self._effect = self._player = self._output = None

    def play(self, path: Path, volume: float, loop: bool):
        self.stop()
        try:
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer, QSoundEffect
        except ImportError:
            if not loop:
                play_file(path)
            return
        url = QUrl.fromLocalFile(str(path))
        if path.suffix.lower() == ".wav":
            self._effect = QSoundEffect(self)
            self._effect.setSource(url)
            self._effect.setLoopCount(QSoundEffect.Loop.Infinite.value if loop else 1)
            self._effect.setVolume(volume)
            self._effect.play()
        else:
            self._player = QMediaPlayer(self)
            self._output = QAudioOutput(self)
            self._player.setAudioOutput(self._output)
            self._output.setVolume(volume)
            self._player.setSource(url)
            self._player.setLoops(QMediaPlayer.Loops.Infinite.value if loop else 1)
            self._player.errorOccurred.connect(lambda _, text: logging.warning("Tidepool audio: %s", text))
            self._player.play()
        self.path = path

    def set_volume(self, volume: float):
        if self._effect:
            self._effect.setVolume(volume)
        if self._output:
            self._output.setVolume(volume)

    def stop(self):
        for source in (self._effect, self._player):
            if source:
                source.stop()
                source.deleteLater()
        if self._output:
            self._output.deleteLater()
        self._effect = self._player = self._output = None
        self.path = None


class SoundDirector(QObject):
    def __init__(self, db, engine, bus, parent=None):
        super().__init__(parent)
        self.db, self.engine = db, engine
        self.bell = _Voice(self)
        self.noise = _Voice(self)
        self.sample = _Voice(self)
        self._pending = QTimer(self, singleShot=True, interval=0, timeout=self.update)
        self._sample_end = QTimer(self, singleShot=True, interval=6000, timeout=self.stop_preview)
        engine.bell.connect(self.ring)
        # Se agrupan los cambios seguidos: un punto de control pausa y reanuda al instante.
        engine.stateChanged.connect(self._pending.start)
        bus.dataChanged.connect(lambda what: what == "settings" and self._pending.start())

    def _volume(self, key):
        return max(0, min(100, self.db.get_int(key, 70))) / 100

    def ring(self, phase: str):
        path = sound_path(self.db, f"bell_{phase}")
        if path and self.db.get("pomo_sound") == "1":
            self.bell.play(path, self._volume("bell_volume"), loop=False)

    def update(self):
        path = sound_path(self.db, f"noise_{phase_of(self.engine.mode)}") if self.engine.running else None
        if path is None or self.sample.path:
            self.noise.stop()
        elif path == self.noise.path:
            self.noise.set_volume(self._volume("noise_volume"))
        else:
            self.noise.play(path, self._volume("noise_volume"), loop=True)

    def preview(self, slot: str):
        playing = self.sample.path
        self.stop_preview()
        path = sound_path(self.db, slot)
        if not path or path == playing:
            return
        noise = slot.startswith("noise")
        self.noise.stop()
        self.sample.play(path, self._volume("noise_volume" if noise else "bell_volume"), loop=noise)
        self._sample_end.start()

    def stop_preview(self):
        self._sample_end.stop()
        self.sample.stop()
        self._pending.start()

    def close(self):
        for voice in (self.bell, self.noise, self.sample):
            voice.stop()
