---
description: Show streak and today's queue, then start the first problem
---
1. Run `py -3.15 schedule.py today` and show the output as-is (streak, level and XP bar, queue).
2. If an attempt is IN PROGRESS, resume it: show the problem, minutes elapsed, hints used. Stop here.
3. If the queue is empty, say the day is complete in one line. Stop.
4. Otherwise run `py -3.15 schedule.py start <first slug in queue>`.
5. Show: the problem link, the file to write in, and "Timer: 25 min. Type /hint if stuck, /done when finished."
6. Do not describe the problem's approach. If it is a review, do not open older files in its folder.
