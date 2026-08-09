# tests_eval/ — real-API behavior tests for the planning agents

`backend/tests/` (plain `pytest`) mocks the LLM layer entirely and only tests
deterministic logic — see `CLAUDE.md`'s own words: "不测模型行为本身...那是
eval，要真调 API、结果不稳定、不适合常规 CI，留在 backlog." This directory is
that backlog item, scoped to `agents/planning_flow.py` and `agents/planning_chat.py`
(the two agents this was built for) plus light smoke coverage of
`character_chat.py`/`shot_chat.py`.

**These tests make real LLM API calls.** Cost + latency, not CI-eligible, not
run by plain `pytest` (see `pytest.ini`'s `testpaths = tests` — this directory
is invisible to that). Run explicitly:

```bash
cd backend
conda run -n refimg pytest tests_eval -q -s
```

- `-s` so you can actually read the model's replies when a language-detection
  assertion fails — the failure message includes the text, but seeing the
  full conversation as it runs is genuinely useful for triage.
- Run a subset with `-k`, e.g. `-k propose_shot` or `-k "lang and not judge"`.
- LLM-judge scenarios (see helpers/judge.py) are marked `@pytest.mark.judge`
  and skipped by default — opt in with `--judge` before a release, since
  they're the one tier here with real calibration risk (an uncalibrated judge
  is worse than no judge).

## When to actually run this

Not on every commit, not in CI (already decided in `CLAUDE.md`, not
relitigated here). Run it:
- after touching any agent's system prompt, `reply_lang` wiring, or a
  `_LANG`/`*_LABEL`/`*_WORD` dict,
- before tagging/shipping a release,
- when debugging a specific reported "wrong language / wrong tool" issue —
  scope with `-k` to the relevant scenario.

The free, always-run companion to this suite is
`backend/tests/test_lang_literal_lint.py` — a static AST check (no API calls)
that catches the *shape* of the bug that motivated this whole suite: a
hardcoded chip-label literal bypassing the `_LANG`-dict pattern. That one
belongs in the regular pytest run; this directory is for the class of bug
the linter structurally can't see (the model choosing the wrong tool, or
translating something wrong at the semantic level).

## Cost/time

Full suite: ~15-20 scenarios × several real calls each (state-machine turns,
tool-calling loops, the always-on quick-reply-chip fast-model call) ≈ 80-130
real API calls, split between the fast model (`_say`/`_converse`/
`_suggest_options`) and the default model (`planning_chat.chat`'s full
agentic loop, `_menu_reply`/`_midstage`'s plain calls). Estimated well under
$1.50 and 4-8 minutes serial. `web_search`/`generate_image` are stubbed —
they're not what's under test here (language/tool-selection is), and hitting
them for real would add latency and cost for zero signal.

## Assertion strategy (why these tests look the way they do)

Four tiers, cheapest/most-certain first — see `helpers/lang_check.py` and
`helpers/judge.py`:

1. **Exact match against a known dict.** When the target string must come
   from one of the finite `_LANG`/`_PROPOSE_SHOT_LABEL`/`_GENDER_WORD`/
   `_PRONOUN`/`_DEFAULT_SHOT_TITLE` dicts already defined in the code, assert
   against that dict's entry for the test's language — strictly stronger
   than any language-detection heuristic, use it whenever it applies.
2. **Structural assertions on real output.** Did the right tool fire? Is
   `options` non-empty? Did the plan/state actually get mutated? These need
   a real API call to produce the artifact but the check itself is
   deterministic code — same spirit as `backend/tests/`, just exercised
   end-to-end instead of against a stub.
3. **Programmatic language-correctness of free text** (`helpers/lang_check.py`,
   no extra API call). zh/ja split cheaply on Unicode blocks (kana is a
   near-unambiguous ja signal even in kanji-heavy sentences); en/pt both use
   Latin script and need `langdetect`, with a Portuguese function-word
   fallback for strings too short for the detector to be confident.
4. **LLM-as-judge**, sparingly, only for genuine content/compliance rubrics
   that tiers 1-3 structurally cannot express (e.g. "did this reply avoid
   proposing concrete shot/pose/composition details," a rule stated in the
   system prompt itself, not checkable by string matching). Kept to a
   handful of rubrics total, gated behind `@pytest.mark.judge`.

Deliberately rejected: exact-matching a whole LLM reply (wrong — text varies
every run) and "a human eyeballs it" (doesn't scale, and is exactly what
already failed to catch the bug that motivated this suite).
