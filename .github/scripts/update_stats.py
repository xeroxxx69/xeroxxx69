#!/usr/bin/env python3
"""Fetch real GitHub telemetry via GraphQL and render cyberpunk SOC HUD SVGs."""

from __future__ import annotations

import html
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

GRAPHQL_URL = "https://api.github.com/graphql"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers {
      totalCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

CYBER_PALETTE = ["#00F5A0", "#00C8FF", "#A855F7", "#FF3B5C", "#F59E0B", "#38BDF8"]


def fetch_github_data(username: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "xerox-soc-telemetry",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")
    return data["data"]["user"]


def compute_streaks(days: list[dict]) -> tuple[int, int, int]:
    """Return (current_streak, longest_streak, active_days) from sorted contribution days."""
    if not days:
        return 0, 0, 0

    longest = 0
    running = 0
    active_days = 0
    for day in days:
        if day["contributionCount"] > 0:
            active_days += 1
            running += 1
            if running > longest:
                longest = running
        else:
            running = 0

    # Current streak: allow today (last item) to be 0 if yesterday had activity
    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        current += 1
        idx -= 1

    return current, longest, active_days


def render_stats_hud(metrics: dict, updated_at: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 580 275" width="100%" role="img" aria-label="GitHub Telemetry HUD">
  <defs>
    <linearGradient id="sBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#090E1A"/>
      <stop offset="100%" stop-color="#05070D"/>
    </linearGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, Menlo, monospace; }}
      .sans {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; }}
    </style>
  </defs>

  <rect x="2" y="2" width="576" height="271" rx="12" fill="url(#sBg)" stroke="#00F5A0" stroke-opacity="0.45" stroke-width="1.3"/>
  <rect x="2" y="2" width="576" height="4" rx="2" fill="#00F5A0"/>

  <!-- Header -->
  <circle cx="24" cy="28" r="4.5" fill="#00F5A0">
    <animate attributeName="opacity" values="1;0.3;1" dur="2s" repeatCount="indefinite"/>
  </circle>
  <text x="38" y="32" class="mono" font-size="13" font-weight="700" fill="#00F5A0" letter-spacing="1.2">GITHUB TELEMETRY // SOC-METRICS</text>
  <text x="556" y="32" text-anchor="end" class="mono" font-size="10" fill="#64748B">LIVE API</text>
  <line x1="18" y1="46" x2="562" y2="46" stroke="#1E293B" stroke-width="1"/>

  <!-- Metric Boxes Row 1 -->
  <g transform="translate(20, 60)">
    <rect width="170" height="72" rx="8" fill="#0B1322" stroke="#00F5A0" stroke-opacity="0.28"/>
    <text x="14" y="24" class="mono" font-size="10" fill="#94A3B8">PUBLIC REPOS</text>
    <text x="14" y="56" class="mono" font-size="28" font-weight="800" fill="#00F5A0">{metrics['repos']}</text>
    <text x="156" y="56" text-anchor="end" class="mono" font-size="10" fill="#64748B">ACTIVE</text>
  </g>

  <g transform="translate(205, 60)">
    <rect width="170" height="72" rx="8" fill="#0B1322" stroke="#00C8FF" stroke-opacity="0.28"/>
    <text x="14" y="24" class="mono" font-size="10" fill="#94A3B8">CONTRIBUTIONS (1Y)</text>
    <text x="14" y="56" class="mono" font-size="28" font-weight="800" fill="#00C8FF">{metrics['contributions']}</text>
    <text x="156" y="56" text-anchor="end" class="mono" font-size="10" fill="#64748B">{metrics['active_days']} DAYS</text>
  </g>

  <g transform="translate(390, 60)">
    <rect width="170" height="72" rx="8" fill="#0B1322" stroke="#A855F7" stroke-opacity="0.28"/>
    <text x="14" y="24" class="mono" font-size="10" fill="#94A3B8">STARS EARNED</text>
    <text x="14" y="56" class="mono" font-size="28" font-weight="800" fill="#A855F7">{metrics['stars']}</text>
    <text x="156" y="56" text-anchor="end" class="mono" font-size="10" fill="#64748B">{metrics['forks']} FORKS</text>
  </g>

  <!-- Metric Boxes Row 2 -->
  <g transform="translate(20, 146)">
    <rect width="170" height="72" rx="8" fill="#0B1322" stroke="#00C8FF" stroke-opacity="0.28"/>
    <text x="14" y="24" class="mono" font-size="10" fill="#94A3B8">COMMITS (1Y)</text>
    <text x="14" y="56" class="mono" font-size="28" font-weight="800" fill="#E6EDF3">{metrics['commits']}</text>
    <text x="156" y="56" text-anchor="end" class="mono" font-size="10" fill="#00F5A0">VERIFIED</text>
  </g>

  <g transform="translate(205, 146)">
    <rect width="170" height="72" rx="8" fill="#0B1322" stroke="#00F5A0" stroke-opacity="0.28"/>
    <text x="14" y="24" class="mono" font-size="10" fill="#94A3B8">CURRENT STREAK</text>
    <text x="14" y="56" class="mono" font-size="28" font-weight="800" fill="#00F5A0">{metrics['current_streak']}d</text>
    <text x="156" y="56" text-anchor="end" class="mono" font-size="10" fill="#64748B">MAX {metrics['longest_streak']}d</text>
  </g>

  <g transform="translate(390, 146)">
    <rect width="170" height="72" rx="8" fill="#0B1322" stroke="#FF3B5C" stroke-opacity="0.28"/>
    <text x="14" y="24" class="mono" font-size="10" fill="#94A3B8">FOLLOWERS</text>
    <text x="14" y="56" class="mono" font-size="28" font-weight="800" fill="#E6EDF3">{metrics['followers']}</text>
    <text x="156" y="56" text-anchor="end" class="mono" font-size="10" fill="#64748B">ISSUES {metrics['issues']}</text>
  </g>

  <!-- Footer -->
  <line x1="18" y1="234" x2="562" y2="234" stroke="#1E293B" stroke-width="1"/>
  <text x="20" y="254" class="mono" font-size="10" fill="#64748B">SOURCE: GITHUB GRAPHQL API (@{html.escape(metrics['username'])})</text>
  <text x="560" y="254" text-anchor="end" class="mono" font-size="10" fill="#00C8FF">SYNC: {html.escape(updated_at)}</text>
</svg>
"""


def render_languages_hud(lang_items: list[tuple[str, float, str]], updated_at: str) -> str:
    # Top 6 languages
    top = lang_items[:6]
    bars = []
    stacked_segments = []
    bar_x = 20.0
    total_bar_w = 540.0

    for idx, (name, pct, _) in enumerate(top):
        color = CYBER_PALETTE[idx % len(CYBER_PALETTE)]
        seg_w = max(4.0, (pct / 100.0) * total_bar_w)
        if idx == len(top) - 1:
            seg_w = max(4.0, (20.0 + total_bar_w) - bar_x)
        stacked_segments.append(
            f'<rect x="{bar_x:.1f}" y="62" width="{seg_w:.1f}" height="10" rx="2" fill="{color}"/>'
        )
        bar_x += seg_w

        y = 94 + idx * 24
        fill_w = max(8.0, (pct / 100.0) * 280.0)
        bars.append(f"""  <g transform="translate(20, {y})">
    <circle cx="6" cy="8" r="4" fill="{color}"/>
    <text x="18" y="12" class="mono" font-size="12" fill="#E6EDF3">{html.escape(name)}</text>
    <rect x="170" y="3" width="280" height="10" rx="5" fill="#111A2E"/>
    <rect x="170" y="3" width="{fill_w:.1f}" height="10" rx="5" fill="{color}">
      <animate attributeName="width" from="0" to="{fill_w:.1f}" dur="1.1s" fill="freeze"/>
    </rect>
    <text x="540" y="12" text-anchor="end" class="mono" font-size="11.5" font-weight="700" fill="{color}">{pct:.1f}%</text>
  </g>""")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 580 275" width="100%" role="img" aria-label="Top Languages Telemetry">
  <defs>
    <linearGradient id="lBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#090E1A"/>
      <stop offset="100%" stop-color="#05070D"/>
    </linearGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, Menlo, monospace; }}
    </style>
  </defs>

  <rect x="2" y="2" width="576" height="271" rx="12" fill="url(#lBg)" stroke="#00C8FF" stroke-opacity="0.45" stroke-width="1.3"/>
  <rect x="2" y="2" width="576" height="4" rx="2" fill="#00C8FF"/>

  <circle cx="24" cy="28" r="4.5" fill="#00C8FF">
    <animate attributeName="opacity" values="0.3;1;0.3" dur="2.2s" repeatCount="indefinite"/>
  </circle>
  <text x="38" y="32" class="mono" font-size="13" font-weight="700" fill="#00C8FF" letter-spacing="1.2">LANGUAGE FINGERPRINT // CODEBASE</text>
  <text x="556" y="32" text-anchor="end" class="mono" font-size="10" fill="#64748B">BYTE SHARE</text>
  <line x1="18" y1="46" x2="562" y2="46" stroke="#1E293B" stroke-width="1"/>

  <!-- Combined Distribution Bar -->
  {"".join(stacked_segments)}

  <!-- Language Rows -->
  {chr(10).join(bars)}

  <line x1="18" y1="238" x2="562" y2="238" stroke="#1E293B" stroke-width="1"/>
  <text x="20" y="256" class="mono" font-size="10" fill="#64748B">AGGREGATED ACROSS PUBLIC NON-FORK REPOSITORIES</text>
  <text x="560" y="256" text-anchor="end" class="mono" font-size="10" fill="#00F5A0">SYNC: {html.escape(updated_at)}</text>
</svg>
"""


def render_activity_hud(weeks: list[dict], total_contributions: int, updated_at: str) -> str:
    weekly_totals = []
    week_labels = []
    for w in weeks:
        days = w.get("contributionDays", [])
        total = sum(d["contributionCount"] for d in days)
        weekly_totals.append(total)
        week_labels.append(days[0]["date"] if days else "")

    if not weekly_totals:
        weekly_totals = [0] * 52

    max_val = max(max(weekly_totals), 1)
    chart_x0, chart_x1 = 68.0, 1156.0
    chart_y0, chart_y1 = 62.0, 190.0
    n = len(weekly_totals)
    step_x = (chart_x1 - chart_x0) / max(n - 1, 1)

    pts = []
    dots = []
    peak_idx = max(range(n), key=lambda i: weekly_totals[i])

    for i, val in enumerate(weekly_totals):
        x = chart_x0 + i * step_x
        y = chart_y1 - (val / max_val) * (chart_y1 - chart_y0)
        pts.append((x, y, val))

    line_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
    area_d = f"M {chart_x0:.1f},{chart_y1:.1f} L " + " L ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts) + f" L {chart_x1:.1f},{chart_y1:.1f} Z"

    for i, (x, y, val) in enumerate(pts):
        if val > 0:
            r = 4.2 if i == peak_idx else 2.8
            color = "#A855F7" if i == peak_idx else "#00F5A0"
            dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}"/>')

    px, py, pval = pts[peak_idx]
    peak_date = week_labels[peak_idx] if peak_idx < len(week_labels) else ""

    # Month labels along bottom (roughly every ~4.3 weeks)
    month_texts = []
    seen_months = set()
    for i, lbl in enumerate(week_labels):
        if len(lbl) >= 7:
            ym = lbl[:7]
            if ym not in seen_months and i % 4 == 0:
                seen_months.add(ym)
                x = chart_x0 + i * step_x
                month_name = datetime.strptime(ym, "%Y-%m").strftime("%b")
                month_texts.append(f'<text x="{x:.1f}" y="210" text-anchor="middle" class="mono" font-size="10" fill="#64748B">{month_name}</text>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 245" width="100%" role="img" aria-label="GitHub 52-Week Contribution Activity Graph">
  <defs>
    <linearGradient id="aBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#090E1A"/>
      <stop offset="100%" stop-color="#05070D"/>
    </linearGradient>
    <linearGradient id="areaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#00F5A0" stop-opacity="0.42"/>
      <stop offset="65%" stop-color="#00C8FF" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#05070D" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="lineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#00F5A0"/>
      <stop offset="50%" stop-color="#00C8FF"/>
      <stop offset="100%" stop-color="#A855F7"/>
    </linearGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, Menlo, monospace; }}
    </style>
  </defs>

  <rect x="2" y="2" width="1196" height="241" rx="12" fill="url(#aBg)" stroke="#A855F7" stroke-opacity="0.42" stroke-width="1.3"/>
  <rect x="2" y="2" width="1196" height="4" rx="2" fill="url(#lineGrad)"/>

  <circle cx="24" cy="28" r="4.5" fill="#00F5A0">
    <animate attributeName="opacity" values="1;0.3;1" dur="2s" repeatCount="indefinite"/>
  </circle>
  <text x="38" y="32" class="mono" font-size="13" font-weight="700" fill="#E6EDF3" letter-spacing="1.2">
    CONTRIBUTION TELEMETRY // <tspan fill="#00F5A0">{total_contributions} CONTRIBUTIONS (52 WEEKS)</tspan>
  </text>
  <text x="1174" y="32" text-anchor="end" class="mono" font-size="10.5" fill="#A855F7">
    PEAK WEEK: {pval} ({html.escape(peak_date)})
  </text>

  <!-- Horizontal Gridlines -->
  <line x1="68" y1="62" x2="1156" y2="62" stroke="#1E293B" stroke-dasharray="4 4"/>
  <line x1="68" y1="105" x2="1156" y2="105" stroke="#1E293B" stroke-dasharray="4 4"/>
  <line x1="68" y1="148" x2="1156" y2="148" stroke="#1E293B" stroke-dasharray="4 4"/>
  <line x1="68" y1="190" x2="1156" y2="190" stroke="#334155"/>

  <text x="56" y="66" text-anchor="end" class="mono" font-size="10" fill="#64748B">{max_val}</text>
  <text x="56" y="109" text-anchor="end" class="mono" font-size="10" fill="#64748B">{round(max_val * 0.66)}</text>
  <text x="56" y="152" text-anchor="end" class="mono" font-size="10" fill="#64748B">{round(max_val * 0.33)}</text>
  <text x="56" y="194" text-anchor="end" class="mono" font-size="10" fill="#64748B">0</text>

  <!-- Area & Line -->
  <path d="{area_d}" fill="url(#areaGrad)"/>
  <path d="{line_d}" fill="none" stroke="url(#lineGrad)" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>

  <!-- Data Nodes -->
  {"".join(dots)}

  <!-- Peak Marker Pulse -->
  <circle cx="{px:.1f}" cy="{py:.1f}" r="8" fill="none" stroke="#A855F7" stroke-width="1.5">
    <animate attributeName="r" values="5;13;5" dur="2.2s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0.9;0;0.9" dur="2.2s" repeatCount="indefinite"/>
  </circle>

  <!-- Vertical Scan Sweep -->
  <line x1="68" y1="58" x2="68" y2="192" stroke="#00C8FF" stroke-opacity="0.35" stroke-width="1.5">
    <animate attributeName="x1" from="68" to="1156" dur="7s" repeatCount="indefinite"/>
    <animate attributeName="x2" from="68" to="1156" dur="7s" repeatCount="indefinite"/>
  </line>

  <!-- Month Axis -->
  {"".join(month_texts)}

  <text x="1174" y="232" text-anchor="end" class="mono" font-size="9.5" fill="#64748B">SYNC: {html.escape(updated_at)}</text>
</svg>
"""


def main() -> None:
    username = os.environ.get("GITHUB_USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "xeroxxx69"
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise SystemExit("GITHUB_TOKEN is required")

    user = fetch_github_data(username, token)
    repos = user["repositories"]["nodes"]

    stars = sum(r["stargazerCount"] for r in repos)
    forks = sum(r["forkCount"] for r in repos)

    lang_bytes: dict[str, tuple[int, str]] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            color = edge["node"]["color"] or "#00F5A0"
            size = edge["size"]
            prev_size, prev_color = lang_bytes.get(name, (0, color))
            lang_bytes[name] = (prev_size + size, prev_color)

    total_bytes = sum(v[0] for v in lang_bytes.values()) or 1
    lang_items = sorted(
        [(name, (size / total_bytes) * 100.0, color) for name, (size, color) in lang_bytes.items()],
        key=lambda x: x[1],
        reverse=True,
    )

    contrib = user["contributionsCollection"]
    cal = contrib["contributionCalendar"]
    weeks = cal["weeks"]
    all_days = [d for w in weeks for d in w["contributionDays"]]
    all_days.sort(key=lambda d: d["date"])
    current_streak, longest_streak, active_days = compute_streaks(all_days)

    metrics = {
        "username": username,
        "repos": user["repositories"]["totalCount"],
        "stars": stars,
        "forks": forks,
        "followers": user["followers"]["totalCount"],
        "contributions": cal["totalContributions"],
        "commits": contrib["totalCommitContributions"],
        "issues": contrib["totalIssueContributions"],
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "active_days": active_days,
    }

    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    assets_dir = Path("assets")
    assets_dir.mkdir(parents=True, exist_ok=True)

    (assets_dir / "stats-hud.svg").write_text(render_stats_hud(metrics, updated_at), encoding="utf-8")
    (assets_dir / "languages-hud.svg").write_text(render_languages_hud(lang_items, updated_at), encoding="utf-8")
    (assets_dir / "activity-hud.svg").write_text(render_activity_hud(weeks, cal["totalContributions"], updated_at), encoding="utf-8")
    print(f"Updated SOC HUD SVGs for {username}: {metrics}")


if __name__ == "__main__":
    main()
