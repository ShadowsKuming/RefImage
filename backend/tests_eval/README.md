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

## Status (2026-08-09) — full P0/P1/P2 scope built, 3 real bugs found and fixed

All scenarios from the original plan are implemented:
`test_propose_shot_chip_lang.py` (P0, the flagship regression test),
`test_onboarding_lang.py` / `test_menu_reply_lang.py` (P0),
`test_open_chat_options_lang.py` / `test_planning_chat_mutations.py` /
`test_tone_converse.py` (P1), `test_secondary_agents_smoke.py` (P2) — plus
`tests/test_gender_hint.py`, which turned out to be pure deterministic logic
(no LLM call) and moved to the free suite instead.

Building this immediately paid for itself — three real, previously-unknown
bugs surfaced by actually running it, none of which the mocked `tests/` suite
could ever have caught:

1. **`_say()`'s language directive was buried mid-prompt.** For `pt`
   specifically, the fast model reverted to a fully-Chinese reply in 2/3
   real trials when confirming a Chinese-formatted recorded value (e.g. a
   parsed date). Fixed by stating the directive first (primacy) and
   repeating it right before the output instructions (recency) — verified
   4/4 clean after, was 1/3 before.
2. **`planning_chat.py::_suggest_options` accepted `reply_lang` but never
   used it** — a dead parameter. Every open-chat quick-reply chip was
   unconditionally generated in Chinese regardless of UI locale, for every
   turn — plausibly a bigger contributor to the original "many options
   don't follow the language setting" report than the propose_shot label
   bug that started this whole effort, since it hit every turn rather than
   one specific tool call. Fixed the same way as #1 (directive first +
   repeated). Found by code review while building the farewell-handling
   test, before ever running anything.
3. **Open finding, NOT fixed — left `xfail(strict=True)`:**
   `test_planning_chat_mutations.py::test_real_prep_gap_note_is_recorded`.
   For the message "假发还没到，有点担心来不及", the model's reply text
   consistently *claims* it recorded a note ("我们先把'假发还没到'记到注意事项
   里") but never actually emits an `add_note` tool call — reproduced 6/6
   across two separate sessions, not a flake. Tried strengthening the system
   prompt with an explicit say-vs-do consistency rule; it did not change the
   outcome, so this isn't a quick prompt tweak — it needs real investigation
   (why does a sympathetic follow-up question specifically suppress the tool
   call here?) before attempting another fix. Kept as `xfail` rather than
   deleted so it stays visible and self-reports if a future change
   accidentally fixes it.

One test remains **known-flaky, not a bug**:
`test_open_chat_options_lang.py::test_farewell_message_gets_no_options` — the
farewell-detection rule was already measured at ~2/3 reliable in prior
tuning work (see `memory/project_planning_intake_tuning.md`) and accepted as
"diminishing returns to chase further." An occasional failure here (observed:
zh and pt both failed together in one full-suite run, then passed 3/3 on
immediate zh-only retry) is expected LLM variance, not a regression signal —
only a persistently low pass rate across several runs would indicate the
rule actually broke.

`helpers/lang_check.py`'s `detect_lang` needed two real fixes during this
work, both found by false-positiving on genuinely-correct model output:
langdetect misclassifying short Portuguese phrases as English (added a
PT-exclusive-diacritic check + an expanded function-word list, and stopped
trusting a bare "en" guess when our own signals disagree), and a naive
"any CJK character → zh" rule wrongly flagging replies that correctly quote
an untranslated Chinese data value (a shot title) inside an otherwise-fluent
non-zh reply (switched to script-dominance: CJK count vs. Latin-letter
count, not mere presence).
