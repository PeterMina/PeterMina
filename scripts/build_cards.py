#!/usr/bin/env python3
"""Draw the contribution city and the stats card for a GitHub profile.

Usage:  python3 scripts/build_cards.py <github-login> <out-dir>
Needs GITHUB_TOKEN in the environment (the GitHub Actions token is enough).
Standard library only, so the daily job installs nothing.
"""

import datetime as dt
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

VOLT = "#D7FF3F"
INK = "#15171C"
PAPER = "#F2F2EE"
LINE = "#262A33"
MUTED = "#8B8F98"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"

CALENDAR = """
query($login: String!, $from: DateTime, $to: DateTime) {
  user(login: $login) {
    createdAt
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
  }
}
"""


def graphql(query, variables, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-cards",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub returned errors: {body['errors']}")
    if not body["data"]["user"]:
        raise SystemExit("User not found")
    return body["data"]["user"]


def fetch(login, token):
    """Return (weeks of the last year, {date: count} since the account began)."""
    last_year = graphql(CALENDAR, {"login": login, "from": None, "to": None}, token)
    weeks = last_year["contributionsCollection"]["contributionCalendar"]["weeks"]
    created = dt.datetime.fromisoformat(last_year["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    every_day = {}
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        user = graphql(
            CALENDAR,
            {"login": login, "from": start.isoformat(), "to": end.isoformat()},
            token,
        )
        for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                every_day[day["date"]] = day["contributionCount"]
    return weeks, every_day, created


# ---------------------------------------------------------------- numbers


def streaks(every_day, today):
    dates = sorted(d for d in every_day if dt.date.fromisoformat(d) <= today)
    longest, run, run_start, best = 0, 0, None, (None, None)
    for d in dates:
        if every_day[d] > 0:
            run += 1
            run_start = run_start or d
            if run > longest:
                longest, best = run, (run_start, d)
        else:
            run, run_start = 0, None
    # The current streak may still continue today, so a quiet today does not end it.
    current, day = 0, today
    if every_day.get(day.isoformat(), 0) == 0:
        day -= dt.timedelta(days=1)
    while every_day.get(day.isoformat(), 0) > 0:
        current += 1
        day -= dt.timedelta(days=1)
    current_since = (day + dt.timedelta(days=1)).isoformat() if current else None
    return current, current_since, longest, best


def short_date(iso, with_year=False):
    d = dt.date.fromisoformat(iso)
    text = f"{d.strftime('%b')} {d.day}"
    return f"{text}, {d.year}" if with_year else text


CARD_W, CARD_H = 400, 196


def card_open(title):
    """Start a small stats card. Two of them sit side by side on a computer and stack on a phone."""
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CARD_W} {CARD_H}" width="{CARD_W}" height="{CARD_H}" role="img" aria-labelledby="t">',
        f'<title id="t">{title}</title>',
        "<style>",
        f"text{{font-family:{SANS};font-variant-numeric:tabular-nums}}",
        ".in{animation:in .8s cubic-bezier(.2,.8,.2,1) both}",
        "@keyframes in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}",
        ".pulse{animation:pulse 1.6s ease-in-out infinite}",
        "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.25}}",
        "@media (prefers-reduced-motion:reduce){.in,.pulse{animation:none}}",
        "</style>",
        f'<rect x=".5" y=".5" width="{CARD_W - 1}" height="{CARD_H - 1}" rx="16" fill="{INK}" stroke="{LINE}"/>',
    ]


def stats_cards(weeks, every_day, created, today):
    """Return (total card, streaks card) as SVG text."""
    days = [day for week in weeks for day in week["contributionDays"]]
    year_total = sum(d["contributionCount"] for d in days)
    active = sum(1 for d in days if d["contributionCount"] > 0)
    best_day = max(days, key=lambda d: d["contributionCount"])
    all_time = sum(every_day.values())
    current, current_since, longest, (long_from, long_to) = streaks(every_day, today)

    def days_word(n):
        return "day" if n == 1 else "days"

    total = card_open(f"{year_total:,} contributions in the last 12 months, {all_time:,} in total since {created.year}")
    total += [
        f'<rect x="30" y="50" width="4" height="78" rx="2" fill="{VOLT}"/>',
        f'<g class="in"><text x="50" y="64" fill="{MUTED}" font-size="12" letter-spacing="1.6">CONTRIBUTIONS · LAST 12 MONTHS</text>',
        f'<text x="48" y="126" fill="{VOLT}" font-size="62" font-weight="800">{year_total:,}</text>',
        f'<text x="50" y="160" fill="{PAPER}" font-size="15">{all_time:,} in total since {created.year}</text></g>',
        "</svg>",
    ]

    tiles = [
        (f"{current}", days_word(current), "current streak",
         f"since {short_date(current_since)}" if current else "starts with the next commit"),
        (f"{longest}", days_word(longest), "longest streak",
         f"{short_date(long_from, long_from[:4] != long_to[:4])} to {short_date(long_to, True)}" if longest else ""),
        (f"{best_day['contributionCount']:,}", "", "best day",
         f"on {short_date(best_day['date'], True)}"),
        (f"{active}", f"of {len(days)}", "active days", "in the last 12 months"),
    ]
    streak_card = card_open(
        f"Current streak {current} {days_word(current)}, longest streak {longest} {days_word(longest)}, "
        f"best day {best_day['contributionCount']:,}, {active} active days"
    )
    for i, (value, unit, label, note) in enumerate(tiles):
        x = 36 + (i % 2) * 182
        y = 32 + (i // 2) * 80
        streak_card.append(f'<g class="in" style="animation-delay:{0.15 + i * 0.12:.2f}s">')
        streak_card.append(f'<text x="{x}" y="{y + 12}" fill="{MUTED}" font-size="12" letter-spacing="1.2">{label.upper()}</text>')
        streak_card.append(
            f'<text x="{x}" y="{y + 44}" fill="{PAPER}" font-size="30" font-weight="700">{value}'
            f'<tspan fill="{MUTED}" font-size="15" font-weight="500" dx="6">{unit}</tspan></text>'
        )
        streak_card.append(f'<text x="{x}" y="{y + 64}" fill="{MUTED}" font-size="12">{note}</text>')
        if i == 0 and current:
            streak_card.append(f'<circle class="pulse" cx="{x - 13}" cy="{y + 8}" r="4" fill="{VOLT}"/>')
        streak_card.append("</g>")
    streak_card.append("</svg>")
    return "\n".join(total), "\n".join(streak_card)


# ---------------------------------------------------------------- city


def mix(a, b, t):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(pa, pb))


def shade(color, factor):
    return mix("#000000", color, factor)


LEVEL_MIX = {"FIRST_QUARTILE": 0.32, "SECOND_QUARTILE": 0.55, "THIRD_QUARTILE": 0.78, "FOURTH_QUARTILE": 1.0}

CELL = 14.0
FOOT = 0.74          # share of a cell the building covers
WEEK = (CELL, CELL * 0.19)          # one step along the weeks, on screen
WEEKDAY = (-CELL * 0.58, CELL * 0.50)  # one step along the days, on screen
TALLEST = 96.0


def city_svg(weeks, today):
    days = []
    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            days.append((x, day["weekday"], day["contributionCount"], day["contributionLevel"], day["date"]))
    year_total = sum(d[2] for d in days)
    busy = sorted(d[2] for d in days if d[2] > 0) or [1]
    cap = busy[min(len(busy) - 1, int(len(busy) * 0.95))]

    def height(count):
        if count == 0:
            return 1.5
        return 4 + TALLEST * min(1.0, count / cap) ** 0.65

    def ground(gx, gy):
        return (gx * WEEK[0] + gy * WEEKDAY[0], gx * WEEK[1] + gy * WEEKDAY[1])

    # Find the drawing's edges so the card fits it exactly.
    corners = [ground(gx, gy) for gx in (0, len(weeks)) for gy in (0, 7)]
    min_x = min(p[0] for p in corners)
    max_x = max(p[0] for p in corners)
    min_y = min(p[1] for p in corners) - TALLEST - 6
    max_y = max(p[1] for p in corners)
    pad_x, pad_top, pad_bottom = 30, 30, 46
    width = math.ceil(max_x - min_x + 2 * pad_x)
    height_px = math.ceil(max_y - min_y + pad_top + pad_bottom)
    ox, oy = pad_x - min_x, pad_top - min_y

    def point(gx, gy, lift=0.0):
        sx, sy = ground(gx, gy)
        return f"{ox + sx:.1f},{oy + sy - lift:.1f}"

    first = dt.date.fromisoformat(days[0][4])
    last = dt.date.fromisoformat(days[-1][4])
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height_px}" width="{width}" height="{height_px}" role="img" aria-labelledby="t">',
        f'<title id="t">{year_total:,} contributions from {short_date(first.isoformat(), True)} to {short_date(last.isoformat(), True)}, drawn as a city: one building per day</title>',
        "<style>",
        f"text{{font-family:{SANS}}}",
        ".b{animation:rise .7s cubic-bezier(.2,.8,.2,1) both}",
        "@keyframes rise{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}",
        ".pulse{animation:pulse 1.6s ease-in-out infinite}",
        "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.2}}",
        "@media (prefers-reduced-motion:reduce){.b,.pulse{animation:none}}",
    ]
    out += [f".w{x}{{animation-delay:{0.2 + x * 0.035:.3f}s}}" for x in range(len(weeks))]
    out.append("</style>")
    out.append(f'<rect x=".5" y=".5" width="{width - 1}" height="{height_px - 1}" rx="16" fill="{INK}" stroke="{LINE}"/>')

    # Title in the empty top-right corner, legend in the empty bottom-left corner.
    out.append(f'<text x="{width - 30}" y="44" text-anchor="end" fill="{MUTED}" font-size="12" letter-spacing="1.6">ONE BUILDING PER DAY</text>')
    out.append(f'<text x="{width - 30}" y="76" text-anchor="end" fill="{PAPER}" font-size="26" font-weight="700">my last 12 months, as a city</text>')
    out.append(f'<text x="{width - 30}" y="100" text-anchor="end" fill="{MUTED}" font-size="13">{short_date(first.isoformat(), True)} to {short_date(last.isoformat(), True)}</text>')

    lx, ly = 30, height_px - 26
    out.append(f'<text x="{lx}" y="{ly}" fill="{MUTED}" font-size="12">less</text>')
    swatches = ["#23272F"] + [mix(INK, VOLT, t) for t in LEVEL_MIX.values()]
    for i, color in enumerate(swatches):
        out.append(f'<rect x="{lx + 34 + i * 17}" y="{ly - 10}" width="12" height="12" rx="2" fill="{color}"/>')
    out.append(f'<text x="{lx + 34 + len(swatches) * 17 + 4}" y="{ly}" fill="{MUTED}" font-size="12">more</text>')

    # Month names along the front edge.
    angle = math.degrees(math.atan2(WEEK[1], WEEK[0]))
    seen = None
    for x, week in enumerate(weeks):
        month = dt.date.fromisoformat(week["contributionDays"][0]["date"]).strftime("%b")
        if month != seen and x > 0:
            sx, sy = ground(x, 7.9)
            out.append(
                f'<text x="{ox + sx:.1f}" y="{oy + sy + 12:.1f}" fill="{MUTED}" font-size="11" '
                f'transform="rotate({angle:.1f} {ox + sx:.1f} {oy + sy + 12:.1f})">{month}</text>'
            )
        seen = month

    margin = (1 - FOOT) / 2
    order = sorted(days, key=lambda d: d[0] * WEEK[1] + d[1] * WEEKDAY[1])
    for x, y, count, level, date in order:
        lift = height(count)
        if count == 0:
            top, front, right = "#23272F", "#1C1F25", "#191B21"
        else:
            top = mix(INK, VOLT, LEVEL_MIX[level])
            front, right = shade(top, 0.70), shade(top, 0.52)
        x0, y0, x1, y1 = x + margin, y + margin, x + margin + FOOT, y + margin + FOOT
        out.append(f'<g class="b w{x}"><title>{count} on {short_date(date, True)}</title>')
        out.append(f'<polygon fill="{front}" points="{point(x0, y1)} {point(x1, y1)} {point(x1, y1, lift)} {point(x0, y1, lift)}"/>')
        out.append(f'<polygon fill="{right}" points="{point(x1, y0)} {point(x1, y1)} {point(x1, y1, lift)} {point(x1, y0, lift)}"/>')
        out.append(f'<polygon fill="{top}" points="{point(x0, y0, lift)} {point(x1, y0, lift)} {point(x1, y1, lift)} {point(x0, y1, lift)}"/>')
        out.append("</g>")
        if date == last.isoformat():
            cx, cy = ground(x + 0.5, y + 0.5)
            out.append(f'<circle class="pulse" cx="{ox + cx:.1f}" cy="{oy + cy - lift - 9:.1f}" r="3.5" fill="{VOLT}"/>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    login, out_dir = sys.argv[1], Path(sys.argv[2])
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN first")
    weeks, every_day, created = fetch(login, token)
    today = dt.date.fromisoformat(weeks[-1]["contributionDays"][-1]["date"])
    out_dir.mkdir(parents=True, exist_ok=True)
    total, streak_card = stats_cards(weeks, every_day, created, today)
    (out_dir / "stats-total.svg").write_text(total)
    (out_dir / "stats-streaks.svg").write_text(streak_card)
    (out_dir / "city.svg").write_text(city_svg(weeks, today))
    print(f"Wrote stats-total.svg, stats-streaks.svg and city.svg to {out_dir}")


if __name__ == "__main__":
    main()
