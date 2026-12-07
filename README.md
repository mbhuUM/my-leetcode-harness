# LeetCode Harness

A Claude Code tutor that won't give you answers, plus FSRS spaced repetition (the same algorithm family as Anki's FSRS option). The scheduler is stdlib-only Python; nothing to `pip install`.

## Requirements
- [Claude Code](https://code.claude.com/docs/en/overview) on your PATH (`claude --version` works)
- Python 3.15 via the Windows launcher (`py -3.15 --version` works). The script itself needs 3.11+.

## Daily use
1. Run `lc` (or `claude "/today"` from the repo folder). It shows your streak and queue and starts the timer on the first problem.
2. Solve it on leetcode.com. `/hint` if stuck.
3. `/paste` followed by your code saves it into the attempt file.
4. `/done` grades it and schedules the next review. `/done failed` to give up and see the solution.

Weekly: `/weekly` for a weakness report. AI-round practice: `/sim`. System design mock interview: `/design`.

## Setup: the `lc` shortcut (PowerShell)
Add this to your PowerShell profile (`notepad $PROFILE`), replacing the path with wherever you cloned the repo:

```powershell
function lc { Set-Location "<path-to-repo>"; claude "/today" }
```

## XP and levels
Every `/done` earns XP, recomputed from `log.jsonl` each run (it can't drift or be lost).

| Source | XP |
|---|---|
| Clean solve: Easy / Medium / Hard | 30 / 60 / 120 |
| Hinted solve | half of the above |
| Failed | 10 |
| Critical hit (1 in 5 successful attempts) | base XP doubled |
| New problem | +20 |
| Clean in half the time limit | +15 |
| First attempt of the day | +15 |
| Streak | +2 per day, max +20 |
| Every 7th streak day | +75 |
| Finish every problem in a pattern | +150 |

Level *n* needs `100 * n^1.5` XP to reach *n+1* (100, 283, 520, ... 3162 at level 10). Ranks: Novice 1, Apprentice 3, Journeyman 5, Adept 8, Expert 11, Master 14, Grandmaster 18.

System design sessions (`/design`) earn score-scaled XP: Easy / Medium / Hard prompts give 100 / 150 / 220 at a score of 100, plus +20 per session and +30 for a new prompt. Crits apply at a score of 50+.

Streaks count both LeetCode and design days, and forgive one missed day per week automatically. Failing still earns XP: showing up counts.

## Commands
| Command | What it does |
|---|---|
| `/today` | Streak, today's queue, starts the next problem |
| `/hint` | Next level of the 5-step hint ladder |
| `/paste` | Saves pasted LeetCode code into the attempt file |
| `/done` | Tests, grades, logs, schedules next review |
| `/weekly` | Weakest patterns and recurring mistakes |
| `/sim` | AI-assisted round: find planted bugs in AI-written code |
| `/design` | 45-min mock system design interview, scored 0-100 on 5 dimensions |

## Files
- `CLAUDE.md`: tutor rules and hint ladder
- `.claude/commands/`: the slash commands above
- `schedule.py`: scheduler (`py -3.15 schedule.py today|start|hint|done|abandon|stats|xp|design-next|design-start|design-done|design-abandon`)
- `difficulty.json`: Easy / Medium / Hard per problem (missing entries count as Medium)
- `problems.json`: the NeetCode 150 minus the 7 LeetCode Premium problems (143), in roadmap order. Reorder groups to change focus.
- `designs.json`: 24 system design prompts (Easy / Medium / Hard), practiced in order, then weakest-first redos
- `log.jsonl` / `designs.jsonl`: attempt history, written only by the script
- `designs/<slug>/<date>.md`: your design session write-ups (gitignored)
- `problems/<slug>/<date>.py`: your solutions

## Tuning
Constants in `schedule.py`: time limit (25 min), new problems per day (1), max reviews per day (3), target retention (0.9), and the `XP_*` / `LEVEL_*` values.
