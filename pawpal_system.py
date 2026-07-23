from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple
from google import genai
import json
import logging
import os
import re
import warnings

logger = logging.getLogger("pawpal")
if not logger.handlers:
    logger.setLevel(logging.INFO)
    _file_handler = logging.FileHandler("pawpal.log")
    _file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(_file_handler)


class Priority(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class Task:
    name: str
    category: str
    duration_minutes: int
    priority: Priority
    recurring: bool = False
    frequency: Optional[str] = None  # "daily" or "weekly" — only set when recurring=True
    completed: bool = False
    pinned_start_time: Optional[str] = None  # "HH:MM" — locks this task to an exact start time
    due_date: Optional[str] = None  # "YYYY-MM-DD" — set automatically on recurring task completion

    def mark_complete(self) -> None:
        """Mark this task as done."""
        self.completed = True

    def mark_incomplete(self) -> None:
        """Reset this task to not done."""
        self.completed = False

    def next_occurrence(self, from_date: str) -> "Task":
        """Return a fresh, incomplete copy of this task scheduled for its next occurrence.

        Calculates the next due date by adding 1 day (daily) or 7 days (weekly)
        to from_date using timedelta. All other fields are preserved unchanged.

        Args:
            from_date: The current plan date in "YYYY-MM-DD" format.

        Returns:
            A new Task with completed=False and due_date set to the next occurrence date.
        """
        current = datetime.strptime(from_date, "%Y-%m-%d").date()
        if self.frequency == "daily":
            next_date = current + timedelta(days=1)
        elif self.frequency == "weekly":
            next_date = current + timedelta(weeks=1)
        else:
            next_date = current
        return replace(self, completed=False, due_date=next_date.strftime("%Y-%m-%d"))


@dataclass
class ScheduledTask:
    task: Task
    start_time: str  # "HH:MM"
    end_time: str    # "HH:MM"
    pet_name: str = ""

    def get_summary(self) -> str:
        """Return a single-line human-readable description of this scheduled task."""
        return (
            f"{self.start_time} — {self.task.name} "
            f"({self.task.duration_minutes} min) "
            f"[{self.task.priority.value}]"
        )


@dataclass
class Pet:
    name: str
    species: str
    breed: str
    age: int
    tasks: List[Task] = field(default_factory=list)

    def add_task(self, task: Task) -> None:
        """Append a task to this pet's task list."""
        self.tasks.append(task)

    def remove_task(self, task_name: str) -> None:
        """Remove the task with the given name from this pet's task list."""
        self.tasks = [t for t in self.tasks if t.name != task_name]

    def get_tasks_by_priority(self) -> List[Task]:
        """Return this pet's tasks sorted from highest to lowest priority."""
        order = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
        return sorted(self.tasks, key=lambda t: order[t.priority])


@dataclass
class Owner:
    name: str
    pets: List[Pet] = field(default_factory=list)

    def add_pet(self, pet: Pet) -> None:
        """Add a pet to this owner's pet list."""
        self.pets.append(pet)

    def remove_pet(self, pet_name: str) -> None:
        """Remove the pet with the given name from this owner's pet list."""
        self.pets = [p for p in self.pets if p.name != pet_name]

    def get_pet(self, pet_name: str) -> Optional[Pet]:
        """Return the pet with the given name, or None if not found."""
        for pet in self.pets:
            if pet.name == pet_name:
                return pet
        return None

    def get_all_tasks(self) -> List[Tuple[Pet, Task]]:
        """Return every (pet, task) pair across all of this owner's pets."""
        return [(pet, task) for pet in self.pets for task in pet.tasks]


@dataclass
class Constraint:
    start_time: str  # "HH:MM"
    end_time: str    # "HH:MM"
    # Each tuple is a (start, end) blocked window e.g. ("12:00", "13:00")
    blocked_times: List[Tuple[str, str]] = field(default_factory=list)

    @staticmethod
    def _to_minutes(time_str: str) -> int:
        h, m = map(int, time_str.split(":"))
        return h * 60 + m

    def compute_available_minutes(self) -> int:
        """Return total free minutes in the window after subtracting blocked periods."""
        total = self._to_minutes(self.end_time) - self._to_minutes(self.start_time)
        for block_start, block_end in self.blocked_times:
            total -= self._to_minutes(block_end) - self._to_minutes(block_start)
        return max(0, total)

    def is_time_available(self, start: str, duration: int) -> bool:
        """Return True if the given start time + duration fits inside the window with no conflicts."""
        start_min = self._to_minutes(start)
        end_min = start_min + duration
        if start_min < self._to_minutes(self.start_time):
            return False
        if end_min > self._to_minutes(self.end_time):
            return False
        for block_start, block_end in self.blocked_times:
            bs = self._to_minutes(block_start)
            be = self._to_minutes(block_end)
            if start_min < be and end_min > bs:
                return False
        return True


@dataclass
class DailyPlanner:
    date: str
    owner: Owner          # reference to owner gives access to all pets for a unified daily plan
    constraints: Constraint
    scheduled_tasks: List[ScheduledTask] = field(default_factory=list)

    @staticmethod
    def _to_minutes(time_str: str) -> int:
        h, m = map(int, time_str.split(":"))
        return h * 60 + m

    @staticmethod
    def _to_time_str(minutes: int) -> str:
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    def _find_next_free_slot(
        self, from_minute: int, duration: int, occupied: List[Tuple[int, int]], window_end: int
    ) -> Optional[int]:
        """Return the earliest free start minute at or after from_minute that fits duration, or None."""
        cursor = from_minute
        changed = True
        while changed:
            changed = False
            for start, end in occupied:
                if cursor < end and cursor + duration > start:
                    cursor = end
                    changed = True
        return cursor if cursor + duration <= window_end else None

    def sort_by_priority(self, tasks: List[Task]) -> List[Task]:
        """Return tasks sorted from highest to lowest priority."""
        order = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
        return sorted(tasks, key=lambda t: order[t.priority])

    def sort_by_time(self, tasks: List[Task]) -> List[Task]:
        """Return tasks sorted by pinned_start_time in ascending order.

        Tasks without a pinned_start_time (unpinned) are sorted to the end
        of the list using float("inf") as a sentinel key so they never
        displace time-locked tasks.

        Args:
            tasks: A list of Task objects to sort, may include unpinned tasks.

        Returns:
            A new sorted list; the original list is not modified.
        """
        return sorted(
            tasks,
            key=lambda t: self._to_minutes(t.pinned_start_time) if t.pinned_start_time else float("inf")
        )

    def filter_tasks(
        self,
        completed: Optional[bool] = None,
        pet_name: Optional[str] = None,
    ) -> List[Task]:
        """Return tasks filtered by completion status and/or pet name.

        Both parameters are optional and can be combined. Passing neither
        returns every task across all pets. Passing both applies both
        filters at the same time (AND logic, not OR).

        Args:
            completed: If True, return only completed tasks. If False, return
                       only incomplete tasks. If None, completion is not filtered.
            pet_name:  If provided, return only tasks belonging to the pet with
                       this name. If None, tasks from all pets are included.

        Returns:
            A flat list of Task objects matching all supplied filters.
        """
        results = []
        for pet, task in self.owner.get_all_tasks():
            if pet_name is not None and pet.name != pet_name:
                continue
            if completed is not None and task.completed != completed:
                continue
            results.append(task)
        return results

    def filter_by_time(self, tasks: List[Task]) -> List[Task]:
        """Return only the tasks that cumulatively fit within the available time window."""
        available = self.constraints.compute_available_minutes()
        used = 0
        result = []
        for task in tasks:
            if used + task.duration_minutes <= available:
                result.append(task)
                used += task.duration_minutes
        return result

    def _detect_conflicts(self) -> None:
        """Warn if any two tasks for the same pet have overlapping scheduled times.

        Groups scheduled tasks by pet, then checks each pet's task list for
        adjacent time overlaps. Because self.scheduled_tasks is already sorted
        by start_time, grouping by pet preserves that order — no re-sort is
        needed, keeping this method O(n).

        A conflict exists when one task's end_time is later than the next
        task's start_time (i.e. the same pet is expected in two places at once).
        Issues a UserWarning per conflict rather than raising an exception so
        the rest of the plan can still be displayed.
        """
        # self.scheduled_tasks is already sorted by start_time, so grouping by pet
        # preserves time order within each pet's list — no re-sort needed. O(n) total.
        tasks_by_pet: Dict[str, List[ScheduledTask]] = defaultdict(list)
        for scheduled_task in self.scheduled_tasks:
            tasks_by_pet[scheduled_task.pet_name].append(scheduled_task)

        for pet_name, pet_task_slots in tasks_by_pet.items():
            for current_slot, next_slot in zip(pet_task_slots, pet_task_slots[1:]):
                if current_slot.end_time > next_slot.start_time:
                    warnings.warn(
                        f"Scheduling conflict for {pet_name}: "
                        f"'{current_slot.task.name}' ({current_slot.start_time}–{current_slot.end_time}) overlaps "
                        f"'{next_slot.task.name}' ({next_slot.start_time}–{next_slot.end_time})",
                        UserWarning,
                        stacklevel=2,
                    )

    def generate_plan(self) -> List[ScheduledTask]:
        """Build and return today's schedule, pinning fixed tasks and greedily filling the rest."""
        all_pet_tasks = [
            (pet, task)
            for pet in self.owner.pets
            for task in pet.tasks
            if not task.completed
        ]

        pinned   = [(p, t) for p, t in all_pet_tasks if t.pinned_start_time is not None]
        unpinned = [(p, t) for p, t in all_pet_tasks if t.pinned_start_time is None]

        # Place pinned tasks at their exact requested times
        scheduled_pinned: List[ScheduledTask] = []
        for pet, task in sorted(pinned, key=lambda pt: self._to_minutes(pt[1].pinned_start_time)):
            try:
                start_min = self._to_minutes(task.pinned_start_time)
            except (ValueError, AttributeError) as e:
                warnings.warn(
                    f"Skipping '{task.name}': invalid pinned_start_time "
                    f"'{task.pinned_start_time}' — {e}",
                    UserWarning,
                    stacklevel=2,
                )
                continue
            scheduled_pinned.append(ScheduledTask(
                task=task,
                start_time=self._to_time_str(start_min),
                end_time=self._to_time_str(start_min + task.duration_minutes),
                pet_name=pet.name,
            ))

        # Build occupied intervals from pinned tasks + blocked windows
        occupied: List[Tuple[int, int]] = sorted(
            [(self._to_minutes(st.start_time), self._to_minutes(st.end_time)) for st in scheduled_pinned]
            + [(self._to_minutes(bs), self._to_minutes(be)) for bs, be in self.constraints.blocked_times]
        )

        # Greedily fit unpinned tasks into the remaining free slots
        scheduled_unpinned: List[ScheduledTask] = []
        window_end = self._to_minutes(self.constraints.end_time)
        cursor = self._to_minutes(self.constraints.start_time)

        priority_order = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
        for pet, task in sorted(unpinned, key=lambda pt: priority_order[pt[1].priority]):
            slot = self._find_next_free_slot(cursor, task.duration_minutes, occupied, window_end)
            if slot is None:
                warnings.warn(
                    f"No available slot for '{task.name}' ({task.duration_minutes} min) — skipping.",
                    UserWarning,
                    stacklevel=2,
                )
                continue
            end = slot + task.duration_minutes
            scheduled_unpinned.append(ScheduledTask(
                task=task,
                start_time=self._to_time_str(slot),
                end_time=self._to_time_str(end),
                pet_name=pet.name,
            ))
            occupied.append((slot, end))
            occupied.sort()
            cursor = end

        self.scheduled_tasks = sorted(
            scheduled_pinned + scheduled_unpinned,
            key=lambda st: self._to_minutes(st.start_time),
        )
        self._detect_conflicts()
        return self.scheduled_tasks

    def complete_task(self, pet: Pet, task: Task) -> Optional[Task]:
        """Mark a task as complete and automatically queue its next occurrence if recurring.

        For recurring tasks with a frequency of "daily" or "weekly", calls
        next_occurrence() to create a fresh copy of the task with an updated
        due_date, then adds it directly to the pet's task list so it appears
        in the next call to generate_plan().

        Args:
            pet:  The Pet that owns the task. Required so the next occurrence
                  can be added back to the correct pet's task list.
            task: The Task to mark complete.

        Returns:
            The newly created next-occurrence Task if the task is recurring,
            or None if the task is non-recurring and no follow-up is needed.
        """
        task.mark_complete()
        if task.recurring and task.frequency in ("daily", "weekly"):
            next_task = task.next_occurrence(self.date)
            pet.add_task(next_task)
            return next_task
        return None

    def display_plan(self) -> str:
        """Return the full daily schedule as a formatted string."""
        if not self.scheduled_tasks:
            return "No tasks scheduled for today."
        lines = [f"Daily plan for {self.owner.name} — {self.date}:"]
        for st in self.scheduled_tasks:
            lines.append(f"  {st.get_summary()}")
        return "\n".join(lines)


def build_knowledge_chunks(owner: Owner, planner: Optional[DailyPlanner] = None) -> List[str]:
    """Turn the owner's current pets, tasks, and (if any) schedule into short text chunks.

    Each chunk is a self-contained sentence describing one fact, so it can be
    scored and retrieved independently by retrieve_relevant_chunks().
    """
    chunks = [f"Owner {owner.name} has {len(owner.pets)} pet(s)."]

    for pet in owner.pets:
        chunks.append(f"{pet.name} is a {pet.age}-year-old {pet.breed} {pet.species}.")
        for task in pet.tasks:
            status = "completed" if task.completed else "not completed"
            pin = f", pinned to start at {task.pinned_start_time}" if task.pinned_start_time else ""
            rec = f", recurring {task.frequency}" if task.recurring else ""
            chunks.append(
                f"{pet.name}'s task '{task.name}' is a {task.category} task lasting "
                f"{task.duration_minutes} minutes with {task.priority.value} priority{pin}{rec}. "
                f"It is currently {status}."
            )

    if planner is not None:
        available = planner.constraints.compute_available_minutes()
        chunks.append(
            f"The schedule for {planner.date} runs from {planner.constraints.start_time} "
            f"to {planner.constraints.end_time}, with {available} minutes available."
        )
        for block_start, block_end in planner.constraints.blocked_times:
            chunks.append(f"{block_start} to {block_end} is blocked off and unavailable.")
        for scheduled in planner.scheduled_tasks:
            chunks.append(f"Scheduled for {scheduled.pet_name}: {scheduled.get_summary()}.")

    return chunks


REFERENCE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base")


def load_reference_chunks(reference_dir: str = REFERENCE_DIR) -> List[str]:
    """Load and chunk general pet-care reference documents — a second, static
    data source alongside the owner's own live pet/task/schedule data.

    Each .md file in reference_dir is split into paragraph-sized chunks and
    tagged with its source filename, so retrieve_relevant_chunks() can score
    and surface them exactly like personal-data chunks. This is what lets
    the RAG system answer general care questions (e.g. "how much exercise
    does a dog need?") that aren't answerable from the owner's own schedule
    at all. Missing/empty directory just yields no reference chunks rather
    than raising, so the app still works fine with personal data alone.
    """
    chunks: List[str] = []
    if not os.path.isdir(reference_dir):
        return chunks
    for filename in sorted(os.listdir(reference_dir)):
        if not filename.endswith(".md"):
            continue
        path = os.path.join(reference_dir, filename)
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        for paragraph in text.split("\n\n"):
            paragraph = paragraph.strip()
            if paragraph and not paragraph.startswith("#"):
                chunks.append(f"[Reference: {filename}] {paragraph}")
    logger.info("load_reference_chunks: loaded %d chunk(s) from %s", len(chunks), reference_dir)
    return chunks


def retrieve_relevant_chunks(query: str, chunks: List[str], top_k: int = 10) -> List[str]:
    """Return the chunks most relevant to query, ranked by keyword overlap.

    A lightweight bag-of-words match is enough at this scale (a handful of pets
    and tasks) — it avoids pulling in an embeddings dependency while still
    grounding the AI's answer in only the relevant slice of the owner's data.
    Falls back to the top_k most-recent chunks when nothing overlaps, so a
    question phrased with different wording still gets some context rather
    than none — schedule/blocked-time chunks are kept in this fallback since
    they're usually what a vaguely-worded question is actually about.
    """
    query_words = set(re.findall(r"\w+", query.lower()))
    scored = [(chunk, len(query_words & set(re.findall(r"\w+", chunk.lower())))) for chunk in chunks]
    scored.sort(key=lambda pair: pair[1], reverse=True)

    if not any(score > 0 for _, score in scored):
        selected = chunks[-top_k:]
        logger.info("retrieve_relevant_chunks: no keyword overlap for %r — using most-recent %d/%d chunks",
                    query, len(selected), len(chunks))
        return selected

    selected = [chunk for chunk, score in scored if score > 0][:top_k]
    logger.info("retrieve_relevant_chunks: query=%r matched %d/%d chunks", query, len(selected), len(chunks))
    return selected


def compute_retrieval_confidence(query: str, relevant_chunks: List[str]) -> float:
    """Return a 0.0-1.0 confidence score for how well the retrieved chunks ground the query.

    Defined as the fraction of the query's keywords that actually appear
    somewhere in the retrieved chunks. This directly measures the same
    signal retrieve_relevant_chunks() ranks on, so it's an honest reflection
    of retrieval quality rather than a fabricated number — a low score means
    the answer is likely built from the "no overlap" fallback rather than
    chunks that actually matched the question.
    """
    query_words = set(re.findall(r"\w+", query.lower()))
    if not query_words:
        return 0.0
    covered = set()
    for chunk in relevant_chunks:
        covered |= query_words & set(re.findall(r"\w+", chunk.lower()))
    return round(len(covered) / len(query_words), 2)


def explain_plan_offline(plan: List[ScheduledTask]) -> str:
    """Compose a plain-English plan explanation without calling any AI model.

    Used as a guardrail fallback when the live Gemini call is unavailable or
    fails, so the app stays usable — it narrates the schedule and the
    scheduling rules directly instead of asking an LLM to phrase it.
    """
    lines = ["Here's today's plan, in order:"]
    for scheduled in plan:
        lines.append(
            f"- At {scheduled.start_time}, {scheduled.pet_name} has '{scheduled.task.name}' "
            f"({scheduled.task.duration_minutes} min, {scheduled.task.priority.value} priority)."
        )
    lines.append(
        "Tasks pinned to an exact time keep that slot no matter what. Everything else is "
        "filled into the remaining free time in order of priority, so high-priority tasks "
        "get placed before medium- or low-priority ones whenever they're competing for the same slot."
    )
    return "\n".join(lines)


def compose_answer_offline(query: str, relevant_chunks: List[str]) -> str:
    """Synthesize a plain-English answer from retrieved context, with no AI model call.

    This is the guardrail fallback for AIAssistant.answer_question() when the
    live Gemini call is unavailable or fails. It's still genuine
    retrieval-augmented generation, just with template-based generation
    instead of an LLM: the question's intent (why/when/what) picks the
    framing, and only the retrieved chunks — not the full knowledge base —
    are woven into the answer.
    """
    if not relevant_chunks:
        return (
            "I don't have any pet or task information to answer that yet — "
            "add a pet and some tasks above, then ask again."
        )
    query_lower = query.lower()
    has_reference = any(chunk.startswith("[Reference:") for chunk in relevant_chunks)
    if any(word in query_lower for word in ("why", "reason", "order", "before", "after")):
        lead = "Here's what your current data shows about that:"
    elif any(word in query_lower for word in ("when", "time", "schedule")):
        lead = "Here's the timing information from your current data:"
    elif has_reference:
        lead = "Here's what I found in your data and general pet-care reference notes:"
    else:
        lead = "Here's what I found in your current pets, tasks, and schedule:"

    # Strip the "[Reference: file.md]" tag for readability in the final answer —
    # it's only there so retrieval/logging can tell the two data sources apart.
    cleaned = [re.sub(r"^\[Reference: [^\]]+\]\s*", "", chunk) for chunk in relevant_chunks]
    facts = " ".join(chunk if chunk.endswith(".") else f"{chunk}." for chunk in cleaned)
    return f"{lead} {facts}"


# Few-shot style specialization for AIAssistant.answer_question()'s live-Gemini path.
# This is prompt-based specialization (few-shot examples), not weight-level
# fine-tuning — there's no training data or model weights involved, just a
# consistent "PawPal voice" demonstrated through examples so Gemini imitates
# the pattern: name the pet, answer directly in 2-3 short sentences, always
# end with one short encouraging line. See README.md for a before/after.
PAWPAL_VOICE_EXAMPLES = """Match this exact style in your answer: always say the pet's name, answer in 2-3 short sentences, and always end with one short encouraging line.

Example 1
Q: When does Bugsy eat breakfast?
A: Bugsy's breakfast is set for 8:00 AM, right on schedule! That's a solid, consistent start to the day. You're doing a great job keeping this routine steady.

Example 2
Q: Is Luna's walk long enough?
A: Luna's walk is scheduled for 20 minutes, which is a reasonable daily minimum for a dog her size. A bit more on high-energy days wouldn't hurt, but this is a solid baseline. Keep up the consistency — it really adds up over time!
"""


@dataclass
class AIAssistant:
    model: str
    planner: Optional[DailyPlanner] = None
    last_call_used_gemini: Optional[bool] = None
    last_confidence: Optional[float] = None

    def _call_gemini(self, prompt: str) -> Optional[str]:
        """Call Gemini with prompt, returning its reply, or None if the call isn't possible.

        This is the one guardrail every AI-backed method routes through: it
        never lets an auth/network/rate-limit failure crash the caller.
        Any exception (missing/invalid credentials, network error, rate
        limit, malformed response) is logged and turned into a None return,
        so callers can fall back to an offline template instead of raising
        into the Streamlit UI.
        """
        try:
            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
            response = client.models.generate_content(model=self.model, contents=prompt)
            logger.info("Gemini call succeeded (model=%s, prompt_chars=%d)", self.model, len(prompt))
            self.last_call_used_gemini = True
            return response.text
        except Exception as e:
            logger.warning("Gemini call failed (%s: %s) — falling back to offline mode.", type(e).__name__, e)
            self.last_call_used_gemini = False
            return None

    def explain_plan(self, plan: List[ScheduledTask]) -> str:
        """Explain the schedule in a friendly, readable way.

        Tries Gemini first; falls back to a free, template-based explanation
        built from the plan itself if the call is unavailable or fails.
        """
        if not plan:
            return "No tasks were scheduled today — try adding more tasks or expanding available time."
        plan_text = "\n".join(st.get_summary() for st in plan)
        prompt = (
            "You are a friendly pet care assistant. Explain this daily pet care schedule "
            "in a warm, helpful tone. Briefly note why the order of tasks makes sense:\n\n"
            f"{plan_text}"
        )
        response = self._call_gemini(prompt)
        if response is not None:
            return response
        logger.info("explain_plan: using offline fallback")
        return explain_plan_offline(plan)

    def suggest_tasks(self, pet: Pet) -> List[Task]:
        """Ask Gemini to suggest care tasks for the given pet and return them as Task objects.

        Returns an empty list (rather than raising) if the AI call is
        unavailable/fails, or if its response isn't valid, parseable JSON.
        """
        prompt = (
            f"Suggest 3-5 daily care tasks for a {pet.age}-year-old {pet.breed} {pet.species} named {pet.name}. "
            "Return ONLY a valid JSON array. Each object must have: "
            "name (str), category (str), duration_minutes (int), priority (low/medium/high), "
            "recurring (bool), frequency (daily/weekly or null).\n"
            'Example: [{"name":"Morning walk","category":"exercise","duration_minutes":30,'
            '"priority":"high","recurring":true,"frequency":"daily"}]'
        )
        response = self._call_gemini(prompt)
        if response is None:
            logger.info("suggest_tasks: no AI response available — returning no suggestions")
            return []
        try:
            tasks_data = json.loads(response)
            return [
                Task(
                    name=t["name"],
                    category=t["category"],
                    duration_minutes=t["duration_minutes"],
                    priority=Priority[t["priority"].upper()],
                    recurring=t.get("recurring", False),
                    frequency=t.get("frequency"),
                )
                for t in tasks_data
            ]
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning("suggest_tasks: could not parse AI response as task JSON (%s)", e)
            return []

    def answer_question(
        self,
        query: str,
        owner: Owner,
        planner: Optional[DailyPlanner] = None,
    ) -> str:
        """Answer a free-form question about the owner's pets/tasks/schedule (RAG).

        This is the retrieval-augmented step, drawing from two data sources:
        build_knowledge_chunks() turns the owner's current pets/tasks/schedule
        into short facts (personal data), and load_reference_chunks() loads
        general pet-care reference documents from knowledge_base/ (static
        reference data). Both pools are merged before retrieve_relevant_chunks()
        narrows them down to just the facts relevant to this question — so a
        question about the owner's own schedule and a general care question
        ("how much exercise does a dog need?") both get grounded answers, from
        whichever source actually has the relevant facts. Only those retrieved
        facts — not the raw objects, not a generic prompt — are handed to
        Gemini to generate the answer from. If Gemini is unavailable,
        compose_answer_offline() performs the same retrieval-grounded
        synthesis without a model call.
        """
        chunks = build_knowledge_chunks(owner, planner) + load_reference_chunks()
        relevant = retrieve_relevant_chunks(query, chunks)
        self.last_confidence = compute_retrieval_confidence(query, relevant)
        logger.info("answer_question: query=%r confidence=%.2f", query, self.last_confidence)
        context = "\n".join(f"- {chunk}" for chunk in relevant)
        prompt = (
            "You are a friendly pet care assistant. Answer the owner's question "
            "using only the context below, which may include facts about their "
            "own pets/tasks/schedule and general pet-care reference material. "
            "If the context doesn't contain enough information to answer, say "
            "so honestly instead of guessing.\n\n"
            f"{PAWPAL_VOICE_EXAMPLES}\n"
            f"Context:\n{context}\n\n"
            f"Question: {query}"
        )
        response = self._call_gemini(prompt)
        if response is not None:
            return response
        logger.info("answer_question: using offline fallback")
        return compose_answer_offline(query, relevant)

    def generate_and_explain(
        self,
        owner: Owner,
        constraints: Constraint,
        date: Optional[str] = None,
    ) -> str:
        """Generate today's schedule for the owner and return Gemini's explanation of it."""
        plan_date = date or datetime.today().strftime("%Y-%m-%d")
        self.planner = DailyPlanner(
            date=plan_date,
            owner=owner,
            constraints=constraints,
        )
        plan = self.planner.generate_plan()
        return self.explain_plan(plan)
