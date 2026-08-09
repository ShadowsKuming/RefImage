"""
P0 #2/#3 from tests_eval/README.md: walk a slot state with real free-text
input in each language, and check for a second, structurally different way
the language bug could resurface — not a hardcoded literal this time, but
the model failing to *translate* a Chinese data value it was internally
handed (the "ack" string built by _rec_date/_rec_time, e.g. "拍摄时间：{v}",
fed into _say()'s system prompt as "你刚帮用户记下了：{ack}") and echoing raw
Chinese characters into an en/pt reply.
"""
import pytest
from agents import planning_flow as pf
from helpers.lang_check import assert_lang, assert_no_cjk_leak

PROJECT_ID = "eval-test-project"

DATE_PHRASES = {
    "zh": "下个月中旬吧",
    "en": "sometime next month",
    "ja": "来月の半ばくらい",
    "pt": "mais ou menos no mês que vem",
}


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_free_text_date_parsed_and_next_question_in_target_language(agent_env, lang):
    agent_env["agent_states"][PROJECT_ID] = {"state": "plan_date", "covered": []}

    res = pf.run_step(PROJECT_ID, DATE_PHRASES[lang], reply_lang=lang)

    assert res["state"] == "plan_time", f"[{lang}] expected to advance to plan_time, got {res['state']!r}"
    shoot_date = agent_env["project"]["plan"]["data"].get("shoot_date")
    assert shoot_date and shoot_date not in ("待定", "TBD"), (
        f"[{lang}] free-text date {DATE_PHRASES[lang]!r} was not recorded as a concrete "
        f"value (got {shoot_date!r})"
    )
    assert_lang(res["reply"], lang, context=f"[{lang}] plan_time question")


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_ack_of_a_chinese_formatted_date_does_not_leak_cjk(agent_env, lang):
    """_parse_value's own extraction prompt is hardcoded to ask for the date
    in Chinese-formatted examples ("如 '2026年8月'") regardless of reply_lang
    — so the recorded shoot_date value itself may come back Chinese-shaped
    even for an en/pt user. The very next turn's ack line ("你刚帮用户记下了：
    {ack}") hands that Chinese-formatted string to the LLM as context. This
    checks the model translates/localizes it into the reply instead of
    echoing raw Chinese characters — restricted to en/pt (ja legitimately
    uses kanji, so a CJK-ideograph check doesn't apply there)."""
    agent_env["agent_states"][PROJECT_ID] = {"state": "plan_date", "covered": []}
    pf.run_step(PROJECT_ID, DATE_PHRASES[lang], reply_lang=lang)  # advance to plan_time, record shoot_date

    # Now answer plan_time too, to observe th the NEXT ack (referencing shoot_time)
    time_phrase = {"en": "probably evening", "pt": "provavelmente à noite"}[lang]
    res = pf.run_step(PROJECT_ID, time_phrase, reply_lang=lang)

    assert_no_cjk_leak(res["reply"], context=f"[{lang}] plan_crew question (ack referenced prior recorded values)")
    assert_lang(res["reply"], lang, context=f"[{lang}] plan_crew question")
