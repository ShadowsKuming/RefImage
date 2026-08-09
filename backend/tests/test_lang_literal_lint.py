"""
Static lint: catches hardcoded literal chip-label/reply/text strings in
agents/*.py that bypass the _LANG-dict pattern (`_LANG`, `_LANG_NAMES`,
`_PROPOSE_SHOT_LABEL`, `_GENDER_WORD`, `_PRONOUN`, `_DEFAULT_SHOT_TITLE`, ...)
used to make agent output respect `reply_lang`.

This is a regression guard for a real shipped bug: run_step()'s open-chat
branch built a propose_shot chip label as `f"🎬 去构思「{title}」"` — a raw
Chinese literal assigned straight to a "label" key — silently ignoring
reply_lang for every non-zh user (fixed in commit 26eba8d). The bug's shape
(a literal CJK/kana string landing in a user-facing field) is visible in the
source text alone, so this check needs no real API call — it's deterministic
and free, unlike backend/tests_eval/ (real-API behavior tests).
"""
import ast
import re
from pathlib import Path

AGENTS_DIR = Path(__file__).parent.parent / "agents"

_CJK_KANA_RE = re.compile(r"[一-鿿぀-ヿ]")
_USER_FACING_KEYS = {"label", "reply", "text"}
_REQUIRED_LANGS = {"zh", "en", "ja", "pt"}
# A dict counts as a "lang dict" structurally (not by name) if it already
# carries at least 2 of our 4 locale keys somewhere — avoids false-matching
# unrelated dicts that merely have a similar-sounding name (e.g. _PHASE_LABELS,
# _PRIO_LABELS in planning_chat.py, which have nothing to do with reply_lang).
_LANG_KEY_OVERLAP_MIN = 2


def _dict_key_strs(d: ast.Dict) -> set[str]:
    return {k.value for k in d.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}


def _looks_like_lang_dict(d: ast.Dict) -> bool:
    """True for a flat dict like `_LANG`/`_PROPOSE_SHOT_LABEL`, or a nested
    dict-of-dicts like `_GENDER_WORD`/`_PRONOUN` where the inner dicts do."""
    if len(_dict_key_strs(d) & _REQUIRED_LANGS) >= _LANG_KEY_OVERLAP_MIN:
        return True
    if d.values and all(isinstance(v, ast.Dict) for v in d.values):
        return any(len(_dict_key_strs(v) & _REQUIRED_LANGS) >= _LANG_KEY_OVERLAP_MIN for v in d.values)
    return False


def _find_lang_dict_names(tree: ast.AST) -> set[str]:
    """Module-level names bound to something that structurally looks like a
    lang dict, per _looks_like_lang_dict — used both to decide which dicts
    the "must have all 4 languages" check applies to, and (by the function
    scanner) which names are safe reply_lang sources."""
    names = set()
    for node in ast.iter_child_nodes(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Dict):
            continue
        if _looks_like_lang_dict(node.value):
            names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    return names

# Escape hatch for genuine exceptions: {(filename, lineno), ...}. Keep empty
# unless a real one shows up — don't pre-emptively allowlist.
_ALLOW: set[tuple[str, int]] = set()


def _contains_cjk_or_kana(s: str) -> bool:
    return bool(_CJK_KANA_RE.search(s))


def _literal_text_of(node: ast.AST) -> str | None:
    """Literal text of a Constant string, or the literal (non-expression)
    segments of an f-string — that's where a hardcoded phrase would live."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            v.value for v in node.values
            if isinstance(v, ast.Constant) and isinstance(v.value, str)
        )
    return None


def _root_name_of(node: ast.AST) -> str | None:
    """Walk down .get(...)/.format(...)/subscript chains to the root Name,
    e.g. `_LANG.get(x, y).format(z=z)` -> "_LANG"."""
    while True:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Call):
            node = node.func
            continue
        if isinstance(node, ast.Attribute):
            node = node.value
            continue
        if isinstance(node, ast.Subscript):
            node = node.value
            continue
        return None


def _is_lang_dict_sourced(node: ast.AST, safe_vars: set[str], lang_dict_names: set[str]) -> bool:
    """True if `node` is (or derives from) a lookup into a dict that
    structurally looks like a lang dict, or a local var already judged safe."""
    if isinstance(node, ast.Name):
        return node.id in safe_vars
    root = _root_name_of(node)
    return bool(root and root in lang_dict_names)


class _FunctionScanner(ast.NodeVisitor):
    """One function body: tracks locally-assigned "safe" vars (RHS sourced
    from a lang-dict), then flags any Dict literal with a user-facing key,
    or a `_chip(...)` call, whose value is a raw CJK/kana literal that isn't
    lang-dict-sourced."""

    def __init__(self, filename: str, lang_dict_names: set[str]):
        self.filename = filename
        self.lang_dict_names = lang_dict_names
        self.safe_vars: set[str] = set()
        self.findings: list[str] = []

    def visit_Assign(self, node: ast.Assign):
        if _is_lang_dict_sourced(node.value, self.safe_vars, self.lang_dict_names):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    self.safe_vars.add(t.id)
        self.generic_visit(node)

    def _check_value(self, value: ast.AST, line: int, what: str):
        if _is_lang_dict_sourced(value, self.safe_vars, self.lang_dict_names):
            return
        text = _literal_text_of(value)
        if text and _contains_cjk_or_kana(text):
            if (self.filename, line) in _ALLOW:
                return
            self.findings.append(f"{self.filename}:{line}: hardcoded {what} literal bypasses reply_lang: {text!r}")

    def visit_Dict(self, node: ast.Dict):
        str_keys = {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        # `{"type": "text", "text": "..."}` is a vision/LLM multimodal content
        # block (instructions TO the model, e.g. character_chat.py/character_
        # extractor.py's image-analysis prompts) — not a user-facing reply.
        # Only flag "text" outside that shape.
        is_content_block = "type" in str_keys
        for k, v in zip(node.keys, node.values):
            if not (isinstance(k, ast.Constant) and k.value in _USER_FACING_KEYS):
                continue
            if k.value == "text" and is_content_block:
                continue
            self._check_value(v, node.lineno, f'"{k.value}"')
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        fname = node.func.id if isinstance(node.func, ast.Name) else None
        if fname == "_chip" and node.args:
            self._check_value(node.args[0], node.lineno, "_chip(...) label")
        self.generic_visit(node)


def _scan_source(source: str, filename: str) -> list[str]:
    tree = ast.parse(source, filename=filename)
    lang_dict_names = _find_lang_dict_names(tree)
    findings: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scanner = _FunctionScanner(filename, lang_dict_names)
            scanner.visit(node)
            findings.extend(scanner.findings)
    return findings


def test_no_hardcoded_language_literals_in_agent_output():
    all_findings = []
    for path in sorted(AGENTS_DIR.glob("*.py")):
        all_findings.extend(_scan_source(path.read_text(), path.name))
    assert not all_findings, (
        "Found hardcoded CJK/kana literals in user-facing fields that bypass "
        "the _LANG-dict reply_lang mechanism (this is the exact shape of the "
        "bug fixed in commit 26eba8d):\n" + "\n".join(all_findings)
    )


def test_lang_dicts_have_all_four_languages():
    """Every module-level dict that structurally looks like a lang dict
    (per _looks_like_lang_dict) should carry all of zh/en/ja/pt — catches
    'added a new localized dict but forgot pt'."""
    problems = []
    for path in sorted(AGENTS_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(), filename=path.name)
        for node in ast.iter_child_nodes(tree):
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Dict):
                continue
            if not _looks_like_lang_dict(node.value):
                continue
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            # Nested case (dict-of-dicts, e.g. _GENDER_WORD/_PRONOUN keyed by
            # "female"/"male") -> check each inner dict; flat case -> check itself.
            dicts_to_check = (
                list(node.value.values)
                if all(isinstance(v, ast.Dict) for v in node.value.values)
                else [node.value]
            )
            for d in dicts_to_check:
                missing = _REQUIRED_LANGS - _dict_key_strs(d)
                if missing:
                    problems.append(f"{path.name}:{node.lineno}: {targets[0]} missing languages {sorted(missing)}")
    assert not problems, "Language dict(s) missing required keys:\n" + "\n".join(problems)


def test_lint_actually_catches_the_historical_bug():
    """Self-check: feed the linter the exact shape of code that shipped
    broken, so this test file can't silently rot into a no-op."""
    bad_code = (
        "def run_step():\n"
        "    title = get_title()\n"
        "    options = [{'label': f'🎬 去构思「{title}」', 'value': title, 'action': 'make_shot'}]\n"
    )
    findings = _scan_source(bad_code, "synthetic.py")
    assert findings, "Linter failed to catch the exact historical bug shape — check is a no-op"


def test_lint_does_not_flag_the_fixed_version():
    """Self-check: the actual fixed code (lookup + .format(), assigned to a
    local var before landing in the dict) must NOT be flagged."""
    fixed_code = (
        "_PROPOSE_SHOT_LABEL = {'zh': '🎬 去构思「{title}」', 'en': '🎬 Brainstorm 「{title}」',\n"
        "                       'ja': '🎬「{title}」を構想する', 'pt': '🎬 Idealizar 「{title}」'}\n"
        "\n"
        "def run_step(reply_lang='zh'):\n"
        "    title = get_title()\n"
        "    label = _PROPOSE_SHOT_LABEL.get(reply_lang, _PROPOSE_SHOT_LABEL['zh']).format(title=title)\n"
        "    options = [{'label': label, 'value': title, 'action': 'make_shot'}]\n"
    )
    findings = _scan_source(fixed_code, "synthetic.py")
    assert not findings, f"Linter false-positived on correctly lang-dict-sourced code: {findings}"
