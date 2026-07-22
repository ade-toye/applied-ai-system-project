# PawPal+ Project Reflection

## 1. System Design

**a. Initial design**

- Briefly describe your initial UML design.

My first draft had four classes: `Pet`, `Constraint`, `DailyPlanner`, and `AIAssistant`. I knew I needed something to hold pet info, something to hold the owner's time limits, something to build the schedule, and something to talk to Claude.

- What classes did you include, and what responsibilities did you assign to each?

`Pet` holds the animal's info and its list of tasks. `Constraint` holds the owner's available window and any blocked times. `DailyPlanner` does the actual scheduling — sorting, filtering, and placing tasks. `AIAssistant` sends the finished plan to Claude and returns a plain-English explanation.

**b. Design changes**

- Did your design change during implementation?

Yes — I added three classes I hadn't planned for.

- If yes, describe at least one change and why you made it.

I added `Task`, `ScheduledTask`, and `Owner`. At first I thought tasks were just strings on a pet. Once I started writing the scheduler I realized tasks needed their own fields (priority, duration, pinned time, recurrence) and that a placed task on the calendar is different from a raw task — hence `ScheduledTask` with a start and end time. `Owner` came in so the planner could work across all pets at once without looping through them directly.

---

## 2. Scheduling Logic and Tradeoffs

**a. Constraints and priorities**

- What constraints does your scheduler consider?

Time window (when the owner is free), blocked times (meetings, etc.), task duration, and task priority. For pinned tasks it also respects an exact start time.

- How did you decide which constraints mattered most?

Priority came first because the most important pet care should happen even if the day runs short. Time window came second because there's no point scheduling something outside hours the owner is awake. Pinned times are treated as hard locks — they go in before anything else.

**b. Tradeoffs**

- Describe one tradeoff your scheduler makes.

The conflict check only compares each task to the one directly after it (adjacent pairs), not every possible combination.

- Why is that tradeoff reasonable for this scenario?

Because the list is already sorted by start time before the check runs. If task A ends after task B starts, that's the only pair that can overlap at that spot — no task further down the list creates a hidden conflict that A and B don't already show. Checking adjacent pairs after sorting is O(n) and correct. A daily pet care plan has few enough tasks that this is more than fast enough.

---

## 3. AI Collaboration

**a. How you used AI**

- How did you use AI tools during this project?

I used the AI assistant across all four phases: talking through the class design before writing code, getting starter implementations of methods like `sort_by_time` and `_detect_conflicts`, fixing bugs in the greedy slot-filling loop, and drafting the Streamlit UI layout.

- What kinds of prompts were most helpful?

Specific prompts worked much better than vague ones. "Write `sort_by_time` so unpinned tasks always fall to the end" gave me usable code in one shot. "Help me with sorting" gave me something I had to rewrite. Asking the AI to explain *why* it chose an approach was also useful — it helped me decide whether to keep the suggestion or change it.

**b. Judgment and verification**

- Describe one moment where you did not accept an AI suggestion as-is.

When I asked for `complete_task()`, the AI first suggested it should search through all of the owner's pets to find and mark the task complete on its own. I rejected that. It made the method do two jobs — searching and completing — and it broke the clear rule that a task belongs to a specific pet. I kept the version that requires the caller to pass in the pet directly, which is simpler and matches how the rest of the code works.

- How did you evaluate or verify what the AI suggested?

I read the suggested code against the class diagram to check whether the method was doing only one job. Then I ran the test suite — if a test failed after accepting a suggestion, that was a signal to revert and think again.

**c. Separate sessions by phase**

Using a different session for each phase (design, implementation, testing, UI, docs) kept things clean because each session had a focused goal. I wasn't carrying half-finished implementation questions into a session meant for writing tests. It also forced me to summarize what I had before starting the next phase, which caught gaps I would have missed otherwise.

**d. Being the "lead architect"**

The main lesson was that the AI writes fast but doesn't know your goal unless you tell it precisely. It will give you *a* solution — but whether that solution fits *your* design is your call. I had to stay in charge of what each class was responsible for and push back when a suggestion added complexity I didn't need. The AI is a fast builder; you have to be the one deciding what to build.

---

## 4. Testing and Verification

**a. What you tested**

- What behaviors did you test?

Task completion state, task list growth after adding a task, chronological ordering of the generated schedule, daily recurrence creating a next-day task, and conflict warnings firing when two tasks share a pinned start time.

- Why were these tests important?

These are the three core behaviors the scheduler promises: sort correctly, repeat recurring tasks, and catch overlaps. If any of them broke silently the whole plan output would be wrong and the owner would miss pet care tasks.

**b. Confidence**

- How confident are you that your scheduler works correctly?

3 out of 5. The happy paths and the three main behaviors are covered and passing. I'm less confident about edge cases: a pinned task placed outside the constraint window, a recurring task whose `frequency` is `None`, and anything involving the AI layer (the `explain_plan` and `suggest_tasks` methods have no tests at all).

- What edge cases would you test next?

A task pinned past the window end time, completing a task that has `recurring=True` but `frequency=None`, and a day where every slot is blocked so no tasks can be placed.

---

## 5. Reflection

**a. What went well**

Writing the core scheduling loop (`generate_plan`) was smoother than expected because I had the class design settled first. Having clear method signatures meant I could implement and test each piece separately without the whole thing breaking.

**b. What you would improve**

I would add a proper UI for marking tasks complete and watching the next occurrence appear — right now recurrence is in the backend but there's no button in the Streamlit app to trigger it. I'd also add `blocked_times` to the UI so the owner can actually enter meetings or appointments.

**c. Key takeaway**

Design first, then build. Every time I wrote code before deciding what a class was responsible for, I had to go back and clean it up. The AI made the writing fast, but the design decisions — which class owns what, what each method returns — those had to come from me.
