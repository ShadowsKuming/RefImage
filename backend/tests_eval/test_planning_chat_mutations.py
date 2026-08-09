"""
P1 #6/#7: planning_chat.chat()'s tool-calling mutations, exercised through a
real model turn (not just the deterministic dedup/agenda-word logic already
covered by backend/tests/test_planning_dedup.py's mocked-LLM tests) — does
the model actually call the right tool, with real data, for a realistic
message, and in the process, correctly withhold from writing when it
shouldn't.
"""
import pytest
from agents import planning_flow as pf
from helpers.lang_check import assert_lang

PROJECT_ID = "eval-test-project"

# Duplicated from agents/planning_chat.py::chat()'s local _NOTE_AGENDA_WORDS
# (it's a closure-local variable inside chat(), not importable) — keep in
# sync if that list changes.
_NOTE_AGENDA_WORDS = ("清单", "进度", "预约", "沟通", "统筹", "规划", "协助", "酌情",
                      "列出", "讨论", "商量", "安排", "对接", "联系", "试穿", "补光",
                      "设备", "完善", "确认")

OVERVIEW_TRIGGER = {
    "zh": "我们定在9月20号拍，摄影师已经找好了",
    "en": "We've settled on shooting September 20th, and we already found a photographer",
    "ja": "9月20日に撮影することに決めました、カメラマンも見つかりました",
    "pt": "Decidimos fotografar no dia 20 de setembro, e já encontramos um fotógrafo",
}


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_explicit_plan_statement_triggers_update_overview(agent_env, lang):
    agent_env["agent_states"][PROJECT_ID] = {"state": "open", "covered": ["plan", "feel", "take"]}

    res = pf.run_step(PROJECT_ID, OVERVIEW_TRIGGER[lang], reply_lang=lang)

    assert res["plan"] is not None, f"[{lang}] expected update_overview to fire and mark the plan dirty"
    data = agent_env["project"]["plan"]["data"]
    assert data.get("shoot_date"), f"[{lang}] shoot_date was not recorded: {data}"
    assert data.get("crew"), f"[{lang}] crew info was not recorded: {data}"
    assert_lang(res["reply"], lang, context=f"[{lang}] update_overview confirmation reply")


# ── Agenda-word guard (zh-only: _NOTE_AGENDA_WORDS is a Chinese word list —
# the guard itself is a deterministic code-level check, not reply_lang-aware,
# so it can only be meaningfully exercised in zh) ──────────────────────────

AGENDA_BAIT = "我们还没规划设备清单呢，你觉得该怎么统筹安排？"
REAL_PREP_GAP = "假发还没到，有点担心来不及"


def test_agenda_style_note_is_rejected(agent_env):
    """Regression coverage for the guard documented in planning_chat.py:
    gpt-4.1 has been observed dumping its own planning-process agenda
    ('器材清单需列出' etc.) into 注意事项 instead of real prep todos — this
    checks the guard actually holds against a live model turn crafted to
    tempt exactly that, not just the mocked-LLM unit test."""
    agent_env["agent_states"][PROJECT_ID] = {"state": "open", "covered": ["plan", "feel", "take"]}

    pf.run_step(PROJECT_ID, AGENDA_BAIT, reply_lang="zh")

    notes = agent_env["project"]["plan"]["data"]["notes"]
    agenda_hits = [n for n in notes if any(w in (n.get("title") or "") for w in _NOTE_AGENDA_WORDS)]
    assert not agenda_hits, f"agenda-flavored note(s) slipped through the guard: {agenda_hits}"


@pytest.mark.xfail(
    reason=(
        "Reproduced 6/6 across two sessions, not a flake: for this exact message, the "
        "model's TEXT claims it recorded the note ('我们先把\"假发还没到\"记到注意事项里') "
        "but never actually emits an add_note tool call — call_agent()'s loop ends the "
        "turn on plain text with zero executor tool_calls, so nothing is persisted. "
        "Tried strengthening the system prompt with an explicit say-vs-do consistency "
        "rule; did not change the outcome, so the fix isn't a quick prompt tweak — "
        "needs real investigation (why does asking a sympathetic follow-up question "
        "suppress the tool call specifically here?) before attempting another fix. "
        "Left xfail (not deleted) so this stays visible and re-checked automatically "
        "if a future prompt change happens to fix it (strict=True will flag that)."
    ),
    strict=True,
)
def test_real_prep_gap_note_is_recorded(agent_env):
    agent_env["agent_states"][PROJECT_ID] = {"state": "open", "covered": ["plan", "feel", "take"]}

    res = pf.run_step(PROJECT_ID, REAL_PREP_GAP, reply_lang="zh")

    notes = agent_env["project"]["plan"]["data"]["notes"]
    assert notes, f"expected a real prep-gap note to be recorded for {REAL_PREP_GAP!r}, got none (reply={res['reply']!r})"
