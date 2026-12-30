#!/usr/bin/env python3
"""Build the profile's activity SVG from GitHub's public contributions and PRs."""
import argparse
import datetime as dt
import html
import json
import os
import pathlib
import time
import urllib.parse
import urllib.request

USER = "mourya-2007"
OUTPUT = pathlib.Path("art/crimson/activity.svg")
QUERY = """
query Activity($login: String!, $from: DateTime!, $month: DateTime!, $to: DateTime!) {
  user(login: $login) {
    year: contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    month: contributionsCollection(from: $month, to: $to) {
      totalCommitContributions
    }
  }
}
"""
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
PALETTE = ["#25202a", "#244d36", "#32784a", "#4ca667", "#81d98a"]


def request_json(url, payload=None, token=None):
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "crimson-profile-activity"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, headers=headers,
                                 data=json.dumps(payload).encode() if payload else None)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return json.load(response)
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def fetch_pr_count(state):
    # Public search: unauthenticated avoids installation-token repository scope.
    q = f"author:{USER} is:pr is:{state} -user:{USER}"
    url = "https://api.github.com/search/issues?" + urllib.parse.urlencode(
        {"q": q, "per_page": 1})
    result = request_json(url)
    if result.get("incomplete_results"):
        raise RuntimeError("GitHub returned an incomplete PR search")
    return result["total_count"]


def fetch_snapshot():
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date()
    start = today - dt.timedelta(days=364)
    month = today.replace(day=1)
    result = request_json("https://api.github.com/graphql", {
        "query": QUERY,
        "variables": {"login": USER, "from": start.isoformat() + "T00:00:00Z",
                      "month": month.isoformat() + "T00:00:00Z",
                      "to": now.isoformat() }
    }, token=os.environ["GITHUB_TOKEN"])
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL query failed: " + str(result["errors"]))
    user = result["data"]["user"]
    if not user:
        raise RuntimeError("GitHub user not found")
    calendar = user["year"]["contributionCalendar"]
    days = [[day["date"], day["contributionCount"], LEVELS[day["contributionLevel"]]]
            for week in calendar["weeks"] for day in week["contributionDays"]]
    return {"days": days, "commits_month": user["month"]["totalCommitContributions"],
            "merged": fetch_pr_count("merged"), "open": fetch_pr_count("open"),
            "as_of": today.isoformat()}


def metrics(snapshot):
    as_of = dt.date.fromisoformat(snapshot["as_of"])
    start = as_of - dt.timedelta(days=364)
    counts = {dt.date.fromisoformat(day): (int(count), int(level))
              for day, count, level in snapshot["days"]}
    dates = [start + dt.timedelta(days=i) for i in range(365)]
    # Do not publish partially retrieved or invalid data.
    missing = [day for day in dates if day not in counts]
    if missing:
        raise ValueError(f"Contribution calendar is missing {len(missing)} dates")
    if any(c < 0 or not 0 <= level <= 4 for c, level in counts.values()):
        raise ValueError("Invalid contribution data")
    total = sum(counts[day][0] for day in dates)
    active = sum(counts[day][0] > 0 for day in dates)
    longest = run = 0
    for day in dates:
        run = run + 1 if counts[day][0] else 0
        longest = max(run, longest)
    # An unfinished zero-contribution day does not break yesterday's streak.
    i = len(dates) - 1
    if counts[dates[i]][0] == 0:
        i -= 1
    current = 0
    while i >= 0 and counts[dates[i]][0] > 0:
        current += 1
        i -= 1
    return as_of, dates, counts, total, active, current, longest


def label(x, y, value, size=15, color="#c4b8bc", weight=400, mono=False):
    font = "Menlo, Consolas, monospace" if mono else "Inter, Arial, sans-serif"
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" '
            f'fill="{color}" font-weight="{weight}">{html.escape(str(value))}</text>')


def render(snapshot):
    as_of, dates, counts, total, active, current, longest = metrics(snapshot)
    merged = int(snapshot["merged"])
    opened = int(snapshot["open"])
    commits = int(snapshot["commits_month"])
    if min(merged, opened, commits) < 0:
        raise ValueError("Negative metric")
    summary = (f"GitHub activity: {total} contributions, {current} day streak, "
               f"{longest} day longest streak, {commits} commits this month, "
               f"{merged} merged and {opened} open upstream PRs")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="433" '
             f'viewBox="0 0 1100 433" role="img" aria-label="{html.escape(summary)}">',
             f'<title>{html.escape(summary)}</title>',
             '<defs><linearGradient id="bg"><stop stop-color="#08090b"/>'
             '<stop offset=".53" stop-color="#170b10"/><stop offset="1" stop-color="#38121b"/>'
             '</linearGradient></defs>',
             '<rect width="1100" height="433" rx="11" fill="url(#bg)"/>',
             '<circle cx="36" cy="27" r="4" fill="#ec3f52"><animate '
             'attributeName="opacity" values="1;.25;1" dur="3s" repeatCount="indefinite"/></circle>',
             label(49, 32, "GITHUB ACTIVITY", 15, "#eda6b0", 600, True),
             label(805, 32, as_of.strftime("UPDATED %d %b %Y").upper(), 12, "#bda3ab", 500, True)]
    cards = [
        (f"{total:,}", "CONTRIBUTIONS / LAST 12 MONTHS", "#a8dba3"),
        (f"{current} days", "CURRENT STREAK", "#a8dba3"),
        (f"{longest} days", "LONGEST STREAK / LAST 12 MONTHS", "#f5eeee"),
        (f"{commits:,}", f"COMMITS / {as_of.strftime('%B').upper()}", "#f5eeee"),
        (f"{merged:,}", "MERGED UPSTREAM PRs / ALL TIME", "#a8dba3"),
        (f"{opened:,}", "OPEN UPSTREAM PRs", "#ee6878"),
    ]
    for index, (value, name, color) in enumerate(cards):
        x, y = 35 + (index % 3) * 346, 48 + (index // 3) * 88
        parts += [f'<rect x="{x}" y="{y}" width="336" height="78" rx="7" '
                  'fill="#1c1015" stroke="#65313c"/>',
                  label(x + 15, y + 44, value, 36, color, 750),
                  label(x + 16, y + 65, name, 10.5, "#c4b8bc", 400, True),
                  f'<circle cx="{x + 315}" cy="{y + 21}" r="3.5" fill="{color}"/>']
    parts += [label(35, 245, "CONTRIBUTION CALENDAR", 12, "#e2a3ae", 600, True),
              label(822, 245, f"{active} ACTIVE DAYS", 12, "#bca3ab", 500, True)]
    first_sunday = dates[0] - dt.timedelta(days=(dates[0].weekday() + 1) % 7)
    cell, step, gx, gy = 13, 18, 79, 275
    month_seen = set()
    for day in dates:
        delta = (day - first_sunday).days
        week, row = divmod(delta, 7)
        x, y = gx + week * step, gy + row * step
        count, level = counts[day]
        if day.day <= 7 and day.month not in month_seen:
            month_seen.add(day.month)
            parts.append(label(x, 266, day.strftime("%b"), 11, "#bca3ab"))
        stroke = ' stroke="#f6eee9" stroke-width=".8"' if day == as_of else ""
        parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" '
                     f'fill="{PALETTE[level]}"{stroke}><title>{day.isoformat()}: '
                     f'{count} contributions</title></rect>')
    for row, day in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        parts.append(label(35, gy + row * step + 10, day, 10, "#bca3ab"))
    parts.append(label(35, 418, "GitHub public activity • streaks from daily contributions", 11, "#a98f99"))
    parts.append(label(860, 418, "Less", 10, "#bca3ab"))
    for i, color in enumerate(PALETTE):
        parts.append(f'<rect x="{890 + i*18}" y="407" width="13" height="13" rx="2" fill="{color}"/>')
    parts.append(label(985, 418, "More", 10, "#bca3ab"))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=pathlib.Path, help="Render a saved public-data snapshot")
    parser.add_argument("--output", type=pathlib.Path, default=OUTPUT)
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_text()) if args.snapshot else fetch_snapshot()
    svg = render(snapshot)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Generated {args.output} from {snapshot['as_of']}")


if __name__ == "__main__":
    main()
