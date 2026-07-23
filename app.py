import warnings as _warnings
import streamlit as st
from datetime import date, datetime
from pawpal_system import Owner, Pet, Task, Constraint, DailyPlanner, AIAssistant, Priority

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is an optional convenience — GEMINI_API_KEY can still be set via a real env var

AI_MODEL = "gemini-flash-latest"

st.set_page_config(page_title="PawPal+", page_icon="🐾", layout="centered")
st.title("🐾 PawPal+")

# ── Session state init ──────────────────────────────────────────────────────
for key, default in [("owner", None), ("plan", None), ("planner", None), ("schedule_warnings", []), ("qa_history", [])]:
    if key not in st.session_state:
        st.session_state[key] = default

# ── 1. Owner & Pet Setup ────────────────────────────────────────────────────
st.subheader("Owner & Pet Info")

owner_name = st.text_input("Owner name", value="Jordan")
pet_name   = st.text_input("Pet name",   value="Mochi")

col1, col2, col3 = st.columns(3)
with col1:
    species = st.selectbox("Species", ["dog", "cat", "bird", "other"])
with col2:
    breed = st.text_input("Breed", value="Mixed")
with col3:
    age = st.number_input("Age (years)", min_value=0, max_value=30, value=2)

if st.button("Save owner & pet"):
    pet   = Pet(name=pet_name, species=species, breed=breed, age=int(age))
    owner = Owner(name=owner_name)
    owner.add_pet(pet)
    st.session_state.owner             = owner
    st.session_state.plan              = None
    st.session_state.planner           = None
    st.session_state.schedule_warnings = []
    st.session_state.qa_history        = []
    st.success(f"Saved! {owner_name} owns {pet_name} the {species}.")

st.divider()

# ── 2. Add Tasks ────────────────────────────────────────────────────────────
st.subheader("Add a Task")

if st.session_state.owner is None:
    st.info("Set up an owner and pet above first.")
else:
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        task_name = st.text_input("Task", value="Morning walk")
    with col2:
        category  = st.selectbox("Category", ["exercise", "feeding", "grooming", "health", "enrichment", "other"])
    with col3:
        duration  = st.number_input("Duration (min)", min_value=1, max_value=240, value=20)
    with col4:
        priority  = st.selectbox("Priority", ["high", "medium", "low"])

    col5, col6 = st.columns(2)
    with col5:
        recurring = st.checkbox("Recurring?")
    with col6:
        frequency = st.selectbox("Frequency", ["daily", "weekly"], disabled=not recurring)

    pet_names  = [p.name for p in st.session_state.owner.pets]
    target_pet = st.selectbox("Pet", pet_names)

    pinned      = st.checkbox("Pin to exact time?")
    pinned_time = None
    if pinned:
        pinned_time = st.time_input("Start time").strftime("%H:%M")

    if st.button("Add task"):
        pet  = st.session_state.owner.get_pet(target_pet)
        task = Task(
            name              = task_name,
            category          = category,
            duration_minutes  = int(duration),
            priority          = Priority[priority.upper()],
            recurring         = recurring,
            frequency         = frequency if recurring else None,
            pinned_start_time = pinned_time,
        )
        pet.add_task(task)
        st.success(f"Added '{task_name}' to {target_pet}.")

    # ── Task list with sort controls ────────────────────────────────────────
    all_tasks = st.session_state.owner.get_all_tasks()
    if all_tasks:
        sort_by = st.radio(
            "Sort task list by",
            ["Priority (high → low)", "Pinned time (earliest first)"],
            horizontal=True,
        )

        priority_rank = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
        priority_icon = {Priority.HIGH: "🔴", Priority.MEDIUM: "🟡", Priority.LOW: "🟢"}

        if sort_by == "Priority (high → low)":
            # Uses the same ordering logic as DailyPlanner.sort_by_priority()
            sorted_tasks = sorted(all_tasks, key=lambda pt: priority_rank[pt[1].priority])
        else:
            # Uses the same sentinel logic as DailyPlanner.sort_by_time()
            sorted_tasks = sorted(
                all_tasks,
                key=lambda pt: pt[1].pinned_start_time or "99:99",
            )

        st.table([
            {
                "Pet":           p.name,
                "Task":          t.name,
                "Category":      t.category,
                "Duration (min)": t.duration_minutes,
                "Priority":      f"{priority_icon[t.priority]} {t.priority.value}",
                "Pinned at":     t.pinned_start_time or "—",
                "Recurring":     f"{t.frequency}" if t.recurring else "—",
                "Done":          "✅" if t.completed else "◻️",
            }
            for p, t in sorted_tasks
        ])
    else:
        st.info("No tasks yet. Add one above.")

st.divider()

# ── 3. Generate Schedule ────────────────────────────────────────────────────
st.subheader("Generate Schedule")

if st.session_state.owner is None:
    st.info("Set up an owner and pet above first.")
else:
    col1, col2 = st.columns(2)
    with col1:
        start_time = st.time_input("Available from",  value=datetime.strptime("08:00", "%H:%M").time())
    with col2:
        end_time   = st.time_input("Available until", value=datetime.strptime("20:00", "%H:%M").time())

    if st.button("Generate schedule"):
        constraints = Constraint(
            start_time = start_time.strftime("%H:%M"),
            end_time   = end_time.strftime("%H:%M"),
        )
        planner = DailyPlanner(
            date        = date.today().strftime("%Y-%m-%d"),
            owner       = st.session_state.owner,
            constraints = constraints,
        )

        # Capture any conflict or skip warnings raised inside generate_plan()
        caught: list = []
        with _warnings.catch_warnings(record=True) as w:
            _warnings.simplefilter("always")
            plan = planner.generate_plan()
            caught = list(w)

        st.session_state.plan              = plan
        st.session_state.planner           = planner
        st.session_state.schedule_warnings = [str(warning.message) for warning in caught]

    # ── Display warnings ────────────────────────────────────────────────────
    for msg in st.session_state.schedule_warnings:
        st.warning(msg)

    # ── Display plan ────────────────────────────────────────────────────────
    plan = st.session_state.plan
    if plan:
        total_min = sum(slot.task.duration_minutes for slot in plan)
        col1, col2, col3 = st.columns(3)
        col1.metric("Tasks scheduled", len(plan))
        col2.metric("Total time",      f"{total_min} min")
        col3.metric("Date",            st.session_state.planner.date)

        st.success(f"Schedule generated — {len(plan)} task(s) placed with no fatal errors.")

        priority_icon = {Priority.HIGH: "🔴", Priority.MEDIUM: "🟡", Priority.LOW: "🟢"}

        st.table([
            {
                "Time":          f"{slot.start_time} – {slot.end_time}",
                "Task":          slot.task.name,
                "Pet":           slot.pet_name,
                "Category":      slot.task.category,
                "Duration (min)": slot.task.duration_minutes,
                "Priority":      f"{priority_icon[slot.task.priority]} {slot.task.priority.value}",
                "Pinned":        "📌" if slot.task.pinned_start_time else "—",
            }
            for slot in plan
        ])

        if st.button("Explain this plan with AI"):
            ai          = AIAssistant(model=AI_MODEL)
            explanation = ai.explain_plan(plan)
            st.markdown(explanation)
            used_gemini = getattr(ai, "last_call_used_gemini", None)
            if used_gemini is False:
                st.caption("📴 Offline mode — no GEMINI_API_KEY configured, showing a template-based explanation.")
            elif used_gemini is True:
                st.caption("🔑 Answered live by Gemini.")
    elif plan is not None:
        st.warning("No tasks could be scheduled. Try adding tasks or expanding the available window.")

st.divider()

# ── 4. Ask AI ────────────────────────────────────────────────────────────────
st.subheader("Ask AI about your plan")

if st.session_state.owner is None:
    st.info("Set up an owner and pet above first.")
else:
    question = st.text_input(
        "Ask anything about your pets, tasks, or schedule",
        placeholder="e.g. Why is Mochi's walk scheduled before feeding?",
        key="rag_question",
    )
    if st.button("Ask AI"):
        if not question.strip():
            st.warning("Type a question above before clicking Ask AI.")
        else:
            ai       = AIAssistant(model=AI_MODEL)
            answer   = ai.answer_question(question, st.session_state.owner, st.session_state.planner)
            st.session_state.qa_history.append((
                question,
                answer,
                getattr(ai, "last_call_used_gemini", None),
                getattr(ai, "last_confidence", None),
            ))

    for asked, answered, used_gemini, confidence in reversed(st.session_state.qa_history):
        with st.chat_message("user"):
            st.markdown(asked)
        with st.chat_message("assistant"):
            st.markdown(answered)
            caption_parts = []
            if used_gemini is False:
                caption_parts.append("📴 Offline mode")
            elif used_gemini is True:
                caption_parts.append("🔑 Answered live by Gemini")
            if confidence is not None:
                caption_parts.append(f"retrieval confidence: {confidence:.2f}")
            if caption_parts:
                st.caption(" · ".join(caption_parts))
