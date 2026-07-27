#!/usr/bin/env python3
"""
Прогноз погоды для работы на улице (беседка).
"""

import json, sys, os, time
import urllib.request, urllib.error
import hashlib
from datetime import datetime, timezone, timedelta

API_KEY = os.getenv("YANDEX_WEATHER_KEY")
LAT = os.getenv("YANDEX_WEATHER_LAT")
LON = os.getenv("YANDEX_WEATHER_LON")
API_URL = "https://api.weather.yandex.ru/v2/forecast?lat={}&lon={}".format(
    LAT, LON
)
TEMP_C, PROB_C = 20, 50
RAIN_C = 2.0
HASH_F = os.path.expanduser("~/.hermes/.weather_hash")
FORCE_F = "/tmp/weather_forecast/force_send.me"


def is_ok(h):
    t = h.get("feels_like", 0)
    p = h.get("prec_prob", 0)
    r = h.get("prec_mm", 0)
    if t >= TEMP_C and p < PROB_C:
        return "ok" if r < RAIN_C else "ra"
    return "co"


def today_full_hash(fc_list):
    """Хешируем данные полных 24 ЧАСОВ СЕГОДНЯ."""
    fc0 = fc_list[0]
    parts = []
    for h in fc0["hours"]:
        ts = h.get("hour_ts")
        if ts:
            parts.append(
                "{}:{}:{}:{}:{}".format(
                    int(h["hour"]),
                    h["feels_like"],
                    h["prec_prob"],
                    h["prec_mm"],
                    h.get("condition", ""),
                )
            )
    return hashlib.sha256("|".join(sorted(parts)).encode()).hexdigest()[:16]


def save_hash(h):
    try:
        with open(HASH_F, "w") as f:
            f.write("{}:{}".format(h, int(time.time())))
    except Exception:
        pass


def cur_hash():
    try:
        with open(HASH_F) as f:
            p = f.read().split(":")
            return p[0], float(p[1])
    except Exception:
        return "", 0


def main():
    req = urllib.request.Request(
        API_URL,
        headers={"X-Yandex-Weather-Key": API_KEY},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        fc_raw = json.loads(r.read().decode())

    now = datetime.now(timezone.utc) + timedelta(hours=3)
    UTC3 = timezone(timedelta(hours=3))
    fc_list = fc_raw.get("forecasts", [])
    ch, ct = cur_hash()
    # Используем полный день (все 3 прогноза для хеша)
    nh = today_full_hash(fc_list)

    force = os.path.exists(FORCE_F)
    if force:
        try:
            os.remove(FORCE_F)
        except Exception:
            pass

    is_first = int(now.strftime("%M")) in (0, 30)
    is_morning = now.hour == 9
    is_evening = now.hour in (18, 19)

    # Если нет изменений — МОЛЧА (пусто stdout → ничего не прилетит)
    if nh == ch and not (is_first or is_morning or is_evening or force):
        sys.stdout.flush()
        return 0

    o = []
    o.append(
        "🏡 Погода для беседки  ({}° / {}%)".format(TEMP_C, PROB_C)
    )
    o.append("")
    o.append(
        "*{}  *{}*".format(now.strftime("%d.%m"), now.strftime("%H:%M"))
    )
    o.append("")

    dn = ["СЕГОДНЯ", "ЗАВТРА", "ПОСЛЕЗАВТРА"]
    work_count = 0
    current_hour = now.hour

    for di in range(min(3, len(fc_list))):
        f = fc_list[di]
        ds = f["date"].split("-")
        fd = datetime(
            int(ds[0]), int(ds[1]), int(ds[2]), tzinfo=UTC3
        ).date()

        hours = f.get("hours", [])
        hrs = []
        for h in hours:
            ts = h.get("hour_ts")
            if ts is None:
                continue
            hr = int(h["hour"])
            if hr < 9 or hr > 19:
                continue
            # Убираем прошедшие для СЕГОДНЯ
            if di == 0 and hr < current_hour:
                continue
            s = is_ok(h)
            hrs.append((hr, s, h))

        if not hrs:
            o.append("  *{}*  — нет данных".format(dn[di]))
            o.append("")
            continue

        hrs.sort(key=lambda x: x[0])
        slots = []
        cur = [hrs[0]]
        for i in range(1, len(hrs)):
            if hrs[i][0] - cur[-1][0] <= 1:
                cur.append(hrs[i])
            else:
                slots.append(cur)
                cur = [hrs[i]]
        slots.append(cur)

        if di == 0:
            o.append("* *")
        o.append("  *{}*".format(dn[di]))

        for sl in slots:
            hf = sl[0][0]
            hl = sl[-1][0]
            t_min = min(h[2]["feels_like"] for h in sl)
            t_max = max(h[2]["feels_like"] for h in sl)
            p_max = max(h[2]["prec_prob"] for h in sl)
            r_tot = sum(int(h[2]["prec_mm"]) for h in sl)
            work_count += sum(
                1 for _, s, _ in sl if s in ("ok", "ra")
            )
            o.append(
                "  {}–{} ч.  {}–{}°  rain max {}%  {}мм".format(
                    hf, hl, t_min, t_max, p_max, r_tot
                )
            )
            for hr, s, hd in sl:
                t = hd["feels_like"]
                p = hd["prec_prob"]
                r = hd["prec_mm"]

                has_rain = p > 0 and s in ("ok", "ra")
                if has_rain:
                    icon = "🌦️"
                elif s in ("ok", "ra"):
                    icon = "✅"
                else:
                    icon = "❌"

                rain_str = ""
                if p > 0:
                    rain_str = "rain {}%".format(p)

                mm_str = ""
                if r > 0:
                    mm_str = "{:.1f}мм".format(r)

                parts = [
                    "{:2d}ч  {}°".format(hr, t),
                ]
                if rain_str:
                    parts.append(rain_str)
                if mm_str:
                    parts.append(mm_str)

                o.append("    {}  {}".format(icon, "  ".join(parts)))
            o.append("")

    save_hash(nh)
    sys.stdout.write("\n")
    sys.stdout.write("\n".join(o))
    sys.stdout.write("\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
