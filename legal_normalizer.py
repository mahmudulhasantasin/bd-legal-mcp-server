import json
import re
import os
import unicodedata
from typing import List, Optional, Set

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Prefer the alias file shipped next to this module (standalone MCP repo);
# keep the ../../ fallback for the backend layout.
_ALIAS_CANDIDATES = [
    os.path.join(BASE_DIR, "act_aliases.json"),
    os.path.join(BASE_DIR, "../../act_aliases.json"),
]

ACT_ALIASES = {}
for ALIAS_FILE_PATH in _ALIAS_CANDIDATES:
    if os.path.exists(ALIAS_FILE_PATH):
        try:
            with open(ALIAS_FILE_PATH, 'r', encoding='utf-8') as f:
                ACT_ALIASES = json.load(f)
            break
        except Exception as exc:
            print(f"[Warning] {ALIAS_FILE_PATH} unreadable: {exc}")
if not ACT_ALIASES:
    print("[Warning] No act_aliases.json found in any candidate path!")


BN_TO_EN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Map Bengali sub-section letters to uppercase Latin letters (e.g., 26ক -> 26A)
BN_TO_EN_SUB = {
    "ক": "A", "খ": "B", "গ": "C", "ঘ": "D", "ঙ": "E",
    "চ": "F", "ছ": "G", "জ": "H", "ঝ": "I", "ঞ": "J",
    "ট": "K", "ঠ": "L", "ড": "M", "ঢ": "N", "ণ": "O",
    "ত": "P", "থ": "Q", "দ": "R", "ধ": "S", "ন": "T",
    "প": "U", "ফ": "V", "ব": "W", "ভ": "X", "ম": "Y",
    "য": "Z"
}


def resolve_act(act_name: str) -> Optional[str]:
    """
    User/LLM act name → canonical DB name.
    Handles Bengali spelling variations (ণ↔ন, ূ↔ু, etc.)
    """
    if not act_name:
        return None
    
    cleaned = act_name.strip().lower()
    cleaned_nfc = unicodedata.normalize("NFC", cleaned)
    
    # Direct match (prefer NFC so modernized 2026 aliases win over legacy NFD keys)
    if cleaned_nfc in ACT_ALIASES:
        return ACT_ALIASES[cleaned_nfc]
    if cleaned in ACT_ALIASES:
        return ACT_ALIASES[cleaned]
    
    # Without year (e.g., "the contract act")
    no_year = re.sub(r'[,|৷]\s*(18|19|20|১৮|১৯|২০)\d{2}', '', cleaned).strip()
    no_year_nfc = unicodedata.normalize("NFC", no_year)
    if no_year_nfc in ACT_ALIASES:
        return ACT_ALIASES[no_year_nfc]
    if no_year in ACT_ALIASES:
        return ACT_ALIASES[no_year]
    
    # Bengali spelling normalization
    def norm_bn(s):
        s = unicodedata.normalize("NFC", s)
        return (s.replace("ণ", "ন").replace("ূ", "ু").replace("ী", "ি")
                 .replace("শ", "স").replace("ষ", "স").replace("ড়", "ড"))
    
    norm_input = norm_bn(cleaned_nfc)
    
    for key, val in ACT_ALIASES.items():
        if norm_bn(key) == norm_input:
            return val
        if no_year and norm_bn(key) == norm_bn(no_year_nfc):
            return val
    
    return None


def resolve_act_robust(act_name: str) -> Optional[str]:
    """
    Robust resolver that handles LLM formatting issues:
      - Missing "the " prefix
      - Missing comma before year (e.g., "Act 1908" vs "Act, 1908")
      - Extra whitespace
    """
    if not act_name:
        return None

    raw = act_name.strip()
    # Ordered, de-duplicated candidates: the exact name (and its casing /
    # "the " variants) MUST be tried before year-stripped fallbacks, otherwise
    # a same-named older act (e.g. "... (Amendment) Act, 2023" vs ", 2026")
    # could win depending on set-iteration order.
    candidates = []
    seen = set()

    def _add(s: str):
        s = s.strip()
        if not s:
            return
        for variant in (
            s,
            s.lower(),
            ("the " + s.lower()) if not s.lower().startswith("the ") else None,
            (s[4:].strip().lower()) if s.lower().startswith("the ") else None,
        ):
            if variant and variant not in seen:
                seen.add(variant)
                candidates.append(variant)

    _add(raw)

    # Add comma-less year variant:  "act 1908"  →  "act, 1908"
    comma_fixed = re.sub(r'\s+((?:18|19|20|১৮|১৯|২০)\d{2})$', r', \1', raw)
    if comma_fixed != raw:
        _add(comma_fixed)

    # Add variants with parentheses around amendment-related words.
    # Users often type "সরকারি চাকরি সংশোধন আইন ২০২৬" without parens,
    # but alias keys store "সরকারি চাকরি (সংশোধন) আইন, ২০২৬" with parens.
    for paren_word in ("সংশোধন", "দ্বিতীয় সংশোধন", "অধ্যাদেশ", "তৃতীয় সংশোধন"):
        if paren_word in raw and f"({paren_word})" not in raw:
            paren_variant = raw.replace(paren_word, f"({paren_word})")
            _add(paren_variant)
            paren_comma = re.sub(r'\s+((?:18|19|20|১৮|১৯|২০)\d{2})$', r', \1', paren_variant)
            if paren_comma != paren_variant:
                _add(paren_comma)

    # Add year-stripped variant (last resort: may map to an older same-named act)
    no_year = re.sub(r'[,|৷]\s*(?:18|19|20|১৮|১৯|২০)\d{2}', '', raw).strip()
    if no_year != raw:
        _add(no_year)

    # Try each candidate through the base resolver, in priority order
    for c in candidates:
        resolved = resolve_act(c)
        if resolved:
            return resolved

    return None


def normalize_act(act_name: str) -> str:
    """Act name → consistent lowercase format for Qdrant filter (if needed)."""
    if not act_name:
        return ""
    text = str(act_name).strip().lower()
    text = text.translate(BN_TO_EN)                       # Bengali → English digit
    text = re.sub(r'\[\*+\]', ' ', text)                  # [***] remove
    text = re.sub(r'[^\w\u0980-\u09FF\s]', ' ', text)     # punctuation → space
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def normalize_section(section_text: str) -> str:
    """
    'Section 27' → '27'
    'ধারা ২৬ক' → '26ক' (Bengali letter remains, handled by get_section_variants)
    'Section 302(a)' → '302(a)'
    """
    if not section_text:
        return ""
    
    text = str(section_text).translate(BN_TO_EN)          # Bengali digit → English
    
    # Strip explicit statutory label words
    text = text.replace("ধারা", " ").replace("আইন", " ").replace("নং", " ")
    
    # Strip standalone 4-digit enactment years
    text = re.sub(r'\b(18|19|20)\d{2}\b', '', text)
    
    # Strip statutory English keywords
    text = re.sub(r'(?i)\b(section|of|act|the|sec|number|no)\b', '', text)
    
    # Keep only alphanumeric tokens and parentheses
    matches = re.findall(r'[\da-zA-Z\u0980-\u09FF\(\)]+', text)
    
    # Join composite sections (e.g. "Section 2 and 3" -> "2-3")
    return "-".join(matches) 


def get_section_variants(section_text: str) -> List[str]:
    """
    Generates all plausible statutory section variants for Qdrant MatchAny filters.
    Example: 'ধারা ২৬ক' -> ['26A', '26a', '26ক']
    Example: 'Section 5A' -> ['5A', '5a']
    """
    base = normalize_section(section_text)
    if not base:
        return []
    
    # 1. Map Bengali sub-section letters to Latin equivalents
    en_base = "".join(BN_TO_EN_SUB.get(ch, ch) for ch in base)
    
    # 2. Database records may contain uppercase or lowercase suffixes
    variants = {en_base.upper(), en_base.lower()}
    
    # 3. Retain original Bengali form for backward compatibility
    if any(ch in BN_TO_EN_SUB for ch in base):
        variants.add(base)
        
    return list(variants)


# ---------------------------------------------------------------------------
# Deterministic act detection (query text -> canonical act names)
# ---------------------------------------------------------------------------
# The LLM query analyzer tends to collapse explicit amendment references
# (e.g. "শ্রম সংশোধন আইন ২০২৬") into the base act ("Labour Act"), which then
# resolves to the older 2006 statute. These helpers match act names in the
# query directly against the alias catalog so the exact enacted version wins.

_YEAR_TOKEN = re.compile(r"(?:18|19|20)\d{2}")

_BN_MONTHS = {
    "জানুয়ারি": 1, "ফেব্রুয়ারি": 2, "মার্চ": 3, "এপ্রিল": 4,
    "মে": 5, "জুন": 6, "জুলাই": 7, "আগস্ট": 8,
    "সেপ্টেম্বর": 9, "অক্টোবর": 10, "নভেম্বর": 11, "ডিসেম্বর": 12,
}
_EN_MONTHS = {
    name: i for i, name in enumerate(
        ["january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"], start=1)
}

_AMENDMENT_WORDS = ("সংশোধনী", "সংশোধন", "amendment")


def _signature(text: str, strip_year: bool = True) -> str:
    """Punctuation/case/space-insensitive form used for substring matching."""
    value = unicodedata.normalize("NFC", str(text or "")).translate(BN_TO_EN).lower()
    if strip_year:
        value = _YEAR_TOKEN.sub("", value)
    return re.sub(r"[^\w\u0980-\u09FF]+", "", value)


def extract_year(text: str) -> Optional[int]:
    """Return the first 4-digit enactment year found, in ASCII or Bengali digits."""
    match = _YEAR_TOKEN.search(str(text or "").translate(BN_TO_EN))
    return int(match.group()) if match else None


def extract_years(text: str) -> Set[int]:
    """Return all 4-digit enactment years found in text, in ASCII or Bengali digits."""
    return {int(m) for m in _YEAR_TOKEN.findall(str(text or "").translate(BN_TO_EN))}


def parse_published_date(value: str) -> tuple:
    """Chronological sort key for gazette dates like '১০ এপ্রিল, ২০২৬'."""
    if not value:
        return (0, 0, 0)
    text = str(value).translate(BN_TO_EN).lower()
    year = extract_year(text) or 0
    day_match = re.search(r"\d{1,2}", text)
    day = int(day_match.group()) if day_match else 0
    month = 0
    for name, number in _BN_MONTHS.items():
        if name in text:
            month = number
            break
    if not month:
        for name, number in _EN_MONTHS.items():
            if name in text:
                month = number
                break
    return (year, month, day)


_DETECT_MIN_KEY_LEN = 6

# Longest alias keys first so the most specific act name wins.
_ALIAS_SIGNATURES = sorted(
    (
        (_signature(key), key, canonical)
        for key, canonical in ACT_ALIASES.items()
        if len(_signature(key)) >= _DETECT_MIN_KEY_LEN
    ),
    key=lambda item: len(item[0]),
    reverse=True,
)

_CANONICAL_ACTS = sorted(set(ACT_ALIASES.values()))


def detect_acts_in_query(query: str, limit: int = 4) -> List[str]:
    """
    Find act names explicitly mentioned in the user query, returning canonical
    enactment names in order of specificity (longest match first).

    Handles punctuation/parenthesis/spacing differences and honours an explicit
    year in the query so "শ্রম আইন ২০০৬" does not resolve to the 2026 amendment.
    """
    q_sig = _signature(query)
    if len(q_sig) < _DETECT_MIN_KEY_LEN:
        return []

    query_years = extract_years(query)
    found: List[str] = []
    taken = set()

    for key_sig, key, canonical in _ALIAS_SIGNATURES:
        if key_sig not in q_sig:
            continue
        if canonical in taken:
            continue
        if query_years:
            canonical_year = extract_year(canonical)
            key_year = extract_year(key)
            if key_year and key_year not in query_years:
                continue
            if not key_year and canonical_year and canonical_year not in query_years:
                continue
        taken.add(canonical)
        found.append(canonical)
        if len(found) >= limit:
            break

    return found


def _act_stem(name: str) -> str:
    """Base-act identity with amendment qualifiers and years removed."""
    value = _YEAR_TOKEN.sub("", str(name or "").translate(BN_TO_EN))
    value = re.sub(r"[\(\)\[\],।]", " ", value)
    for word in _AMENDMENT_WORDS:
        value = re.sub(word, " ", value, flags=re.IGNORECASE)
    return re.sub(r"[^\w\u0980-\u09FF]+", "", value.lower())


_LATEST_AMENDMENTS_BY_STEM = {}
for _canonical in _CANONICAL_ACTS:
    _lower = _canonical.lower()
    if not any(word in _lower for word in _AMENDMENT_WORDS):
        continue
    _LATEST_AMENDMENTS_BY_STEM.setdefault(_act_stem(_canonical), []).append(
        (extract_year(_canonical) or 0, _canonical)
    )
for _stem in _LATEST_AMENDMENTS_BY_STEM:
    _LATEST_AMENDMENTS_BY_STEM[_stem].sort(reverse=True)


def latest_amendments_for(act_name: str, limit: int = 2) -> List[str]:
    """Newer amendment enactments that share the same base-act stem."""
    if not act_name:
        return []
    resolved = resolve_act_robust(act_name) or act_name
    base_year = extract_year(resolved) or extract_year(act_name) or 0
    candidate_stems = []
    for candidate in (resolved, act_name):
        stem = _act_stem(candidate)
        if stem and stem not in candidate_stems:
            candidate_stems.append(stem)

    seen_canon = set()
    candidates = []
    for stem in candidate_stems:
        for year, canonical in _LATEST_AMENDMENTS_BY_STEM.get(stem, []):
            if year > base_year and canonical not in (act_name, resolved) and canonical not in seen_canon:
                seen_canon.add(canonical)
                candidates.append((year, canonical))
    candidates.sort(reverse=True)
    return [canonical for _, canonical in candidates[:limit]]