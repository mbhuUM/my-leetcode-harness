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
  xp                            level, XP bar, recent XP gains
  design-next                   pick the next system design prompt
  design-start <slug>           begin a 45-min design session
  design-done <score 0-100> [--note "..."]
  design-abandon                drop the design session

XP is recomputed from log.jsonl every run, so it can't drift or be lost.
"""

from __future__ import annotations

import argparse
import json
import math
import random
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
DIFFICULTY_JSON = ROOT / "difficulty.json"
DESIGNS_JSON = ROOT / "designs.json"
DESIGN_LOG = ROOT / "designs.jsonl"
DESIGN_SESSION = ROOT / ".design_session.json"
DESIGN_TIME_MIN = 45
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
def load_difficulty() -> dict[str, str]:
    if DIFFICULTY_JSON.exists():
        return json.loads(DIFFICULTY_JSON.read_text(encoding="utf-8"))
    return {}


def difficulty_of(slug: str) -> str:
    """Easy / Medium / Hard. Problems missing from difficulty.json count as Medium."""
    return load_difficulty().get(slug, "Medium")


def load_problems() -> list[dict]:
    data = json.loads(PROBLEMS_JSON.read_text(encoding="utf-8"))
    diff = load_difficulty()
    out = []
    for pattern, slugs in data.items():
        for slug in slugs:
            out.append({"slug": slug, "pattern": pattern,
                        "difficulty": diff.get(slug, "Medium")})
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
    """Consecutive active days. Today not done yet doesn't break it, and one
    missed day per ISO week is forgiven automatically (streak freeze)."""
    days = {date.fromisoformat(r["date"]) for r in log if date.fromisoformat(r["date"]) <= today}
    if not days:
        return 0
    frozen_weeks: set[tuple[int, int]] = set()
    cur, n = today, 0
    while cur >= min(days):
        if cur in days:
            n += 1
        elif cur == today:
            pass
        else:
            week = cur.isocalendar()[:2]
            prev = cur - timedelta(days=1)
            if week not in frozen_weeks and prev in days:
                frozen_weeks.add(week)
            else:
                break
        cur -= timedelta(days=1)
    return n


# ---------------------------------------------------------------- XP
# Base XP for a clean solve by difficulty; hinted earns half, failed a flat amount.
XP_DIFFICULTY = {"Easy": 30, "Medium": 60, "Hard": 120}
XP_HINTED_FRACTION = 0.5
XP_FAILED = 10              # failing still pays: showing up counts
XP_NEW_PROBLEM = 20         # first time seeing a problem
XP_SPEED = 15               # clean in <= half the time limit
XP_FIRST_OF_DAY = 15        # first attempt of the day
XP_STREAK_PER_DAY = 2       # +2 per streak day, capped
XP_STREAK_CAP = 20
XP_PATTERN_DONE = 150       # every problem in a pattern solved at least once
XP_STREAK_WEEK = 75         # every 7th streak day
CRIT_CHANCE = 0.2           # 1 in 5 successful attempts doubles base XP
LEVEL_BASE = 100            # XP needed for level 1 -> 2
LEVEL_EXP = 1.5             # each level needs LEVEL_BASE * level^1.5


def xp_to_next(level: int) -> int:
    return round(LEVEL_BASE * level ** LEVEL_EXP)


def level_for(total: int) -> tuple[int, int, int]:
    """(level, xp into current level, xp needed for next level)"""
    level = 1
    while total >= xp_to_next(level):
        total -= xp_to_next(level)
        level += 1
    return level, total, xp_to_next(level)


RANKS = [(1, "Novice"), (3, "Apprentice"), (5, "Journeyman"), (8, "Adept"),
         (11, "Expert"), (14, "Master"), (18, "Grandmaster")]


def rank(level: int) -> str:
    return [name for lv, name in RANKS if level >= lv][-1]


def bar(cur: int, need: int, width: int = 20) -> str:
    filled = int(width * cur / need)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def compute_xp(log: list[dict], problems: list[dict]) -> list[dict]:
    """Replay the log in order; return one dict per row with its XP breakdown."""
    by_pattern: dict[str, set[str]] = {}
    for p in problems:
        by_pattern.setdefault(p["pattern"], set()).add(p["slug"])
    solved: set[str] = set()
    done_patterns: set[str] = set()
    seen_days: set[str] = set()
    streak_awarded: set[int] = set()
    out = []
    for i, r in enumerate(log):
        parts: list[tuple[str, int]] = []
        diff = r.get("difficulty") or difficulty_of(r["slug"])
        if r["verdict"] == "failed":
            base = XP_FAILED
        elif r["verdict"] == "hinted":
            base = round(XP_DIFFICULTY[diff] * XP_HINTED_FRACTION)
        else:
            base = XP_DIFFICULTY[diff]
        crit = (r["verdict"] != "failed"
                and random.Random(f"{r['date']}|{r['slug']}|{i}").random() < CRIT_CHANCE)
        parts.append((f"{r['verdict']} {diff}", base))
        if crit:
            parts.append(("CRIT x2", base))
        if r.get("first"):
            parts.append(("new problem", XP_NEW_PROBLEM))
        if r["verdict"] == "clean" and r["minutes"] <= TIME_LIMIT_MIN * EASY_FRACTION:
            parts.append(("speed", XP_SPEED))
        if r["date"] not in seen_days:
            seen_days.add(r["date"])
            parts.append(("first of day", XP_FIRST_OF_DAY))
            s_now = streak(log[: i + 1], date.fromisoformat(r["date"]))
            if s_now > 1:
                parts.append((f"{s_now}-day streak", min(s_now * XP_STREAK_PER_DAY, XP_STREAK_CAP)))
            if s_now % 7 == 0 and s_now not in streak_awarded:
                streak_awarded.add(s_now)
                parts.append((f"{s_now}-day streak milestone", XP_STREAK_WEEK))
        if r["verdict"] != "failed":
            solved.add(r["slug"])
            pat = r["pattern"]
            if (pat in by_pattern and pat not in done_patterns
                    and by_pattern[pat] <= solved):
                done_patterns.add(pat)
                parts.append((f"{pat} complete", XP_PATTERN_DONE))
        out.append({"row": r, "parts": parts, "xp": sum(x for _, x in parts), "crit": crit})
    return out


def xp_line(total: int) -> str:
    lv, cur, need = level_for(total)
    return f"Level {lv} {rank(lv)}  {bar(cur, need)} {cur}/{need} XP  (total {total})"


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

    activity = log + load_design_log()
    s = streak(activity, today)
    print(f"Streak: {s} day{'s' if s != 1 else ''}"
          f"{'  (do one today to keep it)' if s and today.isoformat() not in {r['date'] for r in activity} else ''}")
    print(xp_line(total_xp()))
    print(f"Solved total: {len(cards)} / {len(problems)}   Due later: {len(due) - len(reviews)} hidden")

    sess = load_session()
    if sess:
        mins = (datetime.now() - datetime.fromisoformat(sess["started"])).total_seconds() / 60
        print(f"\nIN PROGRESS: {sess['slug']}  ({mins:.0f} min elapsed, {sess['hints']} hints)")
    dsess = load_design_session()
    if dsess:
        mins = (datetime.now() - datetime.fromisoformat(dsess["started"])).total_seconds() / 60
        print(f"\nDESIGN IN PROGRESS: {dsess['slug']}  ({mins:.0f} of {DESIGN_TIME_MIN} min)")

    print("\nQueue:")
    i = 0
    for c in reviews:
        i += 1
        print(f"  {i}. [review] {c.slug}  ({difficulty_of(c.slug)}, {pattern_of(c.slug, problems)})  {url(c.slug)}")
    for p in new:
        i += 1
        print(f"  {i}. [new]    {p['slug']}  ({p['difficulty']}, {p['pattern']})  {url(p['slug'])}")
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
        f'"""{slug}\n{url(slug)}\nPattern: {pattern_of(slug, problems)}   Difficulty: {difficulty_of(slug)}\n'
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
        "difficulty": difficulty_of(sess["slug"]),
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
    gains = compute_xp(log, load_problems())
    design_total = sum(e["xp"] for e in compute_design_xp(load_design_log()))
    before = design_total + sum(e["xp"] for e in gains[:-1])
    last = gains[-1]
    after = before + last["xp"]
    names = {AGAIN: "Again", HARD: "Hard", GOOD: "Good", EASY: "Easy"}
    print(f"Logged {sess['slug']}: {verdict} (review rating: {names[grade]})  "
          f"({row['minutes']} min, {row['hints']} hints)")
    print(f"Next review: {card.due.isoformat()} (in {(card.due - date.today()).days} days)")
    detail = ", ".join(f"{name} +{x}" for name, x in last["parts"])
    print(f"{'CRITICAL! ' if last['crit'] else ''}+{last['xp']} XP  ({detail})")
    lv_before, lv_after = level_for(before)[0], level_for(after)[0]
    if lv_after > lv_before:
        print(f"*** LEVEL UP: {lv_before} -> {lv_after} ({rank(lv_after)}) ***")
    print(xp_line(after))
    n = streak(log + load_design_log(), date.today())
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


def cmd_xp(_: argparse.Namespace) -> None:
    log = load_log()
    gains = compute_xp(log, load_problems()) + compute_design_xp(load_design_log())
    gains.sort(key=lambda e: e["row"]["date"])
    total = sum(e["xp"] for e in gains)
    print(xp_line(total))
    lv = level_for(total)[0]
    nxt = [(l, n) for l, n in RANKS if l > lv]
    if nxt:
        print(f"Next rank: {nxt[0][1]} at level {nxt[0][0]}")
    week = [e for e in gains
            if (date.today() - date.fromisoformat(e["row"]["date"])).days < 7]
    print(f"XP last 7 days: {sum(e['xp'] for e in week)}")
    if gains:
        print("\nRecent:")
        for e in gains[-5:]:
            r = e["row"]
            tag = "design " if r.get("kind") == "design" else ""
            print(f"  {r['date']} {tag}{r['slug']}: +{e['xp']}{'  CRIT' if e['crit'] else ''}")


# ---------------------------------------------------------------- system design
XP_DESIGN = {"Easy": 100, "Medium": 150, "Hard": 220}  # at a score of 100
XP_DESIGN_SHOWED_UP = 20    # flat, for finishing a session at any score
XP_DESIGN_NEW = 30          # first time on this prompt


def load_designs() -> dict[str, dict]:
    return json.loads(DESIGNS_JSON.read_text(encoding="utf-8"))


def load_design_log() -> list[dict]:
    if not DESIGN_LOG.exists():
        return []
    return [json.loads(l) for l in DESIGN_LOG.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_design_session() -> dict | None:
    if DESIGN_SESSION.exists():
        return json.loads(DESIGN_SESSION.read_text(encoding="utf-8"))
    return None


def compute_design_xp(dlog: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out = []
    for i, r in enumerate(dlog):
        parts: list[tuple[str, int]] = []
        base = round(XP_DESIGN[r["difficulty"]] * r["score"] / 100)
        parts.append((f"design {r['difficulty']} score {r['score']}", base))
        crit = r["score"] >= 50 and random.Random(f"d|{r['date']}|{r['slug']}|{i}").random() < CRIT_CHANCE
        if crit:
            parts.append(("CRIT x2", base))
        parts.append(("session", XP_DESIGN_SHOWED_UP))
        if r["slug"] not in seen:
            seen.add(r["slug"])
            parts.append(("new prompt", XP_DESIGN_NEW))
        out.append({"row": r, "parts": parts, "xp": sum(x for _, x in parts), "crit": crit})
    return out


def total_xp() -> int:
    return (sum(e["xp"] for e in compute_xp(load_log(), load_problems()))
            + sum(e["xp"] for e in compute_design_xp(load_design_log())))


def cmd_design_next(_: argparse.Namespace) -> None:
    designs = load_designs()
    dlog = load_design_log()
    best: dict[str, int] = {}
    last: dict[str, date] = {}
    for r in dlog:
        best[r["slug"]] = max(best.get(r["slug"], 0), r["score"])
        last[r["slug"]] = date.fromisoformat(r["date"])
    print(f"Design prompts practiced: {len(best)} / {len(designs)}")
    fresh = [s for s in designs if s not in best]
    if fresh:
        slug = fresh[0]
        why = "new prompt"
    else:
        # redo the weakest prompt not practiced in the last 14 days
        old = [s for s in designs if (date.today() - last[s]).days >= 14] or list(designs)
        slug = min(old, key=lambda s: (best[s], last[s]))
        why = f"redo: best score {best[slug]}, last {last[slug].isoformat()}"
    d = designs[slug]
    print(f"Next: {slug}  ({d['difficulty']})  {d['title']}  [{why}]")


def cmd_design_start(a: argparse.Namespace) -> None:
    if load_design_session():
        sys.exit("A design session is already in progress. Run design-done or design-abandon first.")
    designs = load_designs()
    if a.slug not in designs:
        sys.exit(f"Unknown prompt '{a.slug}'. Add it to designs.json first.")
    DESIGN_SESSION.write_text(json.dumps({
        "slug": a.slug,
        "started": datetime.now().isoformat(timespec="seconds"),
    }), encoding="utf-8")
    d = designs[a.slug]
    print(f"Started design: {d['title']} ({d['difficulty']}). Timer: {DESIGN_TIME_MIN} min.")


def cmd_design_done(a: argparse.Namespace) -> None:
    sess = load_design_session()
    if not sess:
        sys.exit("No design session in progress.")
    if not 0 <= a.score <= 100:
        sys.exit("Score must be 0-100.")
    d = load_designs()[sess["slug"]]
    minutes = (datetime.now() - datetime.fromisoformat(sess["started"])).total_seconds() / 60
    before = total_xp()
    row = {"date": date.today().isoformat(), "kind": "design", "slug": sess["slug"],
           "difficulty": d["difficulty"], "score": a.score,
           "minutes": round(minutes, 1), "note": a.note or ""}
    with DESIGN_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    DESIGN_SESSION.unlink()
    last = compute_design_xp(load_design_log())[-1]
    after = before + last["xp"]
    print(f"Logged design {sess['slug']}: score {a.score}/100  ({row['minutes']} min)")
    detail = ", ".join(f"{name} +{x}" for name, x in last["parts"])
    print(f"{'CRITICAL! ' if last['crit'] else ''}+{last['xp']} XP  ({detail})")
    lv_before, lv_after = level_for(before)[0], level_for(after)[0]
    if lv_after > lv_before:
        print(f"*** LEVEL UP: {lv_before} -> {lv_after} ({rank(lv_after)}) ***")
    print(xp_line(after))
    n = streak(load_log() + load_design_log(), date.today())
    print(f"Streak: {n} day{'s' if n != 1 else ''}")


def cmd_design_abandon(_: argparse.Namespace) -> None:
    sess = load_design_session()
    if not sess:
        sys.exit("No design session in progress.")
    DESIGN_SESSION.unlink()
    print(f"Abandoned design {sess['slug']} (not logged).")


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
    sub.add_parser("xp").set_defaults(fn=cmd_xp)
    sub.add_parser("design-next").set_defaults(fn=cmd_design_next)
    ds = sub.add_parser("design-start"); ds.add_argument("slug"); ds.set_defaults(fn=cmd_design_start)
    dd = sub.add_parser("design-done")
    dd.add_argument("score", type=int)
    dd.add_argument("--note", default="")
    dd.set_defaults(fn=cmd_design_done)
    sub.add_parser("design-abandon").set_defaults(fn=cmd_design_abandon)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
