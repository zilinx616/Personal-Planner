#!/usr/bin/env python3
"""Personal planner generator for college students.

Core outputs are calendar-first:
- study/event blocks in one ICS file
- reminders in a separate ICS file
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import re
import textwrap
from pathlib import Path
from typing import Iterable

DATE_PATTERNS = [
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%b %d, %Y",
    "%B %d, %Y",
]

MAJOR_KEYWORDS = {
    "midterm",
    "final",
    "project",
    "paper",
    "presentation",
    "research",
    "exam",
}


@dataclasses.dataclass(slots=True)
class Assignment:
    course: str
    title: str
    due: dt.datetime
    estimated_hours: float
    major: bool


@dataclasses.dataclass(slots=True)
class CalendarEvent:
    title: str
    start: dt.datetime
    end: dt.datetime


@dataclasses.dataclass(slots=True)
class Subtask:
    assignment_title: str
    course: str
    title: str
    start: dt.datetime
    end: dt.datetime
    due: dt.datetime


@dataclasses.dataclass(slots=True)
class Reminder:
    assignment_title: str
    course: str
    remind_at: dt.datetime
    due: dt.datetime


def parse_date(value: str, default_year: int | None = None) -> dt.datetime | None:
    value = value.strip()
    for pattern in DATE_PATTERNS:
        try:
            parsed = dt.datetime.strptime(value, pattern)
            if default_year and "%Y" not in pattern:
                parsed = parsed.replace(year=default_year)
            return parsed
        except ValueError:
            continue
    return None


def estimate_effort_hours(title: str) -> float:
    lowered = title.lower()
    if any(k in lowered for k in ("final", "research paper", "capstone")):
        return 12
    if any(k in lowered for k in ("project", "presentation", "midterm", "exam", "paper")):
        return 8
    if any(k in lowered for k in ("quiz", "worksheet", "discussion", "reading")):
        return 2
    return 4


def parse_syllabus(path: Path, default_course: str, default_year: int | None) -> list[Assignment]:
    """Parse lines like:
    - 2026-09-18 | CS101 | Project Proposal
    - Sep 18, 2026 - Midterm Exam
    - 09/18/2026: Homework 3
    """
    assignments: list[Assignment] = []
    lines = path.read_text().splitlines()

    for raw in lines:
        line = raw.strip(" -\t")
        if not line:
            continue

        match = re.match(r"^(?P<date>[A-Za-z0-9,\/\- ]+)\s*[|:\-]\s*(?P<rest>.+)$", line)
        if not match:
            continue

        parsed_date = parse_date(match.group("date"), default_year)
        if not parsed_date:
            continue

        rest = match.group("rest")
        course = default_course
        title = rest

        if "|" in rest:
            left, right = [part.strip() for part in rest.split("|", maxsplit=1)]
            if left:
                course = left
            if right:
                title = right

        major = any(k in title.lower() for k in MAJOR_KEYWORDS)
        assignments.append(
            Assignment(
                course=course,
                title=title,
                due=parsed_date.replace(hour=23, minute=59),
                estimated_hours=estimate_effort_hours(title),
                major=major,
            )
        )

    assignments.sort(key=lambda a: a.due)
    return assignments


def parse_ics_events(path: Path) -> list[CalendarEvent]:
    """Simple ICS parser for DTSTART/DTEND/SUMMARY inside VEVENT blocks."""
    events: list[CalendarEvent] = []
    lines = path.read_text().splitlines()
    current: dict[str, str] = {}
    in_event = False

    for line in lines:
        line = line.strip()
        if line == "BEGIN:VEVENT":
            current = {}
            in_event = True
            continue
        if line == "END:VEVENT" and in_event:
            start = parse_ics_datetime(current.get("DTSTART", ""))
            end = parse_ics_datetime(current.get("DTEND", ""))
            title = current.get("SUMMARY", "Busy")
            if start and end:
                events.append(CalendarEvent(title=title, start=start, end=end))
            in_event = False
            continue

        if not in_event or ":" not in line:
            continue

        key, value = line.split(":", maxsplit=1)
        key = key.split(";", maxsplit=1)[0]
        current[key] = value

    return events


def parse_ics_datetime(raw: str) -> dt.datetime | None:
    raw = raw.strip()
    if not raw:
        return None
    patterns = ["%Y%m%dT%H%M%S", "%Y%m%dT%H%M", "%Y%m%d"]
    for pattern in patterns:
        try:
            return dt.datetime.strptime(raw.rstrip("Z"), pattern)
        except ValueError:
            continue
    return None


def load_busy_events(csv_path: Path | None, ics_path: Path | None) -> list[CalendarEvent]:
    events: list[CalendarEvent] = []

    if csv_path and csv_path.exists():
        with csv_path.open(newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                start = dt.datetime.fromisoformat(row["start"])
                end = dt.datetime.fromisoformat(row["end"])
                events.append(CalendarEvent(title=row.get("title", "Busy"), start=start, end=end))

    if ics_path and ics_path.exists():
        events.extend(parse_ics_events(ics_path))

    return sorted(events, key=lambda e: e.start)


def overlaps(start: dt.datetime, end: dt.datetime, busy: Iterable[CalendarEvent]) -> bool:
    return any(not (end <= item.start or start >= item.end) for item in busy)


def find_open_slots(
    day: dt.date,
    duration_hours: float,
    busy: list[CalendarEvent],
    work_start: int = 9,
    work_end: int = 22,
) -> tuple[dt.datetime, dt.datetime] | None:
    start = dt.datetime.combine(day, dt.time(hour=work_start))
    latest = dt.datetime.combine(day, dt.time(hour=work_end))
    duration = dt.timedelta(hours=duration_hours)
    cursor = start

    while cursor + duration <= latest:
        candidate_end = cursor + duration
        if not overlaps(cursor, candidate_end, busy):
            return cursor, candidate_end
        cursor += dt.timedelta(minutes=30)

    return None


def build_subtasks(assignment: Assignment) -> list[str]:
    if assignment.major:
        return [
            "Understand rubric and deliverables",
            "Research / gather references",
            "Create outline or solution plan",
            "Draft first version",
            "Revise and polish",
            "Submit and verify upload",
        ]
    return ["Review instructions", "Complete draft", "Final check and submit"]


def generate_plan(assignments: list[Assignment], busy_events: list[CalendarEvent]) -> tuple[list[Subtask], list[Reminder]]:
    subtasks: list[Subtask] = []
    reminders: list[Reminder] = []

    for assignment in assignments:
        steps = build_subtasks(assignment)
        total_hours = max(assignment.estimated_hours, 1)
        step_hours = total_hours / len(steps)

        cursor_day = (assignment.due - dt.timedelta(days=1)).date()
        for step in reversed(steps):
            slot = None
            lookback = 0
            while not slot and lookback < 45:
                day = cursor_day - dt.timedelta(days=lookback)
                slot = find_open_slots(day, step_hours, busy_events)
                lookback += 1
            if not slot:
                fallback_start = assignment.due - dt.timedelta(days=7)
                slot = (fallback_start, fallback_start + dt.timedelta(hours=step_hours))

            start, end = slot
            subtasks.append(
                Subtask(
                    assignment_title=assignment.title,
                    course=assignment.course,
                    title=step,
                    start=start,
                    end=end,
                    due=assignment.due,
                )
            )
            cursor_day = (start - dt.timedelta(days=1)).date()

        lead_days = 7 if assignment.major else 2
        reminders.append(
            Reminder(
                assignment_title=assignment.title,
                course=assignment.course,
                remind_at=assignment.due - dt.timedelta(days=lead_days, hours=assignment.due.hour - 9, minutes=assignment.due.minute),
                due=assignment.due,
            )
        )

    subtasks.sort(key=lambda s: s.start)
    reminders.sort(key=lambda r: r.remind_at)
    return subtasks, reminders


def to_ics_timestamp(value: dt.datetime) -> str:
    return value.strftime("%Y%m%dT%H%M%S")


def export_events_to_ics(path: Path, subtasks: list[Subtask]) -> None:
    blocks = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Personal Planner//EN",
        "X-WR-CALNAME:Personal Planner - Study Events",
    ]

    for uid, task in enumerate(subtasks, start=1):
        blocks.extend(
            [
                "BEGIN:VEVENT",
                f"UID:event-{uid}@personal-planner",
                f"SUMMARY:📚 {task.course} - {task.assignment_title}: {task.title}",
                f"DESCRIPTION:Study event for {task.assignment_title} (due {task.due.strftime('%Y-%m-%d %H:%M')})",
                "CATEGORIES:STUDY_EVENT",
                "STATUS:CONFIRMED",
                f"DTSTART:{to_ics_timestamp(task.start)}",
                f"DTEND:{to_ics_timestamp(task.end)}",
                "END:VEVENT",
            ]
        )

    blocks.append("END:VCALENDAR")
    path.write_text("\n".join(blocks) + "\n")


def export_reminders_to_ics(path: Path, reminders: list[Reminder]) -> None:
    blocks = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Personal Planner//EN",
        "X-WR-CALNAME:Personal Planner - Reminders",
    ]

    for uid, reminder in enumerate(reminders, start=1):
        event_end = reminder.remind_at + dt.timedelta(minutes=15)
        blocks.extend(
            [
                "BEGIN:VEVENT",
                f"UID:reminder-{uid}@personal-planner",
                f"SUMMARY:🔔 Reminder - {reminder.course} {reminder.assignment_title}",
                f"DESCRIPTION:Assignment due {reminder.due.strftime('%Y-%m-%d %H:%M')}",
                "CATEGORIES:ASSIGNMENT_REMINDER",
                "STATUS:CONFIRMED",
                f"DTSTART:{to_ics_timestamp(reminder.remind_at)}",
                f"DTEND:{to_ics_timestamp(event_end)}",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "DESCRIPTION:Assignment reminder",
                "TRIGGER:PT0M",
                "END:VALARM",
                "END:VEVENT",
            ]
        )

    blocks.append("END:VCALENDAR")
    path.write_text("\n".join(blocks) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate semester study events + reminders from syllabus deadlines and current calendar commitments.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """
            Syllabus line formats accepted:
              2026-09-18 | CS101 | Project Proposal
              Sep 18, 2026 - Midterm Exam
              09/18/2026: Homework 3
            """
        ),
    )
    parser.add_argument("--syllabus", required=True, type=Path, help="Path to syllabus text file")
    parser.add_argument("--course", default="General", help="Default course name")
    parser.add_argument("--year", type=int, default=None, help="Default year for date formats without year")
    parser.add_argument("--busy-csv", type=Path, default=None, help="Optional CSV with title,start,end")
    parser.add_argument("--busy-ics", type=Path, default=None, help="Optional ICS to import busy events")
    parser.add_argument("--events-ics-output", type=Path, default=Path("planned_events.ics"))
    parser.add_argument("--reminders-ics-output", type=Path, default=Path("planned_reminders.ics"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    assignments = parse_syllabus(args.syllabus, args.course, args.year)
    if not assignments:
        raise SystemExit("No assignment deadlines found in syllabus. Check formatting and try again.")

    busy_events = load_busy_events(args.busy_csv, args.busy_ics)
    subtasks, reminders = generate_plan(assignments, busy_events)

    export_events_to_ics(args.events_ics_output, subtasks)
    export_reminders_to_ics(args.reminders_ics_output, reminders)

    print(f"Generated {len(subtasks)} study events and {len(reminders)} reminders.")
    print(f"Events calendar: {args.events_ics_output}")
    print(f"Reminders calendar: {args.reminders_ics_output}")


if __name__ == "__main__":
    main()
