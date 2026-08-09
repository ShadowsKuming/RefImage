"""
Shared fixtures for the real-API planning-agent eval suite. See README.md
for what this directory is and when to run it.

These tests hit real LLM APIs on purpose (that's the point — behavior can't
be evaluated through a mock). What they DON'T do is touch real disk/project
data: every storage-touching function that planning_flow.py/planning_chat.py
call is monkeypatched to in-memory state, mirroring the style already used
in tests/test_finalize_flow.py — just applied at the `services.*` module
level (not just via `agents.planning_flow`'s own reference to it), since
planning_chat.py imports the same service modules independently and calls
several of them unconditionally while building its system prompt
(load_wardrobe/load_moments/load_plan_data run every turn, not just from
tool executors).
"""
import pytest
from services import agent_state_service, moments_service, plan_service, project_service, wardrobe_service


def pytest_addoption(parser):
    parser.addoption("--judge", action="store_true", default=False,
                      help="Run @pytest.mark.judge scenarios (extra real API calls; see README.md)")


def pytest_configure(config):
    config.addinivalue_line("markers", "judge: opt-in LLM-as-judge scenario, run with --judge")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--judge"):
        return
    skip_judge = pytest.mark.skip(reason="LLM-judge scenario — opt in with --judge")
    for item in items:
        if "judge" in item.keywords:
            item.add_marker(skip_judge)


def make_project(**overrides) -> dict:
    """A minimal but realistic canned project for driving the planning
    agents. Character is a real, well-known IP (Bocchi the Rock!) so the
    model's own persona knowledge doesn't need extra grounding to produce a
    natural, in-character reply."""
    project = {
        "project_id": "eval-test-project",
        "character_data": {
            "character": "波奇酱",
            "characterBackground": {
                "personality": {"surface": "极度怕生、社恐", "inner": "渴望被认可、热爱音乐"},
                "iconic_moments": ["文化祭吉他独奏"],
                "behavior": {"habits": ["随身带吉他"]},
                "emotional_range": {"baseline": "紧张、缩着肩膀"},
            },
        },
        "series": "孤独摇滚！",
        "world": {"worldSetting": {
            "tone": {"visual": "清新日常", "emotion": "温暖治愈"},
            "iconic_settings": ["部室", "文化祭舞台"],
        }},
        "visual_spec": {"zh": "粉色长发，害羞低头，卡通牙套配色"},
        "shots": [],
        "plan": {"chat_history": [], "data": plan_service._default_plan_data()},
    }
    project.update(overrides)
    return project


@pytest.fixture
def agent_env(monkeypatch):
    """Wires every disk-touching call reachable from run_step()/chat() to
    in-memory state. Returns a dict:
        project      — the canned project (mutate .shots/.plan/.chat_history
                        before calling run_step to set up scenario state)
        agent_states — {project_id: state_dict}, backs agent_state_service
        saved_history — list of history snapshots passed to save_chat_history
    """
    project = make_project()
    agent_states: dict[str, dict] = {}
    saved_history: list[list[dict]] = []

    monkeypatch.setattr(project_service, "get_project", lambda pid: project)
    monkeypatch.setattr(project_service, "save_chat_history", lambda pid, h: saved_history.append(list(h)))
    monkeypatch.setattr(agent_state_service, "load_state", lambda pid: agent_states.get(pid, {}))
    monkeypatch.setattr(agent_state_service, "save_state", lambda pid, st: agent_states.__setitem__(pid, st))

    monkeypatch.setattr(plan_service, "load_plan_data", lambda pid: project["plan"]["data"])
    monkeypatch.setattr(plan_service, "update_overview",
                        lambda pid, **kw: project["plan"]["data"].update({k: v for k, v in kw.items() if v is not None}))

    def _add_note(pid, **kw):
        item = {"id": f"note_eval_{len(project['plan']['data']['notes'])}", "title": kw.get("title"),
                "desc": kw.get("desc"), "phase": kw.get("phase", "pre"), "priority": kw.get("priority", "mid")}
        project["plan"]["data"]["notes"].append(item)
        return item
    monkeypatch.setattr(plan_service, "add_note", _add_note)
    monkeypatch.setattr(plan_service, "remove_note", lambda pid, iid: True)

    def _add_equipment(pid, **kw):
        item = {"id": f"equip_eval_{len(project['plan']['data']['equipment'])}", **kw}
        project["plan"]["data"]["equipment"].append(item)
        return item
    monkeypatch.setattr(plan_service, "add_equipment", _add_equipment)
    monkeypatch.setattr(plan_service, "remove_equipment", lambda pid, iid: True)

    monkeypatch.setattr(wardrobe_service, "load_wardrobe", lambda pid: wardrobe_service._default_wardrobe())
    monkeypatch.setattr(wardrobe_service, "add_costume", lambda pid, **kw: {"id": "cos_eval", **kw})
    monkeypatch.setattr(wardrobe_service, "add_prop", lambda pid, **kw: {"id": "prop_eval", **kw})
    monkeypatch.setattr(wardrobe_service, "remove_item", lambda pid, iid: True)

    monkeypatch.setattr(moments_service, "load_moments", lambda pid, cid: {"moments": []})
    monkeypatch.setattr(moments_service, "add_moment", lambda pid, cid, **kw: {"id": "mom_eval", **kw})
    monkeypatch.setattr(moments_service, "remove_moment", lambda pid, cid, iid: True)

    return {"project": project, "agent_states": agent_states, "saved_history": saved_history}


def set_state(agent_env: dict, project_id: str, **state) -> None:
    """Seed agent_state_service's in-memory store so run_step() starts from
    a specific state/covered-topics/etc. instead of a brand-new project."""
    agent_env["agent_states"][project_id] = state
