"""Feriados nacionales de Perú, calculados localmente sin crear proyectos."""
from datetime import date, datetime, time, timedelta

HOLIDAY_SOURCE = "https://leyes.congreso.gob.pe/Documentos/2021_2026/ADLP/Texto_Consolidado/31822-TXM.pdf"
HOLIDAY_CHECKED = "2026-11-29"
# Artículo 6 del DL 713, modificado por la Ley 31822. Conjunto completo desde 2024.
FIXED_HOLIDAYS = (
    (1, 1, "Año Nuevo"), (5, 1, "Día del Trabajo"),
    (6, 7, "Batalla de Arica y Día de la Bandera"), (6, 29, "San Pedro y San Pablo"),
    (7, 23, "Día de la Fuerza Aérea del Perú"),
    (7, 28, "Fiestas Patrias"), (7, 29, "Fiestas Patrias"),
    (8, 6, "Batalla de Junín"), (8, 30, "Santa Rosa de Lima"),
    (10, 8, "Combate de Angamos"), (11, 1, "Todos los Santos"),
    (12, 8, "Inmaculada Concepción"), (12, 9, "Batalla de Ayacucho"), (12, 25, "Navidad"),
)


def easter_sunday(year: int) -> date:
    """Fecha de Pascua según el calendario gregoriano."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def peru_holidays(year: int) -> list[dict]:
    if year < 2024:
        return []
    days = [(date(year, month, day), name) for month, day, name in FIXED_HOLIDAYS]
    easter = easter_sunday(year)
    days.extend(((easter - timedelta(days=3), "Jueves Santo"),
                 (easter - timedelta(days=2), "Viernes Santo")))
    return [dict(id=-day.toordinal(), title="🇵🇪 " + name, calendar_kind="peru_holidays",
                 start=f"{day}T00:00", end=f"{day}T23:59", all_day=1, color="#ef5350",
                 recurrence="none", recurrence_until=None, reminder_minutes=-1, project_id=None,
                 description=f"Feriado nacional del Perú. Fuente: {HOLIDAY_SOURCE}", location="",
                 occ_start=datetime.combine(day, time.min), occ_end=datetime.combine(day, time(23, 59)))
            for day, name in sorted(days)]
