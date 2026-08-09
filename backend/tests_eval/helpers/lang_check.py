"""
Programmatic language-correctness checks for LLM output text — Tier 3 of the
eval suite's assertion strategy (see tests_eval/README.md). No API calls,
near-zero cost, safe to run freely.
"""
import re

_CJK_RE = re.compile(r"[一-鿿]")
_KANA_RE = re.compile(r"[぀-ヿ゠-ヿ]")
# ã/õ/ç (+ their uppercase) are effectively PT-exclusive among the 4 target
# locales — ordinary English text essentially never contains them. This is a
# much stronger, cheaper signal than langdetect for short strings (chip
# labels), where langdetect is known to be unreliable (empirically confirmed:
# it misclassified "Quero algo mágico e colorido" as English).
_PT_EXCLUSIVE_CHARS = re.compile(r"[ãõçÃÕÇ]")
# Common enough to be a reliable PT signal, rare/absent in ordinary English text.
_PT_FUNCTION_WORDS = {
    "você", "voce", "não", "nao", "que", "está", "esta", "com", "para", "uma", "um",
    "isso", "muito", "então", "entao", "também", "tambem", "já", "ja", "mas", "mais",
    "quero", "algo", "mágico", "magico", "colorido", "sobre", "para", "aqui", "assim",
}


_LATIN_LETTER_RE = re.compile(r"[a-zà-öø-ÿ]", re.IGNORECASE)


def detect_lang(text: str) -> str:
    """Best-effort language guess restricted to this app's 4 supported
    locales. zh/ja are cheap and reliable via Unicode-block heuristics — but
    checked by SCRIPT DOMINANCE, not mere presence: a reply can legitimately
    quote an untranslated data value (a shot title, character name) in
    Chinese while otherwise being fluent English, e.g. 'I love how your
    "部室弹吉他" scene feels' — that's correct behavior, not a language bug,
    so a handful of CJK characters inside a mostly-Latin reply must NOT
    classify as zh. kana is the exception: it is close to Japanese-exclusive
    even at low counts (real Japanese sentences carry kana particles), so
    any kana at all is still treated as a strong ja signal. en/pt are both
    Latin-script and need an actual language-id pass; strings too short for
    the detector to be confident (chip labels, single words) — or that
    langdetect gets wrong outright on short PT strings — fall back to
    PT-exclusive diacritics + a small function-word list."""
    if _KANA_RE.search(text):
        return "ja"
    cjk_count = len(_CJK_RE.findall(text))
    latin_count = len(_LATIN_LETTER_RE.findall(text))
    if cjk_count and cjk_count >= latin_count:
        return "zh"
    if _PT_EXCLUSIVE_CHARS.search(text):
        return "pt"

    words = set(re.findall(r"[a-zà-öø-ÿ]+", text.lower()))
    has_pt_word_signal = bool(words & _PT_FUNCTION_WORDS)

    if len(text.strip()) < 15:
        return "pt" if has_pt_word_signal else "en"
    try:
        from langdetect import DetectorFactory, detect
        DetectorFactory.seed = 0  # deterministic across runs
        guess = detect(text)
        # Trust an explicit "pt" guess, or override a "not obviously pt" guess
        # when our own function-word signal disagrees — langdetect is known
        # to misfire on short/ambiguous strings in exactly this direction.
        return "pt" if (guess == "pt" or has_pt_word_signal) else "en"
    except Exception:
        return "pt" if has_pt_word_signal else "en"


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
