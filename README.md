# PawPal+ (Module 2 Project)

You are building **PawPal+**, a Streamlit app that helps a pet owner plan care tasks for their pet.

## Scenario

A busy pet owner needs help staying consistent with pet care. They want an assistant that can:

- Track pet care tasks (walks, feeding, meds, enrichment, grooming, etc.)
- Consider constraints (time available, priority, owner preferences)
- Produce a daily plan and explain why it chose that plan

Your job is to design the system first (UML), then implement the logic in Python, then connect it to the Streamlit UI.

## What you will build

Your final app should:

- Let a user enter basic owner + pet info
- Let a user add/edit tasks (duration + priority at minimum)
- Generate a daily schedule/plan based on constraints and priorities
- Display the plan clearly (and ideally explain the reasoning)
- Include tests for the most important scheduling behaviors

## ✨ Features

### Scheduling algorithms

- **Priority-based scheduling** — unpinned tasks are greedily inserted into the schedule from highest to lowest priority (`HIGH → MEDIUM → LOW`), so the most important care always lands first when slots are limited.
- **Pinned-time locking** — tasks with a `pinned_start_time` are placed at their exact requested slot before unpinned tasks are considered, then those fixed slots become occupied intervals that the greedy pass navigates around.
- **Chronological sort (`sort_by_time`)** — returns any task list ordered by `pinned_start_time` ascending; tasks with no pin are sorted to the end using a `float("inf")` sentinel so they never displace time-locked tasks.
- **Time-window filtering (`filter_by_time`)** — walks the task list in priority order and keeps only as many tasks as fit within the available minutes, ensuring the schedule never overflows the owner's day.
- **Conflict detection (`_detect_conflicts`)** — after the plan is built, groups scheduled tasks by pet and checks adjacent pairs for time overlap in O(n); issues a `UserWarning` per conflict instead of raising an exception so the rest of the plan still displays.
- **Daily/weekly recurrence** — completing a recurring task automatically calls `Task.next_occurrence()` to clone it with `completed=False` and a new `due_date` (+1 day for `daily`, +7 days for `weekly`), then adds the copy back to the pet's task list so it appears in tomorrow's plan.
- **Blocked-time constraints** — `Constraint.blocked_times` accepts a list of `(start, end)` tuples representing windows the owner is unavailable; these are merged with pinned-task intervals before the greedy pass begins.
- **Cross-pet filtering (`filter_tasks`)** — returns tasks filtered by completion status, pet name, or both combined (AND logic), enabling views like "all of Max's incomplete tasks."

## Getting started

### Setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Suggested workflow

1. Read the scenario carefully and identify requirements and edge cases.
2. Draft a UML diagram (classes, attributes, methods, relationships).
3. Convert UML into Python class stubs (no logic yet).
4. Implement scheduling logic in small increments.
5. Add tests to verify key behaviors.
6. Connect your logic to the Streamlit UI in `app.py`.
7. Refine UML so it matches what you actually built.

## 🖥️ Sample Output

Paste a sample of your app's CLI or Streamlit output here so a reader can see what a generated plan looks like:

```
# e.g.:
# Daily plan for Biscuit (Golden Retriever):
#   08:00 — Morning walk (30 min) [priority: high]
#   09:00 — Feeding (10 min) [priority: high]
#   ...
```

## 🧪 Testing PawPal+

### How to run

```bash
python3 -m pytest tests/test_pawpal.py -v
```

### What the tests cover

| Test | Area | Description |
|------|------|-------------|
| `test_mark_complete_changes_task_status` | Task state | Marking a task complete flips `completed` to `True` |
| `test_add_task_increases_pet_task_count` | Pet model | `add_task()` appends to the pet's task list |
| `test_generate_plan_returns_tasks_in_chronological_order` | Sorting | `generate_plan()` returns scheduled tasks sorted by ascending start time, regardless of input order or priority |
| `test_complete_daily_task_queues_next_occurrence` | Recurrence | Completing a `daily` recurring task on a given date automatically adds a new task with `due_date` set to the following day |
| `test_detect_conflicts_warns_on_same_start_time` | Conflict detection | Two tasks pinned to the same start time for the same pet trigger a `UserWarning` containing `"conflict"` |

### Successful test run output

```
============================= test session starts ==============================
platform darwin -- Python 3.12.5, pytest-9.1.1, pluggy-1.6.0 -- /Library/Frameworks/Python.framework/Versions/3.12/bin/python3
cachedir: .pytest_cache
rootdir: /Users/toye/Desktop/Codepath/ai110-module2show-pawpal-starter
plugins: anyio-4.14.0
collecting ... collected 5 items

tests/test_pawpal.py::test_mark_complete_changes_task_status PASSED      [ 20%]
tests/test_pawpal.py::test_add_task_increases_pet_task_count PASSED      [ 40%]
tests/test_pawpal.py::test_generate_plan_returns_tasks_in_chronological_order PASSED [ 60%]
tests/test_pawpal.py::test_complete_daily_task_queues_next_occurrence PASSED [ 80%]
tests/test_pawpal.py::test_detect_conflicts_warns_on_same_start_time PASSED [100%]

============================== 5 passed in 0.51s ==============================
```

### Confidence Level

**3 / 5 stars**

The five tests cover the three most critical behaviors — chronological ordering, daily recurrence, and conflict detection — and all pass cleanly. Confidence is kept at 3 because several edge cases are untested: a pinned task scheduled outside the constraint window, a recurring task whose `frequency` is `None`, tasks that overflow the available time window, and anything touching the AI assistant layer (`explain_plan`, `suggest_tasks`). The core scheduling logic is solid; the boundary conditions and AI integration paths still need coverage before this could be rated higher.

## 📐 Smarter Scheduling

| Feature | Method(s) | Notes |
|---------|-----------|-------|
| Sort by time | `DailyPlanner.sort_by_time()` | Sorts tasks by `pinned_start_time` ascending; unpinned tasks fall to the end via a `float("inf")` sentinel key |
| Sort by priority | `DailyPlanner.sort_by_priority()` | Orders tasks HIGH → MEDIUM → LOW so the most important care happens first when filling free slots |
| Filter by pet or status | `DailyPlanner.filter_tasks()` | Returns tasks matching an optional pet name, completion status, or both combined (AND logic) |
| Conflict detection | `DailyPlanner._detect_conflicts()` | Groups scheduled tasks by pet and checks adjacent pairs for time overlap in O(n); issues a `UserWarning` instead of crashing so the rest of the plan still displays |
| Recurring task scheduling | `Task.next_occurrence()` + `DailyPlanner.complete_task()` | When a recurring task is marked complete, `complete_task()` calls `next_occurrence()` to clone the task with `completed=False` and a new `due_date` — +1 day for daily, +7 days for weekly — and adds it back to the pet's task list automatically |

## 📸 Demo Walkthrough

### Streamlit UI (`app.py`)

The web app is divided into three sections that a user works through top to bottom:

**1. Owner & Pet Info**
Enter the owner's name, then add a pet with species, breed, and age. Clicking "Save owner & pet" stores everything in session state. Multiple pets can be added by saving again with a different pet name.

**2. Add a Task**
Fill in task name, category, duration, and priority. Two optional toggles unlock extra fields:
- **Recurring?** — reveals a frequency selector (`daily` / `weekly`). Completing the task later automatically queues the next occurrence.
- **Pin to exact time?** — reveals a time picker that locks the task to that slot regardless of priority.

The task list below the form re-sorts live based on a radio button: "Priority (high → low)" or "Pinned time (earliest first)." Each row shows a colored priority dot (🔴 high / 🟡 medium / 🟢 low) for quick scanning.

**3. Generate Schedule**
Set the available window (from / until). Clicking "Generate schedule" runs `DailyPlanner.generate_plan()`. The UI then:
- Shows any `UserWarning` messages (conflicts, skipped tasks) as yellow `st.warning` banners.
- Displays three `st.metric` chips — tasks scheduled, total time, and date.
- Shows a green `st.success` banner confirming the plan was built.
- Renders the full schedule as an `st.table` with columns for time range, task, pet, category, duration, priority, and a 📌 pin indicator.

An "Explain this plan with AI" button passes the schedule to `AIAssistant.explain_plan()` and renders Claude's friendly explanation below the table.

---

### Example workflow

1. Enter owner name **"Toye"** and pet name **"Bugsy"** (dog, Mixed, age 3) → click **Save owner & pet**.
2. Add task **"Morning Walk"** — 30 min, high, pinned to 08:00, recurring daily → **Add task**.
3. Add task **"Feeding"** — 10 min, high, not pinned, recurring daily → **Add task**.
4. Add task **"Grooming"** — 20 min, low, not pinned → **Add task**.
5. Set window **07:00 – 20:00** → click **Generate schedule**.
6. The table shows Morning Walk locked at 08:00, Feeding placed immediately after at 08:30 (highest unpinned priority), Grooming at 08:40.
7. Click **Explain this plan with AI** to get a warm plain-English summary from Claude.

---

### Key scheduler behaviors shown in the UI

| Behavior | Where you see it |
|---|---|
| Priority ordering | Unpinned tasks always fill in HIGH → MEDIUM → LOW order in the schedule table |
| Pinned-time locking | 📌 marker in the table; task appears at exactly the requested time |
| Chronological output | Schedule table rows are always sorted by start time, not input order |
| Conflict warning | A yellow `st.warning` banner appears if two tasks overlap for the same pet |
| Skipped task warning | A yellow `st.warning` banner appears if a task couldn't fit in the window |
| Recurrence | Completing a daily task adds a new copy with tomorrow's `due_date` to the pet's list |

---

### Sample CLI output (`python3 main.py`)

```
========================================
        Welcome to PawPal Planner!
========================================

Follow the prompts to build your pet care
schedule. Press Ctrl+C at any time to quit.

=== Step 1: Owner ===
Your name: Toye

=== Step 2: Your Pets ===
How many pets do you have? 1

-- Pet 1 --
  Name                                    : Bugsy
  Species (e.g. dog, cat, parrot)         : dog
  Breed                                   : Mixed
  Age (years)                             : 3

  How many tasks does Bugsy have?
  Number of tasks                         : 3

  -- Task 1 --
    Task name                              : Morning Walk
    Category (e.g. feeding, exercise)      : exercise
    Duration (minutes)                     : 30
    Priority                               [low / medium / high]: high
    Pin to a specific start time?          [y / n]: y
    Start time                             (HH:MM, e.g. 17:00): 08:00
    Is this a recurring task?              [y / n]: y
    Frequency                              [daily / weekly]: daily

  -- Task 2 --
    Task name                              : Feeding
    Category (e.g. feeding, exercise)      : feeding
    Duration (minutes)                     : 10
    Priority                               [low / medium / high]: high
    Pin to a specific start time?          [y / n]: n
    Is this a recurring task?              [y / n]: y
    Frequency                              [daily / weekly]: daily

  -- Task 3 --
    Task name                              : Grooming
    Category (e.g. feeding, exercise)      : grooming
    Duration (minutes)                     : 20
    Priority                               [low / medium / high]: low
    Pin to a specific start time?          [y / n]: n
    Is this a recurring task?              [y / n]: n

=== Step 3: Schedule Window ===
Window start time (HH:MM, e.g. 17:00): 07:00
Window end time   (HH:MM, e.g. 17:00): 20:00

=== Step 4: Date ===
Schedule date (YYYY-MM-DD) [press Enter for today, 2026-06-25]:

========================================
            Generating Plan...
========================================

Daily plan for Toye — 2026-06-25:
  08:00 — Morning Walk (30 min) [high]
  08:30 — Feeding (10 min) [high]
  08:40 — Grooming (20 min) [low]
```

