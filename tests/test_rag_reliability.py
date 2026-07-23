"""Reliability tests for the RAG pipeline (retrieval + offline synthesis).

These run entirely offline (no GEMINI_API_KEY required) since
compose_answer_offline() and retrieve_relevant_chunks() are fully
deterministic — this lets retrieval/answer quality be tested without
needing a live model call.
"""
import pytest
from pawpal_system import (
    Owner, Pet, Task, Priority, Constraint, DailyPlanner,
    build_knowledge_chunks, retrieve_relevant_chunks, load_reference_chunks,
    compute_retrieval_confidence, compose_answer_offline,
)


def _sample_owner_and_planner():
    owner = Owner(name="Dana")
    mochi = Pet(name="Mochi", species="cat", breed="Siamese", age=4)
    mochi.add_task(Task(name="Morning feed", category="feeding", duration_minutes=10,
                         priority=Priority.HIGH, pinned_start_time="08:00"))
    rex = Pet(name="Rex", species="dog", breed="Lab", age=2)
    rex.add_task(Task(name="Evening walk", category="exercise", duration_minutes=30,
                       priority=Priority.HIGH, pinned_start_time="18:00"))
    owner.add_pet(mochi)
    owner.add_pet(rex)
    constraints = Constraint(start_time="07:00", end_time="21:00")
    planner = DailyPlanner(date="2026-07-22", owner=owner, constraints=constraints)
    planner.generate_plan()
    return owner, planner


def test_reliability_pet_specific_query_finds_correct_pet_and_time():
    """A question naming one pet should retrieve and surface that pet's own scheduled time."""
    owner, planner = _sample_owner_and_planner()
    chunks = build_knowledge_chunks(owner, planner)
    query = "What time does Rex go for a walk?"
    relevant = retrieve_relevant_chunks(query, chunks)
    answer = compose_answer_offline(query, relevant)
    assert "Rex" in answer
    assert "18:00" in answer


def test_reliability_schedule_query_finds_correct_time():
    """A timing question about a different pet should surface that pet's own time, not the other pet's."""
    owner, planner = _sample_owner_and_planner()
    chunks = build_knowledge_chunks(owner, planner)
    query = "When is Mochi's feeding?"
    relevant = retrieve_relevant_chunks(query, chunks)
    answer = compose_answer_offline(query, relevant)
    assert "08:00" in answer


def test_reliability_confidence_high_for_matching_query():
    """A query whose keywords are well-represented in the data should score high confidence."""
    owner, planner = _sample_owner_and_planner()
    chunks = build_knowledge_chunks(owner, planner)
    query = "Rex walk"
    relevant = retrieve_relevant_chunks(query, chunks)
    confidence = compute_retrieval_confidence(query, relevant)
    assert confidence >= 0.5


def test_reliability_confidence_low_for_unrelated_query():
    """A query with no real keyword overlap should score 0 confidence, not a fabricated high score."""
    owner, planner = _sample_owner_and_planner()
    chunks = build_knowledge_chunks(owner, planner)
    query = "zzz qqq nonsense gibberish"
    relevant = retrieve_relevant_chunks(query, chunks)
    confidence = compute_retrieval_confidence(query, relevant)
    assert confidence == 0.0


def test_reliability_empty_owner_handles_gracefully():
    """A brand-new owner with no pets/tasks should get a coherent answer, not a crash."""
    owner = Owner(name="NewUser")
    chunks = build_knowledge_chunks(owner)
    query = "What should I do today?"
    relevant = retrieve_relevant_chunks(query, chunks)
    answer = compose_answer_offline(query, relevant)
    assert isinstance(answer, str) and len(answer) > 0


# --- RAG Enhancement: second data source (knowledge_base/ reference docs) ---

def test_reference_chunks_load_from_knowledge_base():
    """The reference document loader should find and chunk the committed knowledge_base/ files."""
    chunks = load_reference_chunks()
    assert len(chunks) > 0
    assert all(chunk.startswith("[Reference:") for chunk in chunks)


def test_general_care_question_is_unanswerable_from_personal_data_alone():
    """Before the enhancement: a general care question has no relevant personal-data chunks to retrieve."""
    owner, _ = _sample_owner_and_planner()
    personal_chunks = build_knowledge_chunks(owner)
    query = "How much exercise does a dog need each day?"
    relevant = retrieve_relevant_chunks(query, personal_chunks)
    # None of the owner's own facts mention exercise *guidelines* — only their pet's own walk time.
    assert not any("30 to 60 minutes" in chunk for chunk in relevant)


def test_general_care_question_is_answerable_with_reference_chunks_added():
    """After the enhancement: merging in the reference library lets the same question retrieve a real answer."""
    owner, _ = _sample_owner_and_planner()
    combined_chunks = build_knowledge_chunks(owner) + load_reference_chunks()
    query = "How much exercise does a dog need each day?"
    relevant = retrieve_relevant_chunks(query, combined_chunks)
    answer = compose_answer_offline(query, relevant)
    assert "30 to 60 minutes" in answer


@pytest.mark.xfail(
    reason="Known limitation (see model_card.md): asking about a pet that isn't in the "
           "data doesn't reliably produce an 'I don't have that information' answer — "
           "the no-overlap retrieval fallback surfaces unrelated pets' facts instead, "
           "framed as if they were the answer.",
    strict=True,
)
def test_reliability_out_of_context_pet_should_say_it_does_not_know():
    """A question about a pet that was never added should say so, not confidently answer with someone else's data."""
    owner, planner = _sample_owner_and_planner()
    chunks = build_knowledge_chunks(owner, planner)
    query = "What does Whiskers eat for breakfast?"
    relevant = retrieve_relevant_chunks(query, chunks)
    answer = compose_answer_offline(query, relevant)
    assert "don't have" in answer.lower() or "no information" in answer.lower()
