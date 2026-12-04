#!/usr/bin/env python3
"""Genera las campanas y los ruidos de fondo de Tidepool (escritorio y Android).

Los sonidos se sintetizan aquí, sin material de terceros. El resultado es
determinista: volver a ejecutarlo produce los mismos archivos.

    python3 tools/generar_sonidos.py                  # assets/sounds
    python3 tools/generar_sonidos.py --android RUTA   # copia además en RUTA/res/raw
"""
import argparse
import math
import random
import shutil
import wave
from array import array
from pathlib import Path

RATE = 22050
LOOP_SECONDS = 16
FADE_SECONDS = 1.5
OUT = Path(__file__).resolve().parent.parent / "assets" / "sounds"
TAU = 2 * math.pi


def silence(seconds):
    return [0.0] * int(RATE * seconds)


def tone(out, at, freq, length, gain, decay, partials=((1, 1.0),), attack=0.004):
    start = int(at * RATE)
    for ratio, level in partials:
        step = TAU * freq * ratio / RATE
        # Los parciales agudos se apagan antes, como en un cuerpo metálico.
        rate = decay * (1 + 0.35 * (ratio - 1))
        for i in range(min(int(length * RATE), len(out) - start)):
            t = i / RATE
            envelope = min(1.0, t / attack) * math.exp(-rate * t)
            out[start + i] += gain * level * envelope * math.sin(step * i)


def bell_campana():
    out = silence(2.6)
    partials = ((1, 1.0), (2.0, 0.6), (2.4, 0.4), (3.0, 0.25), (4.5, 0.2), (5.33, 0.12))
    tone(out, 0.0, 660, 2.6, 0.5, 2.2, partials)
    tone(out, 0.45, 660, 2.1, 0.5, 2.2, partials)
    return out


def bell_cuenco():
    out = silence(4.0)
    tone(out, 0.0, 228, 4.0, 0.6, 0.75, ((1, 1.0), (1.004, 0.8), (2.76, 0.5), (2.775, 0.35), (5.4, 0.18)), 0.02)
    return out


def bell_marimba():
    out = silence(1.8)
    for index, freq in enumerate((523.25, 659.25, 783.99, 1046.5)):
        tone(out, index * 0.17, freq, 1.1, 0.5, 6.0, ((1, 1.0), (3.9, 0.25), (9.2, 0.05)))
    return out


def bell_campanillas():
    out = silence(2.4)
    for index, freq in enumerate((1318.5, 1568.0, 1760.0, 2093.0, 2637.0, 2093.0)):
        tone(out, index * 0.13, freq, 1.5, 0.28, 3.2, ((1, 1.0), (2.76, 0.18)))
    return out


def bell_digital():
    out = silence(1.2)
    for at in (0.0, 0.2, 0.4, 0.75):
        tone(out, at, 1175 if at < 0.7 else 1568, 0.13 if at < 0.7 else 0.35, 0.45, 1.5, ((1, 1.0), (3, 0.2)))
    return out


def bell_gong():
    out = silence(4.2)
    tone(out, 0.0, 98, 4.2, 0.55, 0.8, ((1, 1.0), (1.48, 0.7), (2.09, 0.6), (2.93, 0.45), (4.07, 0.3), (5.8, 0.2)), 0.03)
    return out


def white(rng, count):
    return [rng.uniform(-1, 1) for _ in range(count)]


def lowpass(data, cutoff):
    alpha = 1 - math.exp(-TAU * cutoff / RATE)
    value, out = 0.0, []
    for sample in data:
        value += alpha * (sample - value)
        out.append(value)
    return out


def highpass(data, cutoff):
    return [a - b for a, b in zip(data, lowpass(data, cutoff))]


def brown(rng, count):
    value, out = 0.0, []
    for _ in range(count):
        value = 0.996 * value + rng.uniform(-1, 1) * 0.08
        out.append(value)
    return highpass(out, 25)


def pink(rng, count):
    # Filtro de Paul Kellet.
    b0 = b1 = b2 = 0.0
    out = []
    for _ in range(count):
        w = rng.uniform(-1, 1)
        b0 = 0.99765 * b0 + w * 0.0990460
        b1 = 0.96300 * b1 + w * 0.2965164
        b2 = 0.57000 * b2 + w * 1.0526913
        out.append(b0 + b1 + b2 + w * 0.1848)
    return out


def noise_blanco(rng, count):
    return white(rng, count)


def noise_rosa(rng, count):
    return pink(rng, count)


def noise_marron(rng, count):
    return brown(rng, count)


def noise_lluvia(rng, count):
    out = highpass(lowpass(pink(rng, count), 6000), 350)
    for _ in range(int(count / RATE * 55)):
        start, freq, gain = rng.randrange(count), rng.uniform(1400, 5200), rng.uniform(0.4, 2.2)
        for i in range(min(220, count - start)):
            out[start + i] += gain * math.exp(-i / 35) * math.sin(TAU * freq * i / RATE)
    return out


def noise_olas(rng, count):
    deep, foam = brown(rng, count), highpass(lowpass(pink(rng, count), 3500), 500)
    out = []
    for i in range(count):
        t = i / RATE
        swell = 0.5 - 0.5 * math.cos(TAU * t / 8)
        crest = max(0.0, 0.5 - 0.5 * math.cos(TAU * (t - 0.9) / 8)) ** 3
        out.append(deep[i] * (0.25 + swell) + foam[i] * 0.32 * crest)
    return out


def noise_viento(rng, count):
    low, high = lowpass(pink(rng, count), 380), highpass(lowpass(pink(rng, count), 950), 420)
    out = []
    for i in range(count):
        t = i / RATE
        gust = 0.65 + 0.25 * math.sin(TAU * t / 8) + 0.1 * math.sin(TAU * t / 3.2)
        out.append(low[i] * gust + high[i] * 0.8 * gust ** 4)
    return out


def noise_fogata(rng, count):
    out = [v * 0.7 for v in lowpass(brown(rng, count), 600)]
    for _ in range(int(count / RATE * 9)):
        start, gain, length = rng.randrange(count), rng.uniform(0.5, 4.0) ** 1.2, rng.randrange(25, 260)
        for i in range(min(length, count - start)):
            out[start + i] += gain * rng.uniform(-1, 1) * math.exp(-i / (length / 4))
    return out


def noise_reloj(rng, count):
    out = [v * 0.02 for v in brown(rng, count)]
    for beat in range(int(count / RATE)):
        start = int(beat * RATE)
        freq = 2100 if beat % 2 == 0 else 1550
        for i in range(min(500, count - start)):
            out[start + i] += math.exp(-i / 70) * (math.sin(TAU * freq * i / RATE) + 0.4 * rng.uniform(-1, 1))
    return out


def seamless(make, seed):
    """Funde el final sobre el principio para que el bucle no se note."""
    body, fade = RATE * LOOP_SECONDS, int(RATE * FADE_SECONDS)
    data = make(random.Random(seed), body + fade + RATE)[RATE:]
    out = data[:body]
    for i in range(fade):
        x = i / fade
        out[i] = data[i] * math.sin(x * math.pi / 2) + data[body + i] * math.cos(x * math.pi / 2)
    return out


def save(path, data, peak=None, rms=None):
    mean = sum(data) / len(data)
    data = [v - mean for v in data]
    top = max(abs(v) for v in data) or 1.0
    if rms:
        level = math.sqrt(sum(v * v for v in data) / len(data)) or 1.0
        scale = rms / level
    else:
        scale = peak / top
    pcm = array("h", (int(max(-1.0, min(1.0, math.tanh(v * scale) if rms else v * scale)) * 32000) for v in data))
    with wave.open(str(path), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(RATE)
        target.writeframes(pcm.tobytes())


BELLS = ("campana", "cuenco", "marimba", "campanillas", "digital", "gong")
# El reloj es casi todo silencio: se ajusta por pico y no por volumen medio.
NOISES = {"lluvia": 0.14, "olas": 0.14, "viento": 0.13, "fogata": 0.11,
          "marron": 0.16, "rosa": 0.11, "blanco": 0.07, "reloj": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--android", type=Path, help="carpeta src/main del proyecto Android")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for name in BELLS:
        data = globals()[f"bell_{name}"]()
        tail = int(RATE * 0.05)
        for i in range(tail):
            data[-1 - i] *= i / tail
        save(OUT / f"bell_{name}.wav", data, peak=0.85)
    for seed, (name, rms) in enumerate(NOISES.items(), start=11):
        data = seamless(globals()[f"noise_{name}"], seed)
        save(OUT / f"noise_{name}.wav", data, rms=rms, peak=None if rms else 0.45)
    if args.android:
        raw = args.android / "res" / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        for path in OUT.glob("*.wav"):
            shutil.copyfile(path, raw / path.name)
    print(f"{len(BELLS)} campanas y {len(NOISES)} ruidos en {OUT}")


if __name__ == "__main__":
    main()
