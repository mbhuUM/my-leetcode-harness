"""LeetCode harness scheduler.

Stdlib only (no pip install). Written for Python 3.15; works on 3.11+.

State lives in two files:
  log.jsonl       one line per finished attempt (source of truth, never edited)
  .session.json   the attempt in progress, if any

Scheduling uses FSRS-4.5 (the algorithm behind Anki's FSRS option) with its
default weights. Card state is rebuilt by replaying log.jsonl on every run,
so there is no separate state file to get out of sync.

Commands:
  today                         streak + today's queue
  start <slug>                  begin an attempt (starts the timer)
  hint                          record one hint on the current attempt
  done <clean|hinted|failed> [--note "..."]
  abandon                       drop the current attempt without logging
  stats                         per-pattern weakness report
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

# ---------------------------------------------------------------- config
TIME_LIMIT_MIN = 25          # timer for one attempt
NEW_PER_DAY = 1              # new problems added to the queue each day
MAX_REVIEWS_PER_DAY = 3      # cap so the queue never looks overwhelming
DESIRED_RETENTION = 0.9      # FSRS target recall probability
EASY_FRACTION = 0.5          # clean in <= 50% of the limit counts as Easy

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "log.jsonl"
SESSION = ROOT / ".session.json"
PROBLEMS_JSON = ROOT / "problems.json"
PROBLEMS_DIR = ROOT / "problems"

# ---------------------------------------------------------------- FSRS-4.5
W = [0.4872, 1.4003, 3.7145, 13.8206, 5.1618, 1.2298, 0.8975, 0.031,
     1.6474, 0.1367, 1.0461, 2.1072, 0.0793, 0.3246, 1.587, 0.2272, 2.8755]
DECAY = -0.5
FACTOR = 19 / 81             # makes R = 0.9 when t == S
AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4


def _clamp_d(d: float) -> float:
    return min(max(d, 1.0), 10.0)


def retrievability(elapsed_days: float, stability: float) -> float:
    return (1 + FACTOR * elapsed_days / stability) ** DECAY


def interval_days(stability: float) -> int:
    raw = stability / FACTOR * (DESIRED_RETENTION ** (1 / DECAY) - 1)
    return max(1, round(raw))


def _init_difficulty(g: int) -> float:
    return _clamp_d(W[4] - (g - 3) * W[5])


@dataclass
class Card:
    slug: str
    stability: float = 0.0
    difficulty: float = 0.0
    last_review: date | None = None
    due: date | None = None
    reps: int = 0

    def review(self, g: int, on: date) -> None:
        if self.reps == 0:
            self.stability = W[g - 1]
            self.difficulty = _init_difficulty(g)
        else:
            elapsed = max((on - self.last_review).days, 0)
            r = retrievability(elapsed, self.stability)
            d, s = self.difficulty, self.stability
            if g == AGAIN:
                new_s = (W[11] * d ** -W[12] * ((s + 1) ** W[13] - 1)
                         * math.exp(W[14] * (1 - r)))
                self.stability = min(new_s, s)
            else:
                hard = W[15] if g == HARD else 1.0
                easy = W[16] if g == EASY else 1.0
                self.stability = s * (1 + math.exp(W[8]) * (11 - d)
                                      * s ** -W[9]
                                      * (math.exp(W[10] * (1 - r)) - 1)
                                      * hard * easy)
            d2 = d - W[6] * (g - 3)
            self.difficulty = _clamp_d(W[7] * _init_difficulty(3) + (1 - W[7]) * d2)
        self.reps += 1
        self.last_review = on
        # A failed problem always comes back tomorrow.
        days = 1 if g == AGAIN else interval_days(self.stability)
        self.due = on + timedelta(days=days)


# ---------------------------------------------------------------- data
def load_problems() -> list[dict]:
    data = json.loads(PROBLEMS_JSON.read_text(encoding="utf-8"))
    out = []
    for pattern, slugs in data.items():
        for slug in slugs:
            out.append({"slug": slug, "pattern": pattern})
    return out


def pattern_of(slug: str, problems: list[dict]) -> str:
    for p in problems:
        if p["slug"] == slug:
            return p["pattern"]
    return "Custom"


def load_log() -> list[dict]:
    if not LOG.exists():
        return []
    rows = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def build_cards(log: list[dict]) -> dict[str, Card]:
    cards: dict[str, Card] = {}
    for row in sorted(log, key=lambda r: r["date"]):
        on = date.fromisoformat(row["date"])
        card = cards.setdefault(row["slug"], Card(row["slug"]))
        # Only the first attempt per problem per day affects scheduling.
        if card.last_review == on:
            continue
        card.review(row["grade"], on)
    return cards


def streak(log: list[dict], today: date) -> int:
    days = {date.fromisoformat(r["date"]) for r in log}
    cur = today if today in days else today - timedelta(days=1)
    n = 0
    while cur in days:
        n += 1
        cur -= timedelta(days=1)
    return n


def load_session() -> dict | None:
    if SESSION.exists():
        return json.loads(SESSION.read_text(encoding="utf-8"))
    return None


def url(slug: str) -> str:
    return f"https://leetcode.com/problems/{slug}/"


# ---------------------------------------------------------------- commands
def cmd_today(_: argparse.Namespace) -> None:
    today = date.today()
    log = load_log()
    cards = build_cards(log)
    problems = load_problems()

    done_today = {r["slug"] for r in log if r["date"] == today.isoformat()}
    due = [c for c in cards.values()
           if c.due and c.due <= today and c.slug not in done_today]
    due.sort(key=lambda c: retrievability((today - c.last_review).days, c.stability))
    reviews = due[:MAX_REVIEWS_PER_DAY]

    new_done_today = sum(1 for r in log
                         if r["date"] == today.isoformat() and r.get("first"))
    new = [p for p in problems if p["slug"] not in cards][:max(NEW_PER_DAY - new_done_today, 0)]

    s = streak(log, today)
    print(f"Streak: {s} day{'s' if s != 1 else ''}"
          f"{'  (do one today to keep it)' if s and today.isoformat() not in {r['date'] for r in log} else ''}")
    print(f"Solved total: {len(cards)} / {len(problems)}   Due later: {len(due) - len(reviews)} hidden")

    sess = load_session()
    if sess:
        mins = (datetime.now() - datetime.fromisoformat(sess["started"])).total_seconds() / 60
        print(f"\nIN PROGRESS: {sess['slug']}  ({mins:.0f} min elapsed, {sess['hints']} hints)")

    print("\nQueue:")
    i = 0
    for c in reviews:
        i += 1
        print(f"  {i}. [review] {c.slug}  ({pattern_of(c.slug, problems)})  {url(c.slug)}")
    for p in new:
        i += 1
        print(f"  {i}. [new]    {p['slug']}  ({p['pattern']})  {url(p['slug'])}")
    if i == 0:
        print("  Nothing due. Day complete.")


def cmd_start(a: argparse.Namespace) -> None:
    if load_session():
        sys.exit("An attempt is already in progress. Run `done` or `abandon` first.")
    slug = a.slug.strip().lower()
    problems = load_problems()
    cards = build_cards(load_log())
    folder = PROBLEMS_DIR / slug
    folder.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    path = folder / f"{today}.py"
    n = 2
    while path.exists():
        path = folder / f"{today}_{n}.py"
        n += 1
    path.write_text(
        f'"""{slug}\n{url(slug)}\nPattern: {pattern_of(slug, problems)}\n'
        f'Started: {datetime.now():%Y-%m-%d %H:%M}   Limit: {TIME_LIMIT_MIN} min\n"""\n\n',
        encoding="utf-8")
    SESSION.write_text(json.dumps({
        "slug": slug,
        "started": datetime.now().isoformat(timespec="seconds"),
        "hints": 0,
        "file": str(path.relative_to(ROOT)),
        "first": slug not in cards,
    }), encoding="utf-8")
    print(f"Started {slug}. Timer running ({TIME_LIMIT_MIN} min).")
    print(f"Write your solution in: {path.relative_to(ROOT)}")
    print(url(slug))


def cmd_hint(_: argparse.Namespace) -> None:
    sess = load_session()
    if not sess:
        sys.exit("No attempt in progress.")
    sess["hints"] += 1
    SESSION.write_text(json.dumps(sess), encoding="utf-8")
    print(f"Hint {sess['hints']} recorded for {sess['slug']}.")


def cmd_done(a: argparse.Namespace) -> None:
    sess = load_session()
    if not sess:
        sys.exit("No attempt in progress.")
    minutes = (datetime.now() - datetime.fromisoformat(sess["started"])).total_seconds() / 60
    verdict = a.verdict
    if verdict == "clean" and sess["hints"] > 0:
        verdict = "hinted"   # hints used means it was not clean
    if verdict == "failed":
        grade = AGAIN
    elif verdict == "hinted":
        grade = HARD
    elif minutes <= TIME_LIMIT_MIN * EASY_FRACTION:
        grade = EASY
    else:
        grade = GOOD
    if verdict == "clean" and minutes > TIME_LIMIT_MIN:
        grade = HARD         # correct but over time

    row = {
        "date": date.today().isoformat(),
        "slug": sess["slug"],
        "pattern": pattern_of(sess["slug"], load_problems()),
        "verdict": verdict,
        "grade": grade,
        "minutes": round(minutes, 1),
        "hints": sess["hints"],
        "first": sess["first"],
        "file": sess["file"],
        "note": a.note or "",
    }
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    SESSION.unlink()

    log = load_log()
    card = build_cards(log)[sess["slug"]]
    names = {AGAIN: "Again", HARD: "Hard", GOOD: "Good", EASY: "Easy"}
    print(f"Logged {sess['slug']}: {verdict} -> {names[grade]}  "
          f"({row['minutes']} min, {row['hints']} hints)")
    print(f"Next review: {card.due.isoformat()} (in {(card.due - date.today()).days} days)")
    n = streak(log, date.today())
    print(f"Streak: {n} day{'s' if n != 1 else ''}")


def cmd_abandon(_: argparse.Namespace) -> None:
    sess = load_session()
    if not sess:
        sys.exit("No attempt in progress.")
    SESSION.unlink()
    print(f"Abandoned {sess['slug']} (not logged). The solution file was kept.")


def cmd_stats(_: argparse.Namespace) -> None:
    log = load_log()
    problems = load_problems()
    today = date.today()
    if not log:
        print("No attempts yet.")
        return
    week = [r for r in log if (today - date.fromisoformat(r["date"])).days < 7]
    print(f"Last 7 days: {len(week)} attempts on {len({r['date'] for r in week})} days")
    n = streak(log, today)
    print(f"Streak: {n} day{'s' if n != 1 else ''}\n")

    total_per_pattern: dict[str, int] = {}
    for p in problems:
        total_per_pattern[p["pattern"]] = total_per_pattern.get(p["pattern"], 0) + 1

    by: dict[str, list[dict]] = {}
    for r in log:
        by.setdefault(r["pattern"], []).append(r)
    rows = []
    for pat, rs in by.items():
        clean = sum(r["verdict"] == "clean" for r in rs) / len(rs)
        rows.append((clean, pat, rs))
    rows.sort()   # weakest first
    print(f"{'Pattern':<22}{'Seen':>9}{'Tries':>7}{'Clean':>7}{'Hints':>7}{'Min':>6}")
    for clean, pat, rs in rows:
        seen = len({r['slug'] for r in rs})
        hints = sum(r["hints"] for r in rs) / len(rs)
        mins = sum(r["minutes"] for r in rs) / len(rs)
        print(f"{pat:<22}{seen:>4}/{total_per_pattern.get(pat, 0):<4}{len(rs):>7}"
              f"{clean:>6.0%}{hints:>7.1f}{mins:>6.0f}")
    notes = [r for r in log if r["note"] and r["verdict"] != "clean"][-10:]
    if notes:
        print("\nRecent mistakes:")
        for r in notes:
            print(f"  {r['date']} {r['slug']}: {r['note']}")


def main() -> None:
    ap = argparse.ArgumentParser(description="LeetCode harness scheduler")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("today").set_defaults(fn=cmd_today)
    s = sub.add_parser("start"); s.add_argument("slug"); s.set_defaults(fn=cmd_start)
    sub.add_parser("hint").set_defaults(fn=cmd_hint)
    d = sub.add_parser("done")
    d.add_argument("verdict", choices=["clean", "hinted", "failed"])
    d.add_argument("--note", default="")
    d.set_defaults(fn=cmd_done)
    sub.add_parser("abandon").set_defaults(fn=cmd_abandon)
    sub.add_parser("stats").set_defaults(fn=cmd_stats)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
