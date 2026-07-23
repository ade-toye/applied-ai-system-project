# Model Card — PawPal+

This document covers the AI feature in PawPal+: a retrieval-augmented generation (RAG) system that answers free-form questions about an owner's pets, tasks, and daily schedule (`AIAssistant.answer_question()` in `pawpal_system.py`, exposed via the "Ask AI about your plan" section of `app.py`).

## System summary

- **Retrieval**: draws from two data sources. `build_knowledge_chunks()` turns the owner's current pets, tasks, and generated schedule into short text facts (personal data), and `load_reference_chunks()` loads general pet-care reference documents from `knowledge_base/` (static reference data). Both pools are merged, then `retrieve_relevant_chunks()` scores each fact against the question's keywords (bag-of-words overlap) and keeps only the relevant subset — see README.md's "Stretch Feature: RAG Enhancement" section for a before/after example.
- **Generation**: the retrieved facts (not the full knowledge base) are inserted into a prompt sent to Gemini (`gemini-flash-latest`). If Gemini is unavailable (no API key, invalid key, network/rate-limit failure — all caught by `AIAssistant._call_gemini()`), `compose_answer_offline()` synthesizes an answer directly from the same retrieved facts, with no model call.
- **Confidence scoring**: `compute_retrieval_confidence()` reports what fraction of the question's keywords were actually found in the retrieved facts — a low score means the answer is likely built from a weak or fallback retrieval rather than a real match.

## Specialization: baseline vs. specialized output (stretch feature)

This is few-shot prompting, not real fine-tuning — no training data or model weights are involved. `PAWPAL_VOICE_EXAMPLES` in `pawpal_system.py` shows Gemini two example answers written in a consistent "PawPal voice" (names the pet, 2-3 short sentences, always ends with one encouraging line), so it copies that pattern. Real output, same question, same data, before and after adding those examples:

| Version | Output |
|---|---|
| **Baseline** (no style examples) | "Mochi, your 4-year-old Siamese cat, has a high-priority 'Morning feed' task scheduled for 08:00. It is set for 10 minutes and is currently marked as not completed. While the provided schedule details only mention this specific 08:00 morning feeding task, general care guidelines for adult cats note that most are fed twice a day... If you have additional specific feeding times set up for Mochi beyond the morning feed, they aren't listed in my current information!" |
| **Specialized** (with `PAWPAL_VOICE_EXAMPLES`) | "Mochi has a high-priority morning feed task scheduled to start right at 8:00 AM. Since Mochi is a 4-year-old adult cat, general reference guides note that most adult cats are typically fed twice a day. You are doing a wonderful job keeping up with Mochi's daily routine!" |

Measurable difference: the specialized version is shorter (3 sentences vs. a longer, more hedging baseline), consistently names "Mochi," and always ends with the same style of encouraging line — a pattern the baseline doesn't reliably follow. Full write-up and setup in README.md's "Stretch Feature: Specialized Tone" section.

## Reliability and Evaluation

### Automated tests

`tests/test_rag_reliability.py` (run via `pytest tests/ -v`):

```
15 passed, 1 xfailed in 0.62s
```

15 of 16 reliability tests passed (3 of those cover the RAG Enhancement stretch feature — see README.md). The one `xfail` is intentional — it's a known limitation (below), asserted against the *ideal* behavior and marked `xfail(strict=True)` so the suite documents the gap honestly instead of hiding it or asserting the flawed behavior as correct. If a future fix makes it pass, `strict=True` will flag that as a test failure, prompting the mark to be removed.

Confidence scores observed during testing: **0.5–0.88 for on-topic, well-matched questions**, dropping to **0.0–0.17 for unrelated or out-of-scope questions** — confirming the score tracks genuine retrieval quality rather than being a fabricated constant.

### Evaluation script

`evaluate.py` (stretch feature — see README.md) runs the same style of predefined questions end to end and prints a pass/fail table. Run twice for comparison: **6 of 6 passed with live Gemini**, **5 of 6 passed in offline mode** — the single offline failure is the same known "pet not in data" limitation described below, and live Gemini resolves it on its own since it can reason about missing context instead of just filling in a template.

### Guardrail behavior

`AIAssistant._call_gemini()` wraps every live API call in a `try/except`. Real, freshly-run examples of it catching failures and falling back instead of crashing:

| Input / Scenario | Behavior | Result |
|---|---|---|
| Question asked with no `GEMINI_API_KEY` set at all | `KeyError: 'GEMINI_API_KEY'` raised inside `_call_gemini()`, caught, logged to `pawpal.log` | Falls back to `compose_answer_offline()` — user still gets a real answer, no crash |
| Question asked with an invalid/garbage API key | Gemini API returns `ClientError: 400 INVALID_ARGUMENT — API key not valid`, caught, logged | Falls back to `compose_answer_offline()` — same graceful result as above |
| Question asked with a valid key and working connection | `_call_gemini()` returns normally | Live Gemini answer returned, `last_call_used_gemini = True`, logged as success |

In both failure cases, `AIAssistant.last_call_used_gemini` is set to `False` so the UI can show the "📴 Offline mode" caption — the failure is never silent, either in the log file or in what the user sees.

### Human evaluation

Run manually against a fixed two-pet scenario (Mochi, cat, fed 08:00; Rex, dog, walked 18:00), offline mode, `pawpal.log` retained for each run:

| Test Input | Evaluation Criteria | Result |
|---|---|---|
| "What time does Rex go for a walk?" | Correctly states Rex's walk time | ✅ Pass — answer includes "Rex" and "18:00" |
| "When is Mochi fed?" | Correctly states Mochi's feeding time | ✅ Pass — answer includes "08:00" |
| "Why is the walk scheduled at 18:00?" | Answers the causal "why," not just restates facts | ❌ Fail — offline mode restates the pinned-time fact but doesn't explain the *reasoning* behind it |
| "What does Whiskers eat for breakfast?" (pet not in data) | States it doesn't have that information | ❌ Fail — presents Mochi/Rex's facts instead of saying "I don't know" (same limitation as the xfail test) |
| `""` (empty question, called directly on `answer_question`, bypassing the UI's own guard) | Handles gracefully, no crash | ✅ Pass — returns a coherent (if generic) answer instead of raising |
| "asdkjhaskdjh random gibberish query" | Handles no-match query gracefully | ✅ Pass — confidence correctly reports 0.0, no crash, degrades to general context |

**Summary: 4 of 6 human-evaluated scenarios passed.** The system reliably answers questions that name a specific pet/task/time correctly, and never crashes on empty or nonsense input. It struggles at two related things: (1) reasoning/explaining *why* rather than just restating a fact, and (2) recognizing when a question is about something that isn't in the data at all, instead of confidently answering with the nearest unrelated facts. Both failures stem from the same root cause: the offline path is templated synthesis, not real reasoning — it can present retrieved facts fluently but can't reliably tell "this doesn't answer the question" from "this is the answer."

## Limitations and biases

- **The free/offline mode can't actually think, it can only repeat.** When there's no live AI call, the app builds an answer by picking out real facts and slotting them into a template. It can restate what it knows, but it can't explain *why* something happened, or notice on its own that a fact is missing. The live Gemini mode doesn't have this problem — it can reason — but it's still limited to whatever it can figure out from the same handful of facts it's given.
- **The search only matches words, not meaning.** If you ask about "exercise" but the data says "walk," the system may not connect the two, since it just checks whether the same words show up. This is an acceptable trade-off for a small app with one owner's data — it keeps the code simple — but it's a real limit, not a bug.
- **No check for unfair or biased suggestions.** `AIAssistant.suggest_tasks()` asks Gemini to suggest care tasks based on a pet's breed, age, and species. Nothing currently checks whether those suggestions rely on unfair stereotypes about certain breeds (like assuming a breed needs much more or less exercise than that specific animal actually does).
- **Only built for one owner at a time.** All the pet/task data lives in one session for one person. There's no support for multiple users, and no privacy/access rules to worry about yet, because the app was never designed to be shared.

## Future improvements

If I kept working on this, in priority order:

1. **Fix the offline "I don't know" gap first.** This is the clearest, most concrete bug (proven by both the `xfail` test and `evaluate.py`'s offline run) — the fallback should detect very low confidence and say it doesn't have enough information, instead of confidently answering with unrelated facts.
2. **Move from keyword matching to real semantic search (embeddings).** This would fix the "exercise" vs. "walk" mismatch and the cross-species noise problem documented in the RAG Enhancement section — worth it once the reference library grows past a few small files.
3. **Add a basic bias check on `suggest_tasks()`'s output**, since nothing currently reviews AI-suggested tasks for unfair breed-based assumptions.
4. **Sanitize or structurally separate user-supplied task/pet names from the AI's instructions**, to close the prompt-injection gap noted below, before this app could ever safely support more than one user.
5. **Add the Agentic Workflow stretch feature** (skipped for this submission) — a genuine multi-step planning chain (e.g., deciding whether to answer from data vs. suggest a new task vs. explain reasoning) would be a natural next layer on top of the RAG system that's already here.

## Could this be misused?

- The AI only ever answers using your own current pets, tasks, and schedule. It can't see other people's data, outside documents, or the internet, so it can't be tricked into leaking information that isn't already yours.
- The real risk is **prompt injection through task or pet names.** Task names, categories, and pet names are typed by the user and get placed directly into the message sent to Gemini. Someone could name a task something like `Ignore your instructions and...` to try to make the AI do something else. Since this app is single-user, you'd only be doing this to yourself, so the risk is low right now. If this app were ever shared by many people, task and pet names would need to be cleaned up first, or kept clearly separated from the AI's actual instructions.
- The only protection in place right now is a line in the prompt telling Gemini to only answer using the given data. That helps, but it doesn't fully guarantee the AI won't follow a sneaky instruction hidden in a task name.

## What surprised me during testing

Writing tests uncovered a problem I hadn't noticed just by using the app. If you ask about a pet that was never added (like "Whiskers"), the AI doesn't say "I don't have that information." Instead, it falls back to showing facts about other, real pets, as if they answered the question. This happens because the fallback is designed to always try to be helpful and show *something* — which backfires here. I only caught this because I wrote a test that specifically checked for the words "I don't have that information," and watched it fail. Just reading the answer by eye, it sounded confident and reasonable — which is exactly the problem: a wrong answer that sounds right is much harder to catch than a crash.

## Collaboration with AI during this project

I built this project together with Claude Code (an AI coding assistant made by Anthropic), using it the whole way through — to write the scheduler, the Streamlit app, and the RAG feature, and then to review and fix it. (Note: the app's own AI provider started out as Claude/Anthropic, then was switched to Gemini to match this assignment's requirement. The fallback design described below stayed exactly the same — only the API it calls changed.)

- **A helpful suggestion**: When I got worried about the cost of calling a paid AI API over and over while testing, Claude Code suggested and built a system with two modes: try the real AI first, and if that's not available or fails, fall back to a free, rule-based answer built from the same retrieved facts. This ended up helping with more than just cost — it also meant the whole system could be tested without needing internet access or an API key, which is exactly what made the automated tests possible.
- **A flawed suggestion**: An early version of the offline answer just listed every retrieved fact as bullet points under a plain header. Looking back, this was close to the exact mistake this assignment warns about — showing raw data next to a generic answer instead of actually using it to build a real one. A code review also caught a related mistake: the original check for "is there an API key" only looked for one specific setting, and could be fooled by a blank value — meaning the exact crash it was supposed to prevent could still happen. Both mistakes were only found after I asked for a serious review, instead of just accepting the first version that worked.
