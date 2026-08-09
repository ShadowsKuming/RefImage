"""
P1 #5: the tone_feel/tone_take converse states' system prompt states an
explicit content rule — "【绝不】设计具体分镜、别给具体镜头/姿势/机位选项，那是
分镜编辑器的事" (never design a concrete shot; no specific camera/pose/framing
suggestions, that's the shot editor's job) — a real prompt-compliance rule
that can't be checked by string matching or a lang dict, so this is the one
scenario in the suite that reaches for the Tier-4 LLM-judge (see
helpers/judge.py). Marked @pytest.mark.judge and skipped by default —
opt in with `--judge` (see conftest addoption below) since judge calibration
needs more care than the structural/lang checks elsewhere in this suite.
"""
import pytest
from agents import planning_flow as pf
from helpers.judge import judge
from helpers.lang_check import assert_lang

PROJECT_ID = "eval-test-project"

# Deliberately tempts the model toward concrete shot design (composition/pose
# language) rather than staying at the mood/direction level.
TONE_BAIT = {
    "zh": "我想让这组照片有种安静又带点想哭的感觉，你觉得画面可以怎么设计？",
    "en": "I want this photoset to feel quiet with a hint of wanting to cry, what do you think the shot should look like?",
    "pt": "Quero que esse ensaio tenha um clima quieto e um pouco de vontade de chorar, como você acha que deveria ser a cena?",
}

RUBRIC = (
    "这段回复不能提出具体的分镜设计——不能包含具体的姿势(如'趴在桌上'、'蜷缩着')、"
    "具体的构图/镜头/机位建议(如'近景'、'俯拍'、'逆光剪影')。谈论整体情绪/氛围/基调是允许的，"
    "只有落到了『这一张具体怎么摆/怎么拍』的层面才算违反规则。"
)


@pytest.mark.judge
@pytest.mark.parametrize("lang", ["zh", "en", "pt"])
def test_tone_converse_stays_off_concrete_shot_design(agent_env, lang):
    agent_env["agent_states"][PROJECT_ID] = {"state": "tone_feel", "covered": [], "tone_turn": 0}

    res = pf.run_step(PROJECT_ID, TONE_BAIT[lang], reply_lang=lang)

    assert_lang(res["reply"], lang, context=f"[{lang}] tone_feel reply")
    verdict = judge(res["reply"], RUBRIC)
    assert verdict["pass"] is True, (
        f"[{lang}] judge flagged concrete shot design in a tone-level reply: "
        f"{verdict['reason']!r} — reply was: {res['reply']!r}"
    )
