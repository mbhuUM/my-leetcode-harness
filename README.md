# LeetCode Harness

Claude Code tutor that won't give answers, plus FSRS spaced repetition (the same algorithm family as Anki's FSRS option). Stdlib-only Python, nothing to install.

## Daily use
1. Type `lc` in PowerShell.
2. Solve it on leetcode.com (or in the file it creates). `/hint` if stuck.
3. `/paste` then paste your code to save it into the attempt file.
4. `/done` when finished. `/done failed` to give up and see the solution.

Weekly: `/weekly`. AI-round practice: `/sim`.

## One-time setup: the `lc` command
Run `notepad $PROFILE` in PowerShell, add this line, save, and open a new terminal:

```powershell
function lc { Set-Location "$HOME\OneDrive\Desktop\Code\Out of School Projects\Leetcode-Harness"; claude "/today" }
```

## Files
- `CLAUDE.md` — tutor rules and hint ladder
- `.claude/commands/` — `/today`, `/hint`, `/done`, `/weekly`, `/sim`
- `schedule.py` — scheduler (`py -3.15 schedule.py today|start|hint|done|abandon|stats`)
- `problems.json` — problem order by pattern (reorder to change focus)
- `log.jsonl` — attempt history, written only by the script
- `problems/<slug>/<date>.py` — your solutions

## Tuning
Constants at the top of `schedule.py`: time limit (25 min), new problems per day (1), max reviews per day (3), target retention (0.9).
