# Presentation Script — PawPal+ (5-7 minutes)

Use this as a talking-point script, live or recorded. Timings add up to about 6 minutes with room to breathe.

## 1. Intro & original project (45 sec)

> "This is PawPal+, a pet-care planner I originally built in Module 2. The original version had one job: let an owner enter pets and tasks, and get back a daily schedule that fits everything in by priority, with no time conflicts. It was rule-based — no AI needed for the actual scheduling. It had exactly one small AI touch: a button that asked an LLM to explain the finished schedule in plain English.
>
> For this project, I extended it with a real AI feature: a question-answering system built on retrieval-augmented generation, or RAG, plus the engineering around it that makes an AI feature trustworthy instead of just a demo."

## 2. Architecture, briefly (60 sec)

> "Here's the system diagram." *(share `diagrams/system_diagram.mmd`, rendered)*
>
> "A question comes in from the Streamlit UI. Instead of handing the AI everything I know, a retriever step turns my data into small facts — and now, after this project's RAG enhancement, it also pulls from a second source: a small reference library of general pet-care facts, not just my own schedule. Only the relevant facts get retrieved and handed to Gemini.
>
> If Gemini isn't available — no key, a bad key, rate limit, doesn't matter — a guardrail catches that and falls back to a free offline mode that builds an answer from the same retrieved facts, no model call needed. Either way, the app never just crashes. And a set of automated tests plus an evaluation script sit off to the side, checking whether all of this is actually working."

## 3. Live demo — 3 real inputs (2.5 min)

> "Let me show this actually running." *(run `streamlit run app.py` or `./run.sh`, or read from `logs/02_rag_feature_behavior.txt` if presenting without a live connection)*

**Demo input 1 — grounded schedule question:**
> Ask: *"Why is feeding scheduled before the morning walk?"*
> Point out: the answer correctly cites the real times (07:00, 08:00) and honestly says it can't explain the "why" from the data — it doesn't make up a reason.

**Demo input 2 — the RAG Enhancement in action:**
> Ask: *"How much exercise does a dog need each day?"*
> Point out: this has nothing to do with my own pet's schedule — it's answered from the `knowledge_base/` reference documents, the second data source I added for the stretch feature.

**Demo input 3 — a known limitation, shown honestly:**
> Ask: *"What does Whiskers eat for breakfast?"* (no pet named Whiskers exists)
> Point out: with live Gemini, it correctly says it doesn't have that information. In offline mode, it doesn't — it shows unrelated pets' facts instead. This is a documented, real limitation, not something I'm hiding.

## 4. Reliability & guardrail (60 sec)

> "None of this is worth much if it crashes the moment something goes wrong, so I built a guardrail around every AI call." *(show `logs/03_guardrail_behavior.txt`)*
>
> "This log has three real failure cases: no API key, an invalid API key, and — this one wasn't staged — the actual Gemini free-tier daily quota ran out while I was gathering this evidence, from all the testing I'd done. All three were caught the same way: logged, no crash, and the user still got a real answer from the offline fallback.
>
> On top of that, there's an automated test suite — 15 passed, 1 intentionally failing test that documents a known gap — and a standalone evaluation script that runs fixed questions and prints a pass/fail summary, separate from pytest."

## 5. What I learned (60 sec)

> "The biggest thing this project taught me: calling an AI API is the easy part. The hard part is everything around it — making sure a failure degrades gracefully instead of crashing, making sure the answer is actually grounded in real data instead of a guess, and having a way to prove it works with real tests instead of just eyeballing one good-looking example.
>
> I also learned that a fluent, confident-sounding wrong answer is more dangerous than an obvious crash — it's much easier to miss. I only caught the 'Whiskers' limitation because I wrote a test that specifically checked for it and watched it fail."

## 6. Wrap-up (20 sec)

> "Everything I just showed — the inputs, the outputs, the failure cases — is written up as reproducible evidence in the README, so it can all be checked without needing to watch this video. Thanks for watching."

---

**Reference material while presenting** (all real, all committed to the repo):
- `logs/01_end_to_end_scheduling.txt` — core scheduler output
- `logs/02_rag_feature_behavior.txt` — 3 real RAG Q&A examples
- `logs/03_guardrail_behavior.txt` — 3 real guardrail/failure cases, including the genuine rate limit
- `logs/04_pytest_output.txt` — automated test run
- `logs/05_evaluate_output.txt` — evaluation script run
- `diagrams/system_diagram.mmd` — architecture diagram
- `model_card.md` — full responsible-AI reflection
