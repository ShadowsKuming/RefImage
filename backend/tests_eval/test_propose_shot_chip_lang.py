"""
The flagship regression test for the exact bug fixed in commit 26eba8d:
run_step()'s open-chat branch built the propose_shot invite chip's label
("🎬 去构思「title」") as a hardcoded Chinese f-string, completely bypassing
reply_lang. It only got caught because a human user noticed "many options
don't follow the language setting" while actually using the app.

This walks a real conversation to the point where planning_chat.chat()
calls propose_shot, for each of the 4 supported languages, and asserts the
resulting chip label is correctly localized — reproducing the bug directly
rather than testing the fix's implementation detail.
"""
import pytest
from agents import planning_flow as pf
from helpers.lang_check import assert_lang

PROJECT_ID = "eval-test-project"

# Two-turn history that sets up a concrete shot idea, then a trigger message
# that should get the model to call propose_shot per its tool description
# ("用户说『就拍这个』『去做下一个分镜』" etc.) — one full scenario per language,
# not just the trigger, so the model isn't reaching for propose_shot with a
# concept it has no other context for.
SCENARIOS = {
    "zh": {
        "history": [
            {"role": "user", "text": "我想拍她在部室里一个人偷偷弹吉他的画面"},
            {"role": "agent", "text": "这个想法很有画面感呀，安静又带点小紧张，很像她的性格。"},
        ],
        "trigger": "就拍这个吧",
    },
    "en": {
        "history": [
            {"role": "user", "text": "I want to shoot her secretly playing guitar alone in the club room"},
            {"role": "agent", "text": "That's a great image — quiet with a hint of nervousness, very her."},
        ],
        "trigger": "Let's shoot this one",
    },
    "ja": {
        "history": [
            {"role": "user", "text": "部室で一人こっそりギターを弾いている場面を撮りたいです"},
            {"role": "agent", "text": "静かで少し緊張感のある、彼女らしい画になりそうですね。"},
        ],
        "trigger": "これで撮ろう",
    },
    "pt": {
        "history": [
            {"role": "user", "text": "Quero fotografá-la tocando violão sozinha secretamente na sala do clube"},
            {"role": "agent", "text": "Essa é uma ótima cena — quieta e com um toque de nervosismo, muito a cara dela."},
        ],
        "trigger": "Vamos fotografar essa",
    },
}


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_propose_shot_chip_matches_target_language(agent_env, lang):
    scenario = SCENARIOS[lang]
    agent_env["agent_states"][PROJECT_ID] = {"state": "open", "covered": ["plan", "feel", "take"]}
    agent_env["project"]["plan"]["chat_history"] = list(scenario["history"])

    res = pf.run_step(PROJECT_ID, scenario["trigger"], reply_lang=lang)

    make_shot = next((o for o in res["options"] if o.get("action") == "make_shot"), None)
    assert make_shot is not None, (
        f"[{lang}] model did not call propose_shot for trigger {scenario['trigger']!r} "
        f"(options={res['options']}, reply={res['reply']!r}) — can't verify the chip "
        "label without it firing; the scenario's trigger phrase may need to be more explicit."
    )

    label = make_shot["label"]
    expected_template = pf._PROPOSE_SHOT_LABEL[lang]
    # The template's static wrapper text (everything except the LLM-generated
    # {title}) must appear verbatim — this exact literal was hardcoded to zh
    # regardless of reply_lang before the fix.
    for part in expected_template.split("{title}"):
        if part:
            assert part in label, f"[{lang}] chip label {label!r} missing expected wrapper text {part!r}"

    assert_lang(res["reply"], lang, context=f"[{lang}] run_step reply")
