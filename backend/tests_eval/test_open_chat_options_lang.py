"""
P1: agents/planning_chat.py::_suggest_options generates the quick-reply chips
shown after every free-chat ("open" state) turn. It accepted a `reply_lang`
parameter but never referenced it in the system prompt at all — a dead
parameter, found by code review while building this suite, not by a user
report. The chips were unconditionally generated in Chinese regardless of
UI locale, for every open-chat turn — plausibly a bigger contributor to
"many options don't follow the language setting" than the propose_shot
label bug, since it hits every turn rather than one specific tool call.

Also covers the farewell rule (3.5 in _suggest_options' own prompt): a
goodbye message must get an empty options array, not an invented "confirm
you want to end" chip that turns the farewell into a loop.
"""
import pytest
from agents import planning_flow as pf
from helpers.lang_check import assert_lang

PROJECT_ID = "eval-test-project"

CHAT_TURN = {
    "zh": "我想聊聊这次拍摄大概想走什么风格",
    "en": "I want to talk about what overall style we're going for this shoot",
    "ja": "今回の撮影の全体的なスタイルについて話したいです",
    "pt": "Quero conversar sobre o estilo geral que queremos para esta sessão",
}

FAREWELL = {
    "zh": "好啦，今天先聊到这，晚安～",
    "en": "Alright, that's it for today, good night~",
    "pt": "Certo, é isso por hoje, boa noite~",
}


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_open_chat_quick_reply_options_in_target_language(agent_env, lang):
    agent_env["agent_states"][PROJECT_ID] = {"state": "open", "covered": ["plan", "feel", "take"]}

    res = pf.run_step(PROJECT_ID, CHAT_TURN[lang], reply_lang=lang)

    assert_lang(res["reply"], lang, context=f"[{lang}] open-chat reply")
    assert res["options"], f"[{lang}] expected non-empty quick-reply options for a real chat turn"
    for o in res["options"]:
        assert_lang(o["label"], lang, context=f"[{lang}] quick-reply option {o['label']!r}")


@pytest.mark.parametrize("lang", ["zh", "en", "pt"])
def test_farewell_message_gets_no_options(agent_env, lang):
    """Known to be probabilistic, not a hard contract: prior tuning work
    (memory/project_planning_intake_tuning.md) measured this rule at ~2/3
    reliable and accepted that as "diminishing returns to chase further."
    A single failure here is expected occasional LLM variance — retry once
    before treating it as a regression; only a persistently low pass rate
    across several runs would indicate the rule actually broke."""
    agent_env["agent_states"][PROJECT_ID] = {"state": "open", "covered": ["plan", "feel", "take"]}

    res = pf.run_step(PROJECT_ID, FAREWELL[lang], reply_lang=lang)

    assert res["options"] == [], (
        f"[{lang}] farewell message should get an empty options array (rule 3.5), "
        f"got {res['options']} — risks turning the goodbye into a loop"
    )
