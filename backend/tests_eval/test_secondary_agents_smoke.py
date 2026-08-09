"""
P2: character_chat.py/shot_chat.py use the same _LANG_NAMES/_LANG-dict
reply_lang pattern as the primary planning agents. Smoke coverage only (one
representative turn, 4 languages, reply-language check) — the user
explicitly asked to weight effort toward the planning agents, not rebuild
full scripted flows for these two.
"""
import pytest
from agents import character_chat, shot_chat
from helpers.lang_check import assert_lang

CHAR_CHAT_TURN = {
    "zh": "对，就是这个角色，我们开始吧",
    "en": "Yes, that's the character, let's get started",
    "ja": "はい、そのキャラクターです、始めましょう",
    "pt": "Sim, é esse personagem, vamos começar",
}

SHOT = {"title": "部室里弹吉他", "mood": "", "description": ""}
PROJECT = {
    "character_data": {
        "character": "波奇酱",
        "characterBackground": {
            "personality": {"surface": "极度怕生、社恐", "inner": "渴望被认可、热爱音乐"},
        },
    },
    "series": "孤独摇滚！",
    "world": {"worldSetting": {}},
    "visual_spec": {"zh": "粉色长发，害羞低头"},
}

SHOT_CHAT_TURN = {
    "zh": "我想拍她安静地坐在窗边看风景的画面",
    "en": "I want to shoot her quietly sitting by the window looking at the scenery",
    "ja": "窓際で静かに景色を眺めている場面を撮りたいです",
    "pt": "Quero fotografá-la sentada tranquilamente perto da janela olhando a paisagem",
}


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_character_chat_reply_in_target_language(lang):
    res = character_chat.chat(
        CHAR_CHAT_TURN[lang], history=[], visual_spec="pink long hair, shy expression",
        current_profile=None, session_id="eval-smoke", reply_lang=lang,
    )
    assert_lang(res["reply"], lang, context=f"[{lang}] character_chat reply")


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_shot_chat_reply_in_target_language(lang):
    res = shot_chat.chat(SHOT_CHAT_TURN[lang], history=[], project=PROJECT, shot=SHOT, reply_lang=lang)
    assert_lang(res["reply"], lang, context=f"[{lang}] shot_chat reply")
