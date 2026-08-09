"""
P0 #4: _menu_reply/_midstage/_finalize_prompt all call tools.llm.call()
directly (plain text, no forced tool, no fast-model override) — a different
code path from _say()/_converse(), so it needs its own coverage rather than
assuming the same reply_lang wiring behaves identically.
"""
import pytest
from agents import planning_flow as pf
from helpers.lang_check import assert_lang

PROJECT_ID = "eval-test-project"


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_midstage_resume_reply_in_target_language(agent_env, lang):
    """__resume on a project that already has shots -> _resume() -> _midstage(),
    which calls tools.llm.call() directly."""
    agent_env["project"]["shots"] = [{"shot_id": "s1", "title": "部室弹吉他", "completed": True}]
    agent_env["agent_states"][PROJECT_ID] = {}

    res = pf.run_step(PROJECT_ID, "__resume", reply_lang=lang)

    assert res["reply"], f"[{lang}] expected a non-empty midstage greeting"
    assert_lang(res["reply"], lang, context=f"[{lang}] __resume midstage reply")


@pytest.mark.parametrize("lang", ["zh", "en", "ja", "pt"])
def test_handbook_finalize_prompt_reply_in_target_language(agent_env, lang):
    """__handbook on a project with undetermined plan fields (default empty
    shoot_date/crew) -> _finalize_prompt(), which calls _menu_reply()."""
    agent_env["agent_states"][PROJECT_ID] = {}

    res = pf.run_step(PROJECT_ID, "__handbook", reply_lang=lang)

    assert res["state"] == "finalize", f"[{lang}] expected the finalize gate to open, got {res['state']!r}"
    assert res["reply"], f"[{lang}] expected a non-empty finalize prompt"
    assert_lang(res["reply"], lang, context=f"[{lang}] __handbook finalize prompt")
