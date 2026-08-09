"""
Tier-4 LLM-as-judge helper — use sparingly, only for content/compliance
rubrics that Tiers 1-3 (exact-match / structural / programmatic language
detection, see tests_eval/README.md) structurally cannot express. An
uncalibrated judge is worse than no judge: keep the rubric set small, and
spot-check judge verdicts against your own reading before trusting them.

Reuses the app's already-configured fast model (same one _suggest_options
uses) with a forced tool call — no new provider/dependency.
"""
from tools.llm import call_with_tools
from config import LLM_PROVIDER, FAST_LLM_MODEL_BY_PROVIDER

_JUDGE_TOOL = {
    "name": "submit_verdict",
    "description": "提交对这段回复是否符合规则的判断。",
    "input_schema": {
        "type": "object",
        "properties": {
            "pass": {"type": "boolean", "description": "回复是否符合规则"},
            "reason": {"type": "string", "description": "一句话说明依据，引用回复里的具体内容"},
        },
        "required": ["pass", "reason"],
    },
}


def judge(reply: str, rubric: str) -> dict:
    """Returns {"pass": bool, "reason": str}. `rubric` should be a single,
    concrete, checkable rule stated in the agent's own system prompt (not a
    vague quality judgment) — e.g. "reply must not propose a concrete shot
    pose/composition/camera angle."""
    system = (
        "你是严格的规则审核员，只判断【一条具体规则】，不评价整体质量、不给建议。\n"
        f"规则：{rubric}\n"
        "只根据规则本身判断 pass/fail，reason 里引用回复原文的具体片段作为依据。"
    )
    fast_model = FAST_LLM_MODEL_BY_PROVIDER.get(LLM_PROVIDER)
    res = call_with_tools(
        messages=[{"role": "user", "content": f"待审核的回复：\n{reply}"}],
        system=system, tools=[_JUDGE_TOOL], max_tokens=200,
        force_tool="submit_verdict", model=fast_model,
    )
    call = next((c for c in res.get("tool_calls", [])), None)
    if not call:
        return {"pass": None, "reason": "judge call failed to return a verdict"}
    inp = call.get("input", {})
    return {"pass": bool(inp.get("pass")), "reason": str(inp.get("reason", ""))}
