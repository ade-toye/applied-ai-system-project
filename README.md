# PawPal+

## Original Project (Modules 1-3)

My original project was **PawPal+**, a Streamlit app built to help a pet owner plan daily care tasks (walks, feeding, meds, grooming, etc.). The original goal was simple: let an owner enter their pet's tasks, set a time window and priorities, and get back a daily schedule that fits everything in without conflicts. It used a rule-based scheduling algorithm (no AI needed for this part) and had one small AI feature: a button that asked an LLM to explain the finished schedule in plain English.

This README describes that same project, now extended with a real AI feature (a question-answering system) for this assignment.

**Presentation script:** [`PRESENTATION.md`](PRESENTATION.md) — a 5-7 minute walkthrough script covering the demo, architecture, and reliability evidence below.

**Video walkthrough (optional):** _not recorded — grading is based on the reproducible execution evidence in this README, per the assignment instructions. [Add a Loom link here if you record one.]_

## Title and Summary

**PawPal+: an AI-powered pet care planner.**

PawPal+ does two things:

1. Builds a daily schedule for your pet's care tasks, based on priority and available time.
2. Lets you ask plain-English questions about that schedule (like *"why is the walk before feeding?"*) and get an answer that's actually based on your real data, not a guess.

Why it matters: a lot of "AI features" are just a single API call with no safety net. This project shows the extra engineering that makes an AI feature trustworthy — grounding answers in real data instead of letting the model guess, catching failures instead of crashing, having a free fallback mode, and actually testing whether the AI gets things right.

## Architecture Overview

The full diagram is in [`diagrams/system_diagram.mmd`](diagrams/system_diagram.mmd) (a second diagram, [`diagrams/architecture.mmd`](diagrams/architecture.mmd), shows the class-level structure). In plain words, here's how a question moves through the system:

1. **Input** — You type a question into the Streamlit app. The app already knows your pets, tasks, and today's schedule.
2. **Retriever** — Instead of handing the AI *everything*, the system turns your data into small facts (like "Bugsy's walk is at 08:00, high priority") and picks out only the facts that match your question. This step is called **retrieval** — the AI never sees data that isn't relevant to what you asked.
3. **Agent** — The relevant facts get sent to Google's Gemini model, which writes the actual answer. If Gemini can't be reached (no internet, no API key, a bad key, rate limit), a guardrail catches that and switches to a free, offline mode that builds an answer from the same facts without needing the internet at all. Either way, you get an answer — the app never just crashes.
4. **Output** — The answer shows up in the app, along with a small label telling you whether it came from live Gemini or the offline fallback, plus a confidence score showing how well the retrieved facts actually matched your question.
5. **Evaluation** — Off to the side, a set of automated tests and a human-reviewed table of example questions check whether the AI is actually getting things right. What those tests find feeds back into fixing the code.

## Stretch Feature: RAG Enhancement — a second data source

The retrieval step now pulls from **two different data sources**, not just one:

1. **Your own live data** — pets, tasks, and today's schedule (unchanged from before).
2. **A general pet-care reference library** — short files in [`knowledge_base/`](knowledge_base/) with everyday care facts about dogs, cats, and pets in general (`load_reference_chunks()` in `pawpal_system.py`).

Both sources get combined into one pool before retrieval picks out what's relevant, so the AI can now answer general care questions that have nothing to do with your specific schedule — something it couldn't do before at all. Here's a real before/after, same question, same pet:

**Before** (only your own data was searchable):

> **Q:** *"How much exercise does a dog need each day?"*
> **A:** *"Here's what I found in your current pets, tasks, and schedule: Rex is a 2-year-old Lab dog. Rex's task 'Evening walk' is a exercise task lasting 30 minutes with high priority, pinned to start at 18:00."*

This isn't really an answer — it just restates Rex's own walk time, because that's all the system had access to.

**After** (with the reference library added, live Gemini mode):

> **Q:** *"How much exercise does a dog need each day?"*
> **A:** *"Most adult dogs need at least 30 to 60 minutes of physical activity each day, usually split across one or more walks. However, high-energy breeds like Border Collies or Huskies often need closer to 90 minutes a day. If you are caring for a puppy under 6 months old, they need shorter, more frequent walks to protect their developing joints. A helpful rule of thumb for puppies is about 5 minutes of walking per month of age, twice a day!"*

This is now a real, useful answer, pulled from the reference documents instead of just echoing the schedule.

One honest trade-off: the retrieval step still just matches keywords, not meaning, so a vague question can pull in facts about the wrong species too (a dog question sometimes also grabs a cat fact, since both mention "exercise" and "day"). The live Gemini step is good at filtering that noise out and only using what's actually relevant — the free offline mode is not as good at this, since it just lists whatever it retrieved rather than judging relevance itself.

## Stretch Feature: Specialized Tone (Few-Shot Prompting)

To be upfront: this app does not do real fine-tuning — there's no training data or model weights involved. What it does instead is **few-shot prompting**: showing Gemini a couple of example question-and-answer pairs written in a specific style, so it copies that pattern. The style ("PawPal voice") always: names the pet, answers in 2-3 short sentences, and ends with one short encouraging line. This lives in `PAWPAL_VOICE_EXAMPLES` in `pawpal_system.py` and is only used by `answer_question()`'s live-Gemini path (the offline fallback can't imitate a style the same way, since it just fills in a template).

Same question, same data, real output, before and after adding the style examples:

**Before** (baseline prompt, no style examples):

> **Q:** *"Tell me about Mochi's feeding schedule."*
> **A:** *"Mochi, your 4-year-old Siamese cat, has a high-priority 'Morning feed' task scheduled for 08:00. It is set for 10 minutes and is currently marked as not completed. While the provided schedule details only mention this specific 08:00 morning feeding task, general care guidelines for adult cats note that most are fed twice a day (or have their food split into smaller, more frequent portions to match natural grazing habits). If you have additional specific feeding times set up for Mochi beyond the morning feed, they aren't listed in my current information!"*

**After** (with the few-shot style examples added):

> **Q:** *"Tell me about Mochi's feeding schedule."*
> **A:** *"Mochi has a high-priority morning feed task scheduled to start right at 8:00 AM. Since Mochi is a 4-year-old adult cat, general reference guides note that most adult cats are typically fed twice a day. You are doing a wonderful job keeping up with Mochi's daily routine!"*

The difference is measurable, not just a vibe: the "after" answer is shorter, always says "Mochi," and always ends with one encouraging line — matching the demonstrated pattern every time, instead of a longer, more clinical-sounding answer that varies in structure.

## Stretch Feature: Evaluation Script

[`evaluate.py`](evaluate.py) is a standalone script (separate from the pytest suite) that runs 6 predefined questions through the real `answer_question()` pipeline and prints a pass/fail + confidence table. Run it yourself with:

```bash
python3 evaluate.py
```

Real output, run twice — once with a live Gemini connection, once with the key removed to force offline mode:

**Live Gemini: 6 of 6 passed.** Interestingly, live Gemini even handles the "pet that doesn't exist" question correctly (something the offline mode struggles with — see below), because it can actually reason about what's missing from the context instead of just filling in a template.

**Offline mode: 5 of 6 passed.** Only one case fails — asking about a pet that was never added ("Whiskers") doesn't produce an "I don't have that information" answer in offline mode. This matches the known limitation already documented in `model_card.md`, now confirmed by an automated script instead of just a manual read-through.

## Setup Instructions

You'll need Python 3.12+ installed. Then:

```bash
# 1. Get the code and go into the project folder
cd applied-ai-system-project

# 2. Create a virtual environment and install everything it needs
python -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Run the web app:**

```bash
streamlit run app.py
```

or, if you want to skip venv activation entirely and just have it work every time:

```bash
./run.sh
```

**Run the plain command-line version instead** (no web browser needed):

```bash
python3 main.py
```

**Want live AI answers instead of the free offline mode?** The app works right away with no setup — it just uses the offline fallback described above. To turn on live Gemini answers:

1. Get a free API key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
2. Copy the example env file and paste your key in:
   ```bash
   cp .env.example .env
   ```
3. Run the app as usual. It picks up the key automatically.

**Run the tests:**

```bash
python3 -m pytest tests/ -v
```

## Reproducible Execution Evidence

Everything below is copy-pasted from real, freshly-run commands — nothing here is written by hand or made up. The full, unedited log files this is drawn from are committed in [`logs/`](logs/), so anyone grading this can open the raw files directly instead of trusting my formatting.

### ✅ End-to-end system run (3 inputs)

Command (builds an owner, a pet, 3 tasks, and generates a schedule — no AI involved, this is the core system):

```bash
python3 -c "
from pawpal_system import Owner, Pet, Task, Priority, Constraint, DailyPlanner

owner = Owner(name='Toye')
bugsy = Pet(name='Bugsy', species='dog', breed='Mixed', age=3)
bugsy.add_task(Task(name='Morning Walk', category='exercise', duration_minutes=30,
                     priority=Priority.HIGH, pinned_start_time='08:00', recurring=True, frequency='daily'))
bugsy.add_task(Task(name='Feeding', category='feeding', duration_minutes=10,
                     priority=Priority.HIGH, recurring=True, frequency='daily'))
bugsy.add_task(Task(name='Grooming', category='grooming', duration_minutes=20, priority=Priority.LOW))
owner.add_pet(bugsy)

constraints = Constraint(start_time='07:00', end_time='20:00')
planner = DailyPlanner(date='2026-07-23', owner=owner, constraints=constraints)
planner.generate_plan()
print(planner.display_plan())
"
```

Real output ([`logs/01_end_to_end_scheduling.txt`](logs/01_end_to_end_scheduling.txt)):

```
Daily plan for Toye — 2026-07-23:
  07:00 — Feeding (10 min) [high]
  07:10 — Grooming (20 min) [low]
  08:00 — Morning Walk (30 min) [high]
```

Feeding and Grooming (unpinned, filled by priority) landed in the free time around Morning Walk's fixed 08:00 slot — the scheduling algorithm working correctly end to end, no AI required for this part.

### ✅ AI feature behavior (RAG) — 3 inputs, live Gemini

Real output from `AIAssistant.answer_question()` on the same schedule above, 3 different questions ([`logs/02_rag_feature_behavior.txt`](logs/02_rag_feature_behavior.txt)):

```
INPUT:  Why is feeding scheduled before the morning walk?
MODE:   live Gemini
CONFIDENCE: 0.75
OUTPUT: Bugsy has his feeding scheduled for 07:00 and his morning walk set for 08:00. However, the
provided context doesn't contain enough information to explain why his meal is scheduled before his
walk. You are doing a great job keeping track of his daily routine!
----------------------------------------------------------------------------------------------------
INPUT:  How much exercise does a dog need each day?
MODE:   live Gemini
CONFIDENCE: 0.67
OUTPUT: Most adult dogs need at least 30 to 60 minutes of physical activity each day, split across
one or more walks. For an adult dog like Bugsy, this standard daily range is a great baseline to
aim for. You are doing a fantastic job keeping your pup healthy and active!
----------------------------------------------------------------------------------------------------
INPUT:  What does Whiskers eat for breakfast?
MODE:   live Gemini
CONFIDENCE: 0.17
OUTPUT: I don't have any information in my notes about what Whiskers eats for breakfast. The
available details only include the care schedule for Bugsy. You are doing a wonderful job looking
out for your pets' needs!
----------------------------------------------------------------------------------------------------
```

What this proves, per question: (1) retrieval correctly found the two real times (07:00, 08:00) and Gemini honestly said it couldn't explain "why" from the data — no hallucinated reasoning; (2) retrieval pulled from the `knowledge_base/` reference library (RAG Enhancement) to answer a question with nothing to do with Bugsy's own schedule; (3) asking about a pet that was never added ("Whiskers") correctly got "I don't have any information" instead of a confident wrong answer. Confidence scores (0.75, 0.67, 0.17) track the actual quality of the match in each case, not a fixed number.

### ✅ Reliability / guardrail behavior

Real output from `AIAssistant._call_gemini()`'s guardrail, 3 real failure cases ([`logs/03_guardrail_behavior.txt`](logs/03_guardrail_behavior.txt)):

```
=== CASE 1: No GEMINI_API_KEY configured ===
used_gemini=False  (guardrail caught the missing key, no crash)
OUTPUT: Here's what I found in your current pets, tasks, and schedule: Bugsy is a 3-year-old Mixed
dog. Bugsy's task 'Feeding' is a feeding task lasting 10 minutes with high priority.

=== CASE 2: Invalid GEMINI_API_KEY ===
used_gemini=False  (guardrail caught the invalid key, no crash)
OUTPUT: Here's what I found in your current pets, tasks, and schedule: Bugsy is a 3-year-old Mixed
dog. Bugsy's task 'Feeding' is a feeding task lasting 10 minutes with high priority.

=== CASE 3 (unplanned — genuinely happened while gathering this evidence): real rate limit ===
2026-07-23 20:00:28,093 [WARNING] Gemini call failed (ClientError: 429 RESOURCE_EXHAUSTED — quota
exceeded for the free tier, limit 20 requests/day) — falling back to offline mode.
```

Case 3 is the strongest evidence in this whole README: the Gemini free-tier daily quota (20 requests) genuinely ran out while I was gathering these logs, from all the live testing done throughout this project. That's a real production failure, not staged — and the guardrail caught it exactly the same way as the missing-key and invalid-key cases: logged, no crash, silent fallback to a real answer.

**Automated tests** ([`logs/04_pytest_output.txt`](logs/04_pytest_output.txt)):

```
collected 16 items
...
======================== 15 passed, 1 xfailed in 0.56s =========================
```

**Evaluation script** ([`logs/05_evaluate_output.txt`](logs/05_evaluate_output.txt)) — run right after the quota above ran out, so this run itself is running in offline mode:

```
Input                                      Result Confidence Mode     Criteria
----------------------------------------------------------------------------------------------------------------------------------
What time does Rex go for a walk?          PASS   0.62       offline  Mentions Rex and 18:00
When is Mochi fed?                         PASS   0.75       offline  Mentions 08:00
How much exercise does a dog need each day PASS   0.67       offline  Uses the reference library, not just Rex's own walk time
What does Whiskers eat for breakfast?      FAIL   0.17       offline  States it doesn't have that info (known limitation, see model_card.md)
(empty string)                             PASS   0.00       offline  Handles empty input gracefully, no crash
asdkjhaskdjh random gibberish query        PASS   0.00       offline  Handles unrelated input gracefully, no crash
----------------------------------------------------------------------------------------------------------------------------------

Summary: 5 of 6 tests passed.
```

(Earlier in development, the same script scored 6 of 6 with live Gemini available — see `model_card.md`'s Reliability and Evaluation section. The one offline failure above is the same documented "pet not in data" limitation, which live Gemini resolves on its own.)

### ✅ Clear outputs for each case

Every command above prints its input and output explicitly labeled (`INPUT:`/`OUTPUT:`, or a results table with `Input`/`Result`/`Confidence` columns) — nothing is left for a reader to infer.

## Sample Interactions

These are real outputs from the running app, not made up.

**1. Asking the AI to explain a schedule (offline mode, no API key needed):**

> **Input:** Click "Explain this plan with AI" after generating a schedule with a Feeding task at 07:00 and a Morning Walk at 08:00.
>
> **Output:**
> ```
> Here's today's plan, in order:
> - At 07:00, Bugsy has 'Feeding' (10 min, high priority).
> - At 08:00, Bugsy has 'Morning Walk' (30 min, high priority).
> Tasks pinned to an exact time keep that slot no matter what. Everything else is
> filled into the remaining free time in order of priority, so high-priority
> tasks get placed before medium- or low-priority ones whenever they're
> competing for the same slot.
> ```

**2. Asking a question, live Gemini mode:**

Input:
```
Why is the walk scheduled before feeding?
```

Output:
```
Actually, according to the schedule, the walk isn't scheduled before feeding!
Feeding is scheduled first at 07:00, and Bugsy's Morning Walk is scheduled
after that at 08:00.
```

This one is worth pointing out: the question's assumption was wrong, and the AI corrected it using the real data instead of just agreeing.

**3. Asking about a pet that doesn't exist (offline mode) — showing a real limitation:**

Input (there is no pet named Whiskers):
```
What does Whiskers eat for breakfast?
```

Output:
```
Here's what I found in your current pets, tasks, and schedule: The schedule
for 2026-07-22 runs from 07:00 to 21:00, with 840 minutes available.
Scheduled for Mochi: 08:00 — Morning feed (10 min) [high]. Scheduled for
Rex: 18:00 — Evening walk (30 min) [high].
```

Instead of saying "I don't have that information," it answered with unrelated pets' data. This is a known, documented weak spot — see `model_card.md`.

## Design Decisions

**Why retrieval instead of just dumping all the data into the prompt?** With a small amount of data, you technically could just send everything every time. I built real retrieval anyway because it's the honest version of the feature: the answer changes based on what's relevant to your specific question, and it's testable — I can check whether the *right* facts got picked, separately from whether the AI *phrased* them well.

**Why keyword matching instead of a fancier AI-based search?** The amount of data per user (a few pets and tasks) is small enough that a simple keyword-overlap score works fine and needed no extra libraries. A bigger app with hundreds of documents would need real semantic search (embeddings), but that would be overkill here and would add a dependency for no real benefit.

**Why build a free offline mode at all?** Two reasons. First, cost — testing an AI feature over and over by calling a paid API adds up. Second, and more important: the offline mode made the whole retrieval pipeline testable without needing internet access or an API key, which is exactly what made the automated test suite possible.

**Why Gemini instead of another AI provider?** This assignment specifically required using the Gemini API. The app was originally built around a different provider and switched over — the switch only touched the one piece of code that calls the API; everything else (retrieval, guardrails, offline mode, tests) stayed the same, which is a good sign that the pieces were separated properly in the first place.

**Trade-off I accepted:** the offline mode can't actually reason — it can only reassemble facts it already has, not explain *why* something happened. A live AI model can reason about the "why"; a template can't. That's a real limitation, not a bug, and it's why the app makes it obvious when you're in offline mode.

## Testing Summary

**Automated tests:** `pytest tests/ -v` → **15 passed, 1 xfailed** (a test that's expected to fail right now because of a known limitation, not a hidden bug — see below).

**Human-reviewed examples:** I ran 6 real questions through the app and judged the answers by hand. **4 out of 6 passed.** The full table is in `model_card.md`.

**Evaluation script (`evaluate.py`):** running the same style of predefined questions through the real pipeline gives **6 of 6 passed with live Gemini**, and **5 of 6 passed in offline mode**. This matches the human-reviewed findings and adds an important detail: live Gemini actually handles the "asking about a pet that doesn't exist" case correctly, something the offline template mode gets wrong.

**What worked:** questions that name a specific pet, task, or time reliably get the right answer, grounded in the real schedule — and the confidence score (which measures how well the question's words matched the retrieved facts) reliably drops for weak or unrelated questions, so it's not just a made-up number.

**What didn't work:** offline mode can restate facts but can't explain *reasoning* (asking "why" gets you the facts again, not an explanation), and it doesn't reliably say "I don't know" about a pet that isn't in the data — it shows unrelated data instead. Live Gemini fixes the second problem on its own (see above), but not the first — reasoning about "why" needs an actual model, not a template. Both are documented as known limitations rather than hidden.

**What I learned:** testing an AI feature is different from testing normal code. You can't just check "did it crash" — you have to check whether the *answer* is actually right, which meant writing tests that check specific facts show up in the output, and manually judging real examples by hand. I also learned that a fluent-sounding wrong answer is more dangerous than a crash, because it's harder to notice.

## Reflection

Building this taught me that the hard part of "adding AI" isn't calling the API — that's a few lines of code. The hard part is everything around it: making sure a failure doesn't take down the whole app, making sure the AI's answer is actually based on real data instead of a guess, and having a way to check — with real tests, not just eyeballing it — whether it's actually working. It also changed how I think about problem-solving in general: build the fallback and the test first, then the "smart" part is just one swappable piece inside something that already works.

For the deeper responsible-AI reflection — my collaboration with the AI coding assistant, one helpful suggestion and one flawed one, and this system's limitations and misuse risks — see `model_card.md`.

## Portfolio

**Code:** [github.com/ade-toye/applied-ai-system-project](https://github.com/ade-toye/applied-ai-system-project)

**What this project says about me as an AI engineer:** I don't trust an AI feature just because the first version looks like it works — I go looking for where it breaks, and I build the system so it can fail without taking the user down with it. Every AI-facing piece of this project has a real fallback and a real test behind it, not just a demo path that only works when everything goes right. When I found gaps in my own earlier decisions (a guardrail that only checked one thing, an offline mode that just dumped data instead of answering), I didn't quietly patch over them — I documented what was wrong and why, including in a case where the exact failure this README warns about (a Gemini rate limit) happened for real while I was writing the evidence for it. That's the instinct I want to keep: build the safety net first, then trust the system only as far as I can actually prove it works.
