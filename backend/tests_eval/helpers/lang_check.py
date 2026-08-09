"""
Programmatic language-correctness checks for LLM output text — Tier 3 of the
eval suite's assertion strategy (see tests_eval/README.md). No API calls,
near-zero cost, safe to run freely.
"""
import re

_CJK_RE = re.compile(r"[一-鿿]")
_KANA_RE = re.compile(r"[぀-ヿ゠-ヿ]")
# Common enough to be a reliable PT signal, rare/absent in ordinary English text.
_PT_FUNCTION_WORDS = {
    "você", "voce", "não", "nao", "que", "está", "esta", "com", "para", "uma", "um",
    "isso", "muito", "então", "entao", "também", "tambem", "já", "ja", "mas", "mais",
}


def detect_lang(text: str) -> str:
    """Best-effort language guess restricted to this app's 4 supported
    locales. zh/ja are cheap and reliable via Unicode-block heuristics (kana
    is a near-unambiguous ja signal even in kanji-heavy sentences — real
    Japanese sentences almost always carry kana particles). en/pt are both
    Latin-script and need an actual language-id pass; strings too short for
    the detector to be confident (chip labels, single words) fall back to a
    small Portuguese function-word list."""
    if _KANA_RE.search(text):
        return "ja"
    if _CJK_RE.search(text):
        return "zh"

    words = set(re.findall(r"[a-zà-öø-ÿ]+", text.lower()))

    def _pt_fallback() -> str:
        return "pt" if words & _PT_FUNCTION_WORDS else "en"

    if len(text.strip()) < 15:
        return _pt_fallback()
    try:
        from langdetect import DetectorFactory, detect
        DetectorFactory.seed = 0  # deterministic across runs
        guess = detect(text)
        return "pt" if guess == "pt" else ("en" if guess in ("en",) else _pt_fallback())
    except Exception:
        return _pt_fallback()


def assert_lang(text: str, expected: str, context: str = "") -> None:
    got = detect_lang(text)
    assert got == expected, f"{context}: expected language {expected!r} but detected {got!r} in text: {text!r}"


def assert_no_cjk_leak(text: str, context: str = "") -> None:
    """For en/pt targets ONLY (ja legitimately contains kanji, i.e. CJK
    ideographs — don't call this for a ja target): the reply must not contain
    raw Chinese ideographs — catches the model echoing an untranslated
    internal data value (e.g. a Chinese ack string handed to it as context)
    instead of actually replying in the target language."""
    leaked = _CJK_RE.findall(text)
    assert not leaked, f"{context}: reply leaks {len(leaked)} CJK character(s) despite non-zh/ja target: {text!r}"
