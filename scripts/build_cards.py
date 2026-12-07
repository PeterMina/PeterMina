#!/usr/bin/env python3
"""Draw the stats cards and the night skyline for a GitHub profile.

Usage:  python3 scripts/build_cards.py <github-login> <out-dir>
Needs GITHUB_TOKEN in the environment (the GitHub Actions token is enough).
Standard library only, so the daily job installs nothing.
"""

import datetime as dt
import json
import os
import random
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
# The stats cards use the YouTube banner's look: Avenir Next, lowercase spaced labels,
# and its row of arches. ARCH_R and ARCH_STROKE match the banner's arches as they show
# on screen (the banner is drawn 1200 wide but shown about 846 wide, the cards 400 wide).
CARD_FONT = "'Avenir Next', Avenir, " + SANS
ARCH_GREY = "#1F232A"
ARCH_R, ARCH_STROKE, ARCH_CY = 99, 14, 178
ARCH_LEGS = (-167, 31, 229)  # left leg of each grey arch
VOLT_ARCH_LEG = 328  # half an arch to the right of the grey ones, like on the banner


def arch(left, colour, extra=""):
    """One arch: a leg up from below the card, a half circle, a leg back down."""
    right = left + 2 * ARCH_R
    return (
        f'<path{extra} d="M{left} {CARD_H + 20} V{ARCH_CY} A{ARCH_R} {ARCH_R} 0 0 1 {right} {ARCH_CY} V{CARD_H + 20}" '
        f'fill="none" stroke="{colour}" stroke-width="{ARCH_STROKE}"/>'
    )


def card_open(title, volt_arch=False):
    """Start a small stats card. Two of them sit side by side on a computer and stack on a phone."""
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CARD_W} {CARD_H}" width="{CARD_W}" height="{CARD_H}" role="img" aria-labelledby="t">',
        f'<title id="t">{title}</title>',
        "<style>",
        f"text{{font-family:{CARD_FONT};font-variant-numeric:tabular-nums}}",
        ".in{animation:in .8s cubic-bezier(.2,.8,.2,1) both}",
        "@keyframes in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}",
        ".pulse{animation:pulse 1.6s ease-in-out infinite}",
        "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.25}}",
        ".draw{stroke-dasharray:1;stroke-dashoffset:1;animation:draw 1.6s .4s cubic-bezier(.6,0,.2,1) forwards}",
        "@keyframes draw{to{stroke-dashoffset:0}}",
        "@media (prefers-reduced-motion:reduce){.in,.pulse{animation:none}.draw{animation:none;stroke-dashoffset:0}}",
        "</style>",
        f'<defs><clipPath id="card"><rect width="{CARD_W}" height="{CARD_H}" rx="16"/></clipPath></defs>',
        f'<g clip-path="url(#card)"><rect width="{CARD_W}" height="{CARD_H}" fill="{INK}"/>',
    ]
    out += [arch(left, ARCH_GREY) for left in ARCH_LEGS]
    if volt_arch:
        out.append(arch(VOLT_ARCH_LEG, VOLT, ' class="draw" pathLength="1"'))
    out += [
        "</g>",
        f'<rect x=".5" y=".5" width="{CARD_W - 1}" height="{CARD_H - 1}" rx="16" fill="none" stroke="{LINE}"/>',
    ]
    return out


def label(x, y, text):
    """A small lowercase label, spaced out like the tagline on the banner."""
    return f'<text x="{x}" y="{y}" fill="{PAPER}" fill-opacity=".82" font-size="13" font-weight="500" letter-spacing="1.4">{text}</text>'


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

    total = card_open(
        f"{year_total:,} contributions in the last 12 months, {all_time:,} in total since {created.year}",
        volt_arch=True,
    )
    total += [
        '<g class="in">',
        label(32, 46, "contributions · last 12 months"),
        f'<text x="29" y="112" fill="{VOLT}" font-size="62" font-weight="700">{year_total:,}</text>',
        f'<text x="32" y="150" fill="{PAPER}" fill-opacity=".82" font-size="15" font-weight="500">{all_time:,} in total since {created.year}</text>',
        "</g>",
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
    for i, (value, unit, name, note) in enumerate(tiles):
        x = 36 + (i % 2) * 182
        y = 32 + (i // 2) * 80
        streak_card.append(f'<g class="in" style="animation-delay:{0.15 + i * 0.12:.2f}s">')
        streak_card.append(label(x, y + 12, name))
        streak_card.append(
            f'<text x="{x}" y="{y + 44}" fill="{PAPER}" font-size="30" font-weight="700">{value}'
            f'<tspan fill-opacity=".6" font-size="15" font-weight="500" dx="6">{unit}</tspan></text>'
        )
        streak_card.append(f'<text x="{x}" y="{y + 64}" fill="{PAPER}" fill-opacity=".6" font-size="12" font-weight="500">{note}</text>')
        if i == 0 and current:
            streak_card.append(f'<circle class="pulse" cx="{x - 13}" cy="{y + 8}" r="4" fill="{VOLT}"/>')
        streak_card.append("</g>")
    streak_card.append("</svg>")
    return "\n".join(total), "\n".join(streak_card)


# ---------------------------------------------------------------- skyline


def month_starts(weeks):
    """(week index, short month name) for each week where a new month begins."""
    seen, starts = None, []
    for x, week in enumerate(weeks):
        month = dt.date.fromisoformat(week["contributionDays"][0]["date"]).strftime("%b")
        if month != seen and x > 0:
            starts.append((x, month))
        seen = month
    return starts


def skyline_svg(weeks):
    """One building per week, seen from the street. Lit windows stand for the days with contributions."""
    totals = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    active = [sum(1 for d in w["contributionDays"] if d["contributionCount"] > 0) for w in weeks]
    year_total = sum(totals)
    span = (f"{short_date(weeks[0]['contributionDays'][0]['date'], True)} to "
            f"{short_date(weeks[-1]['contributionDays'][-1]['date'], True)}")
    busy = sorted(t for t in totals if t > 0) or [1]
    cap = busy[min(len(busy) - 1, int(len(busy) * 0.95))]

    w, h = 860, 400
    ground = h - 58
    left, right = 30, w - 30
    step = (right - left) / len(weeks)
    width = step - 3.2
    heights = [8 + 205 * min(1.0, t / cap) ** 0.6 if t else 6 for t in totals]
    tallest = max(range(len(weeks)), key=lambda i: heights[i])
    rng = random.Random(7)  # same stars and windows every night for the same data

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t">',
        f'<title id="t">{year_total:,} contributions from {span}, drawn as a night skyline: one building per week</title>',
        "<style>",
        f"text{{font-family:{SANS}}}",
        ".bd{animation:up .8s cubic-bezier(.2,.8,.2,1) both}",
        "@keyframes up{from{transform:translateY(30px);opacity:0}to{transform:none;opacity:1}}",
        ".tw{animation:tw 2.4s ease-in-out infinite}",
        "@keyframes tw{0%,100%{opacity:1}50%{opacity:.15}}",
        ".st{animation:st 3s ease-in-out infinite}",
        "@keyframes st{0%,100%{opacity:.9}50%{opacity:.2}}",
        ".bl{animation:bl 1.2s steps(1) infinite}",
        "@keyframes bl{50%{opacity:0}}",
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}",
        "</style>",
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="16" fill="{INK}" stroke="{LINE}"/>',
        f'<text x="30" y="44" fill="{MUTED}" font-size="12" letter-spacing="1.6">ONE BUILDING PER WEEK · LIT WINDOWS = BUSY DAYS</text>',
        f'<text x="30" y="76" fill="{PAPER}" font-size="26" font-weight="700">my last 12 months, as a skyline</text>',
        f'<text x="30" y="100" fill="{MUTED}" font-size="13">{span}</text>',
    ]
    for _ in range(46):
        sx, sy = rng.uniform(40, w - 40), rng.uniform(118, 250)
        r = rng.choice([0.8, 0.8, 1.1, 1.4])
        out.append(f'<circle class="st" style="animation-delay:{rng.uniform(0, 3):.2f}s" cx="{sx:.1f}" cy="{sy:.1f}" r="{r}" fill="{PAPER}"/>')
    out.append(f'<circle cx="{w - 72}" cy="58" r="18" fill="{VOLT}"/><circle cx="{w - 63}" cy="51" r="16" fill="{INK}"/>')

    for i in range(len(weeks)):
        x = left + i * step
        top = ground - heights[i]
        out.append(f'<g class="bd" style="animation-delay:{0.15 + i * 0.025:.3f}s">')
        out.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{width:.1f}" height="{heights[i]:.1f}" fill="#1D2129"/>')
        out.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{width:.1f}" height="2" fill="#2B303A"/>')
        lit_share = active[i] / 7
        row_y = top + 6
        while row_y < ground - 6:
            for cx in (x + 2.6, x + width - 4.6):
                if rng.random() < lit_share * 0.85:
                    twinkle = rng.random() < 0.05
                    attrs = f' class="tw" style="animation-delay:{rng.uniform(0, 2.4):.2f}s"' if twinkle else ""
                    out.append(f'<rect{attrs} x="{cx:.1f}" y="{row_y:.1f}" width="2" height="3" fill="{VOLT}" opacity="{0.55 + 0.45 * lit_share:.2f}"/>')
            row_y += 6.5
        if i == tallest:
            mid = x + width / 2
            out.append(f'<line x1="{mid:.1f}" y1="{top:.1f}" x2="{mid:.1f}" y2="{top - 16:.1f}" stroke="#2B303A" stroke-width="1.5"/>')
            out.append(f'<circle class="bl" cx="{mid:.1f}" cy="{top - 17:.1f}" r="2.6" fill="{VOLT}"/>')
        out.append("</g>")

    out.append(f'<line x1="22" y1="{ground}" x2="{w - 22}" y2="{ground}" stroke="{LINE}" stroke-width="2"/>')
    for x, month in month_starts(weeks):
        out.append(f'<text x="{left + x * step:.1f}" y="{ground + 22}" fill="{MUTED}" font-size="11">{month}</text>')
    out.append(f'<text x="{w - 30}" y="{h - 18}" text-anchor="end" fill="{MUTED}" font-size="12">{year_total:,} contributions</text>')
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
    (out_dir / "skyline.svg").write_text(skyline_svg(weeks))
    print(f"Wrote stats-total.svg, stats-streaks.svg and skyline.svg to {out_dir}")


if __name__ == "__main__":
    main()
