"""
_detect_gender/_gender_hint (agents/planning_flow.py) are pure deterministic
logic — no LLM call — so they belong here, not in tests_eval/. Pinning
correct pronoun/word selection across all 4 languages.
"""
import pytest
from agents.planning_flow import _detect_gender, _gender_hint

FEMALE_PROJECT = {"visual_spec": {"zh": "妆容：女性，长发", "en": "makeup: female, long hair"}}
MALE_PROJECT = {"visual_spec": {"zh": "妆容：男性，短发", "en": "makeup: male, short hair"}}
UNKNOWN_PROJECT = {"visual_spec": {"zh": "长发，眼镜", "en": "long hair, glasses"}}


def test_detect_gender_female():
    assert _detect_gender(FEMALE_PROJECT) == "female"


def test_detect_gender_male():
    assert _detect_gender(MALE_PROJECT) == "male"


def test_detect_gender_unknown_returns_none():
    assert _detect_gender(UNKNOWN_PROJECT) is None


def test_gender_hint_empty_when_unknown():
    assert _gender_hint(UNKNOWN_PROJECT, "角色", "zh") == ""


@pytest.mark.parametrize("lang,word,pron", [
    ("zh", "女生", "她"), ("en", "female", "she/her"), ("ja", "女性", "彼女"), ("pt", "menina", "ela"),
])
def test_gender_hint_female_pronoun_per_language(lang, word, pron):
    hint = _gender_hint(FEMALE_PROJECT, "波奇酱", lang)
    assert word in hint and pron in hint, f"[{lang}] expected {word!r}/{pron!r} in hint: {hint!r}"


@pytest.mark.parametrize("lang,word,pron", [
    ("zh", "男生", "他"), ("en", "male", "he/him"), ("ja", "男性", "彼"), ("pt", "menino", "ele"),
])
def test_gender_hint_male_pronoun_per_language(lang, word, pron):
    hint = _gender_hint(MALE_PROJECT, "角色", lang)
    assert word in hint and pron in hint, f"[{lang}] expected {word!r}/{pron!r} in hint: {hint!r}"


def test_gender_hint_falls_back_to_zh_for_unknown_lang():
    hint = _gender_hint(FEMALE_PROJECT, "角色", "fr")
    assert "女生" in hint and "她" in hint
