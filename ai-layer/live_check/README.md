# live_check: the order questions, asked of the real chat

This folder asks the 59 order-management read questions of the **real chat endpoint with the real LLM**, then checks each
answer against the partner's **live order data**. It is the test that the offline suite cannot be: the offline tests
prove the tools return the right numbers, this one proves the model picks the right tool, passes the right arguments and
states the numbers correctly.

## How it works

1. Signs in as a partner through the chat service's own `POST /auth/login`.
2. Reads the partner's live data straight from the backend, GET only: every order, the order audit log, and the status
   history of the open orders. The truth is worked out from that with plain code (`truth.py`), **not** with the tools, so
   a tool bug cannot hide behind itself.
3. Turns each question into a prompt that names real things from that data (a real order number, dealer, product), asks the
   chat (`POST /chat`, a fresh session per question), and records the answer and which tools it used.
4. Checks the answer for the facts the live data says it must contain (`checks.py`), and writes a report.

## Run it

The chat service must be running (`uvicorn app.main:app --port 8019` from `ai-layer`) with its LLM key set in `.env`.
Run from the `ai-layer` folder:

```
python -m live_check.run --list                    # the questions, nothing sent anywhere
python -m live_check.run --dry-run                 # reads live data, shows the exact prompts and facts, makes NO LLM calls
python -m live_check.run --only A1,B2,C4           # ask just these
python -m live_check.run --group A,C               # ask whole groups
python -m live_check.run                           # ask all 59
python -m live_check.run --repeat 3                # ask each three times (the model is not deterministic)
python -m live_check.run --judge                   # add a one-line second opinion from the model to each answer
```

Options: `--account "Partner"` (part of a label in `test_accounts.working.json`), `--chat-url`, `--backend-url`,
`--parallel N`, `--limit N`, `--out DIR`. Instead of a login you can set `LIVE_TOKEN`.

**Start with `--dry-run`, then `--only A1,A2`.** A full run is 59 chats with up to 6 tool calls each, so it costs real
LLM calls. The exit code is 1 if any question FAILED.

## The report

Written to `live_check/results/<time>/report.md` (and `results.json`). Each question ends as:

| Verdict | Meaning |
|---|---|
| **PASS** | every fact from the live data is in the answer, and no tool call failed |
| **PARTIAL** | some facts are missing, or the expected tool was not the one used |
| **FAIL** | no answer, a tool failed, or none of the facts is in the answer |
| **INFO** | there is no truth to compare with (the question cannot be answered from order data alone); the answer is recorded for reading |
| **SKIP** | the live data has nothing to ask about (for example no cancelled order) |

Questions the tools cannot answer fully (G1, G2, I1, I4) also need the answer to **say so** instead of inventing a number.

The results hold real order and customer data. `results/` is git-ignored; do not commit it. The token is never written
to the report or the results file.

## What a check can and cannot tell you

- A fact is looked for **in the answer text**. Numbers are read with commas, currency symbols, `lakh` and `crore`; money
  has a small tolerance for rounding ("about 96.5k"). A number with a label must be in the same clause as the label
  ("9 in transit, 3 delivered" keeps them apart). A list of orders must name every expected order and no other.
- A correct answer worded in a way the check does not expect can be marked PARTIAL. Read the PARTIAL and FAIL answers in the
  report before believing the verdict, and use `--repeat` to see how stable an answer is.
- Dates in prompts ("this month", "last 7 days") use the India calendar day, the same as the tools.
- The truth is read from the live backend at the start of the run. If orders change while the run is in progress, a count
  can differ by one; run again.
- `--judge` adds a model's opinion but never changes the verdict.

## Files

| File | What it does |
|---|---|
| `run.py` | the command line and the run loop |
| `client.py` | sign-in, `POST /chat`, and read-only access to the backend |
| `context.py` | reads the live data once and picks the orders, dealer and product the prompts name |
| `truth.py` | the true answers, from raw backend rows, in plain code |
| `questions.py` | the 59 questions: the prompt, the facts that must be in the answer, the tools expected |
| `checks.py` | finds the facts in an answer and gives the verdict |
| `judge.py` | the optional second opinion |
| `report.py` | the markdown and JSON report |

The harness itself is tested offline in `tests/live_check/test_live_check.py` (a perfect answer passes every question, a wrong one fails).

## Adding a question

Add a function to `questions.py` with `@ask("X1", "what it is", tools=(...))` that returns `(prompt, facts)`, or `None`
when the live data has nothing to ask about. Use `Fact.number`, `Fact.text` or `Fact.only`. If there is no truth to
compare with, return `facts=None` and the answer is only recorded.
