# Personal Planner for College Students

This project generates a semester/quarter study plan from a syllabus and your existing calendar commitments, with a **calendar-first workflow** focused on separating **events** and **reminders**.

## What it does

- **Upload syllabus deadlines** via a plain text file.
- **Auto-split every assignment into subtasks** distributed through the semester.
- **Reminder timing auto-calculation**:
  - major assignments (projects/exams/finals/papers): reminder 7 days before due date
  - standard assignments: reminder 2 days before due date
- **Busy-day aware scheduling**: avoids occupied periods from your current calendar data.
- **Calendar integration (main output)**:
  - import busy commitments from `.ics` or CSV
  - export **study events** to one `.ics`
  - export **assignment reminders** to a separate `.ics`

## Quick start

```bash
python3 personal_planner.py \
  --syllabus sample_syllabus.txt \
  --busy-csv sample_busy.csv \
  --events-ics-output planned_events.ics \
  --reminders-ics-output planned_reminders.ics
```

Then import both ICS files into Apple/Google/Outlook calendars.

## Syllabus input format

One assignment deadline per line, accepted formats:

```text
2026-09-18 | CS101 | Project Proposal
Sep 18, 2026 - Midterm Exam
09/18/2026: Homework 3
```

If course is omitted, `--course` value is used.

## Busy calendar import

### CSV format

Headers: `title,start,end` with ISO timestamps:

```text
title,start,end
Class Block,2026-09-09T10:00:00,2026-09-09T12:00:00
```

### ICS format

Use `--busy-ics your_calendar_export.ics`.

## Outputs

- `planned_events.ics`: study blocks and planned work sessions (`CATEGORIES:STUDY_EVENT`).
- `planned_reminders.ics`: assignment reminder entries (`CATEGORIES:ASSIGNMENT_REMINDER`) with display alarms.

## Notes

- Planner searches for open windows between **9:00 AM and 10:00 PM** by default.
- Subtasks are prioritized backwards from each deadline so major work starts early.
