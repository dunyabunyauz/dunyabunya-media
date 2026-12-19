"""Admin reply qilib yozgan vaqtni tushunadi.

Qabul qilinadigan ko'rinishlar:
  19:00                      -> bugun 19:00 (o'tib ketgan bo'lsa -> ertaga)
  23.00                      -> bugun 23:00
  20.12 21:30                -> shu yil 20-dekabr 21:30
  20.12.2026 21:30           -> aniq sana
  20.12.2026 21.30           -> xuddi shunday
"""
import re
from datetime import datetime, timedelta

_TIME = r"(\d{1,2})[:.](\d{2})"
_DATE = r"(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?"

_re_time_only = re.compile(rf"^{_TIME}$")
_re_date_time = re.compile(rf"^{_DATE}\s+{_TIME}$")


def parse_schedule(text: str, now: datetime):
    """Matnni datetime ga aylantiradi (now ning timezone'ida). Tushunmasa None."""
    text = text.strip()

    m = _re_time_only.match(text)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            return None
        dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if dt <= now:
            dt += timedelta(days=1)
        return dt

    m = _re_date_time.match(text)
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        year = m.group(3)
        hh, mm = int(m.group(4)), int(m.group(5))
        if year is None:
            year = now.year
        else:
            year = int(year)
            if year < 100:
                year += 2000
        try:
            return now.replace(year=year, month=month, day=day,
                               hour=hh, minute=mm, second=0, microsecond=0)
        except ValueError:
            return None

    return None
