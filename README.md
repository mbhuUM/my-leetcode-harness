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

Weekly: `/weekly` for a weakness report. AI-round practice: `/sim`.

## Setup: the `lc` shortcut (PowerShell)
Add this to your PowerShell profile (`notepad $PROFILE`), replacing the path with wherever you cloned the repo:

```powershell
function lc { Set-Location "<path-to-repo>"; claude "/today" }
```

## Commands
| Command | What it does |
|---|---|
| `/today` | Streak, today's queue, starts the next problem |
| `/hint` | Next level of the 5-step hint ladder |
| `/paste` | Saves pasted LeetCode code into the attempt file |
| `/done` | Tests, grades, logs, schedules next review |
| `/weekly` | Weakest patterns and recurring mistakes |
| `/sim` | AI-assisted round: find planted bugs in AI-written code |

## Files
- `CLAUDE.md`: tutor rules and hint ladder
- `.claude/commands/`: the slash commands above
- `schedule.py`: scheduler (`py -3.15 schedule.py today|start|hint|done|abandon|stats`)
- `problems.json`: the NeetCode 150 minus the 7 LeetCode Premium problems (143), in roadmap order. Reorder groups to change focus.
- `log.jsonl`: attempt history, written only by the script
- `problems/<slug>/<date>.py`: your solutions

## Tuning
Constants at the top of `schedule.py`: time limit (25 min), new problems per day (1), max reviews per day (3), target retention (0.9).
