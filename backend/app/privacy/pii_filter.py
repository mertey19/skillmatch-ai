"""Removal of personal data before a CV reaches the matching engine.

Two goals drive this module. The first is privacy: contact details, identity
numbers and addresses must never reach a log line, a report or an embedding.
The second is fairness: gender, age, marital status, nationality, religion,
military service and disability are erased *together with their labels* so
that no scoring component can ever see them, deliberately or by accident.

Redaction runs against an accent-folded copy of the text. ``fold`` maps one
character to one character, so a match found in the folded copy addresses the
very same offsets in the original and the visible text keeps its casing. That
is also why every pattern below is written in folded ASCII: it matches
``Askerlik``, ``ASKERLIK`` and ``askerlik`` alike without depending on
Turkish case-mapping rules that :mod:`re` does not implement.

Skill tokens are protected by construction. Nothing masks bare punctuation
(``C++``, ``.NET``, ``REST API``) or dotted names (``Node.js``, ``Next.js``);
a URL is only recognised when it carries a scheme, a ``www.`` prefix or a
known TLD *followed by a slash*, and a digit group is only a phone number when
it has ten to fifteen digits in a telephone-shaped grouping, which no version
number or date range ever has.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from app.nlp.text_preprocessor import fold
from app.schemas.cv import PiiRedactionSummary

EMAIL_PLACEHOLDER = "[e-posta]"
PHONE_PLACEHOLDER = "[telefon]"
URL_PLACEHOLDER = "[bağlantı]"
ADDRESS_PLACEHOLDER = "[adres]"
IDENTITY_PLACEHOLDER = "[kimlik-no]"
BIRTH_DATE_PLACEHOLDER = "[doğum-tarihi]"
DEMOGRAPHIC_PLACEHOLDER = "[kişisel-bilgi]"

#: Counter names on :class:`PiiRedactionSummary`; the summary reports counts
#: only, never the values that were removed.
_SUMMARY_FIELDS = (
    "emails",
    "phones",
    "urls",
    "addresses",
    "identity_numbers",
    "dates_of_birth",
    "demographic_mentions",
)

#: A telephone number has at least this many and at most that many digits.
MIN_PHONE_DIGITS = 10
MAX_PHONE_DIGITS = 15
#: Shorter lines never carry a postal address worth masking.
MIN_ADDRESS_LINE_CHARS = 8
#: Trailing characters trimmed off a matched URL before it is replaced.
TRAILING_PUNCTUATION = ".,;:!?)]}'\""

_TLDS = (
    "com",
    "net",
    "org",
    "edu",
    "gov",
    "info",
    "biz",
    "cloud",
    "online",
    "site",
    "tech",
    "design",
    "studio",
    "blog",
    "page",
    "app",
    "dev",
    "xyz",
    "ai",
    "io",
    "co",
    "me",
    "tr",
    "uk",
    "us",
    "de",
    "nl",
    "fr",
    "es",
    "it",
    "ch",
    "se",
    "no",
    "fi",
    "pl",
    "ru",
    "in",
    "ca",
    "au",
    "jp",
    "kr",
    "cn",
    "br",
    "pt",
    "gr",
    "ro",
    "cz",
    "hu",
    "at",
    "be",
    "dk",
    "ie",
    "eu",
)
#: Hosts that are always a personal profile, even without a path.
_PROFILE_HOSTS = (
    "linkedin",
    "github",
    "gitlab",
    "bitbucket",
    "medium",
    "stackoverflow",
    "kaggle",
    "behance",
    "dribbble",
    "hackerrank",
    "leetcode",
    "codepen",
    "npmjs",
)
#: Dotted technology names that must survive the URL rule untouched.
_PROTECTED_TECH_TOKENS = frozenset(
    {
        ".net",
        "asp.net",
        "vb.net",
        "ado.net",
        "node.js",
        "next.js",
        "nuxt.js",
        "vue.js",
        "react.js",
        "express.js",
        "three.js",
        "d3.js",
        "chart.js",
        "ember.js",
        "backbone.js",
        "angular.js",
        "jquery.js",
        "moment.js",
        "socket.io",
        "knockout.js",
        "meteor.js",
        "svelte.js",
    }
)

#: Provinces written in folded form, longest first so that the alternation
#: never stops at a shorter prefix.
_PROVINCES = tuple(
    sorted(
        (
            "adana",
            "adiyaman",
            "afyonkarahisar",
            "agri",
            "aksaray",
            "amasya",
            "ankara",
            "antalya",
            "ardahan",
            "artvin",
            "aydin",
            "balikesir",
            "bartin",
            "batman",
            "bayburt",
            "bilecik",
            "bingol",
            "bitlis",
            "bolu",
            "burdur",
            "bursa",
            "canakkale",
            "cankiri",
            "corum",
            "denizli",
            "diyarbakir",
            "duzce",
            "edirne",
            "elazig",
            "erzincan",
            "erzurum",
            "eskisehir",
            "gaziantep",
            "giresun",
            "gumushane",
            "hakkari",
            "hatay",
            "igdir",
            "isparta",
            "istanbul",
            "izmir",
            "kahramanmaras",
            "karabuk",
            "karaman",
            "kars",
            "kastamonu",
            "kayseri",
            "kilis",
            "kirikkale",
            "kirklareli",
            "kirsehir",
            "kocaeli",
            "konya",
            "kutahya",
            "malatya",
            "manisa",
            "mardin",
            "mersin",
            "mugla",
            "mus",
            "nevsehir",
            "nigde",
            "ordu",
            "osmaniye",
            "rize",
            "sakarya",
            "samsun",
            "sanliurfa",
            "siirt",
            "sinop",
            "sirnak",
            "sivas",
            "tekirdag",
            "tokat",
            "trabzon",
            "tunceli",
            "usak",
            "van",
            "yalova",
            "yozgat",
            "zonguldak",
        ),
        key=len,
        reverse=True,
    )
)

_EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]+(?:\.[\w-]+)+(?![\w-])")

_URL_RE = re.compile(
    r"(?<![\w@])(?:"
    r"(?:https?|ftp)://\S+"
    r"|www\.[\w-]+(?:\.[\w-]+)+(?:/\S*)?"
    rf"|(?:[\w-]+\.)+(?:{'|'.join(_TLDS)})(?:\.[a-z]{{2}})?/\S*"
    rf"|(?:{'|'.join(_PROFILE_HOSTS)})\.com(?:\.tr)?(?:/\S*)?"
    r")",
    re.IGNORECASE,
)

_IDENTITY_LABELLED_RE = re.compile(
    r"(?<!\w)(?:t\.?\s?c\.?\s*)?(?:tckn|kimlik(?:\s*(?:no|nu|numarasi))?)"
    r"\s*[:.]?\s*(?P<value>\d[\d\s]{9,20}\d)",
    re.IGNORECASE,
)
#: A bare eleven-digit run that cannot start with zero: the TC kimlik shape.
_IDENTITY_BARE_RE = re.compile(r"(?<!\w)[1-9]\d{10}(?!\w)")

_BIRTH_DATE_RE = re.compile(
    r"(?<!\w)(?:dogum\s*(?:yeri\s*(?:ve|/)\s*)?tarihi|date\s+of\s+birth|birth\s*date"
    r"|d\.o\.b\.?|dob(?=\s*:))\s*[:\-]?\s*[^\n|;]{0,60}",
    re.IGNORECASE,
)

_DEMOGRAPHIC_RE = re.compile(
    r"(?<!\w)(?:cinsiyeti?|gender|sex|medeni\s+(?:durumu?|hali?)|marital\s+status"
    r"|uyruk(?:u|gu)?|nationality|citizenship|dini?|religion|yasi?|age"
    r"|askerlik(?:\s+durumu)?|military\s+(?:service|status)"
    r"|engellilik|engel\s+durumu|disability|kan\s+grubu|blood\s+type"
    r"|dogum\s+yeri|place\s+of\s+birth)\s*[:\-]\s*[^\n|;,]{1,60}",
    re.IGNORECASE,
)

_PHONE_LABELLED_RE = re.compile(
    r"(?<!\w)(?:tel(?:efonu?)?|phone|gsm|mobil(?:e)?|cep(?:\s*tel(?:efonu?)?)?"
    r"|whatsapp|faks|fax)\s*[:.]\s*(?P<value>\+?\d[\d\s().\-]{6,24}\d)",
    re.IGNORECASE,
)

_PHONE_RE = re.compile(
    # +90 532 123 45 67 / +1 (555) 123-4567
    r"(?<![\w+])\+\d{1,3}[\s.\-]?(?:\(\d{1,4}\)[\s.\-]?)?\d{2,4}(?:[\s.\-]?\d{2,4}){1,4}(?!\d)"
    # 0532 123 45 67 / 0212-000-00-00 / 05321234567
    r"|(?<!\w)0\s?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{2}[\s.\-]?\d{2}(?!\d)"
    # (212) 000 00 00
    r"|(?<!\w)\(\d{3,4}\)\s?\d{3}[\s.\-]?\d{2}[\s.\-]?\d{2}(?!\d)"
    # 555 123 4567
    r"|(?<![\w.])\d{3}[\s.\-]\d{3}[\s.\-]\d{4}(?!\d)"
    # 212 000 00 00
    r"|(?<![\w.])\d{3}[\s.\-]\d{3}[\s.\-]\d{2}[\s.\-]\d{2}(?!\d)"
    # 5321234567 (mobile written without the trunk prefix or any separator)
    r"|(?<!\w)5\d{9}(?!\d)"
)

_ADDRESS_LABEL_RE = re.compile(
    r"^\s*(?:ev\s+adresi|posta\s+adresi|home\s+address|adres(?:i|im)?|address|ikametgah)"
    r"\s*[:\-]\s*(?P<value>\S.*)$",
    re.IGNORECASE,
)
#: Any one of these makes a line a street address on its own.
#: Abbreviations and possessive forms only ever seen in a street address, plus
#: the spelled-out variants when a house number follows them. Bare "sokak" or
#: "sitesi" are deliberately absent: "sokak hayvanlari" and "web sitesi" are
#: ordinary CV wording and must not cost the candidate a whole line.
_ADDRESS_STRONG_RE = re.compile(
    r"mah\.|mahallesi|sok\.|cad\.|caddesi|bulvari|blv\.|apt\.|apartmani|cikmazi"
    r"|(?:sokak|cadde|bulvar)\s*(?:no)?\s*[:.]?\s*\d",
    re.IGNORECASE,
)
#: Two of these together are needed; each one alone is far too common. Every
#: marker demands the number that follows it in an address, so an employer such
#: as "Bilgi Islem Daire Baskanligi" never looks like a flat number.
_ADDRESS_WEAK_RE = re.compile(
    r"no\s*[:.]\s*\d|daire\s*[:.]?\s*\d|kat\s*[:.]?\s*\d"
    r"|blok\s*[:.]?\s*(?:\d{1,3}|[a-z]\b)|posta\s+kodu|postal\s+code|zip\s+code",
    re.IGNORECASE,
)
_POSTAL_PROVINCE_RE = re.compile(
    rf"\b\d{{5}}\b[\s,/.\-]{{0,4}}(?:{'|'.join(_PROVINCES)})\b"
    rf"|(?:{'|'.join(_PROVINCES)})[\s,/.\-]{{0,4}}\b\d{{5}}\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class RedactionResult:
    """Redacted text plus the counts of what was taken out of it."""

    text: str
    summary: PiiRedactionSummary


@dataclass(frozen=True, slots=True)
class _Span:
    """A half-open region of the source text and its replacement."""

    start: int
    end: int
    replacement: str
    field: str


@dataclass(frozen=True, slots=True)
class _Rule:
    """One regex-driven redaction step.

    ``value_group`` keeps a harmless label such as ``Tel:`` in place and masks
    only the value behind it; ``guard`` gets the matched text and may veto the
    replacement, which is how technology names survive the URL rule.
    """

    field: str
    pattern: re.Pattern[str]
    placeholder: str
    value_group: str | None = None
    guard: Callable[[str], bool] | None = None
    trim_trailing: bool = False


def _is_protected_tech_token(matched: str) -> bool:
    """True for ``Node.js``-style names that merely look like a host name."""
    head = matched.split("/", 1)[0].strip().lower().rstrip(TRAILING_PUNCTUATION)
    return head in _PROTECTED_TECH_TOKENS


def _should_mask_url(matched: str) -> bool:
    return not _is_protected_tech_token(matched)


def _should_mask_phone(matched: str) -> bool:
    """Only a telephone-sized digit group is a telephone number."""
    digits = sum(1 for char in matched if char.isdigit())
    return MIN_PHONE_DIGITS <= digits <= MAX_PHONE_DIGITS


#: Rules in priority order; an earlier rule wins any overlap.
_RULES: tuple[_Rule, ...] = (
    _Rule("emails", _EMAIL_RE, EMAIL_PLACEHOLDER),
    _Rule("urls", _URL_RE, URL_PLACEHOLDER, guard=_should_mask_url, trim_trailing=True),
    _Rule("identity_numbers", _IDENTITY_LABELLED_RE, IDENTITY_PLACEHOLDER, value_group="value"),
    _Rule("identity_numbers", _IDENTITY_BARE_RE, IDENTITY_PLACEHOLDER),
    _Rule("dates_of_birth", _BIRTH_DATE_RE, BIRTH_DATE_PLACEHOLDER),
    _Rule("demographic_mentions", _DEMOGRAPHIC_RE, DEMOGRAPHIC_PLACEHOLDER),
    _Rule("phones", _PHONE_LABELLED_RE, PHONE_PLACEHOLDER, value_group="value"),
    _Rule("phones", _PHONE_RE, PHONE_PLACEHOLDER, guard=_should_mask_phone),
)


class PiiFilter:
    """Masks personal data with visible, human-readable placeholders.

    The placeholders stay in the text on purpose: a reader of an evidence
    quote should see that something was removed, and the downstream keyword
    and skill extractors need the surrounding sentence to remain readable.
    """

    def redact(self, text: str) -> RedactionResult:
        """Return the masked text together with per-category counts."""
        if not text:
            return RedactionResult(text="", summary=PiiRedactionSummary())
        spans = self._accepted_spans(text)
        counts = dict.fromkeys(_SUMMARY_FIELDS, 0)
        for span in spans:
            counts[span.field] += 1
        return RedactionResult(
            text=_apply_spans(text, spans),
            summary=PiiRedactionSummary(**counts),
        )

    def redact_excerpt(self, text: str, max_chars: int = 240) -> str:
        """Return a short, single-line, redacted quote safe to show a user."""
        if max_chars <= 0:
            return ""
        collapsed = " ".join(self.redact(text).text.split())
        if len(collapsed) <= max_chars:
            return collapsed
        cut = collapsed[:max_chars]
        boundary = cut.rfind(" ")
        if boundary > max_chars // 2:
            cut = cut[:boundary]
        return cut.rstrip(" .,;:-") + "…"

    def contains_pii(self, text: str) -> bool:
        """True when at least one redaction rule fires on ``text``."""
        return bool(text) and bool(self._accepted_spans(text))

    def _accepted_spans(self, text: str) -> list[_Span]:
        """Collect candidate spans and drop the ones that overlap a winner."""
        search = _search_text(text)
        candidates: list[_Span] = list(_address_spans(search))
        for rule in _RULES:
            candidates.extend(_rule_spans(rule, search))

        taken = bytearray(len(text))
        accepted: list[_Span] = []
        for span in candidates:
            if span.end <= span.start or span.end > len(text):
                continue
            if taken.find(1, span.start, span.end) != -1:
                continue
            taken[span.start : span.end] = b"\x01" * (span.end - span.start)
            accepted.append(span)
        accepted.sort(key=lambda item: item.start)
        return accepted


def _search_text(text: str) -> str:
    """Return the folded copy used for matching, or the original if unusable.

    ``fold`` is expected to preserve length; the guard keeps the offsets honest
    if an exotic code point ever expands under case mapping, at the cost of
    matching accented labels less reliably in that one case.
    """
    folded = fold(text)
    return folded if len(folded) == len(text) else text


def _rule_spans(rule: _Rule, search: str) -> Iterator[_Span]:
    """Yield every span a single rule claims in ``search``."""
    for match in rule.pattern.finditer(search):
        if rule.guard is not None and not rule.guard(match.group(0)):
            continue
        start, end = match.span(rule.value_group) if rule.value_group is not None else match.span()
        if start < 0:
            continue
        if rule.trim_trailing:
            while end > start and search[end - 1] in TRAILING_PUNCTUATION:
                end -= 1
        yield _Span(start, end, rule.placeholder, rule.field)


def _address_spans(search: str) -> Iterator[_Span]:
    """Yield one span per line that reads like a postal address.

    Addresses are handled per line rather than per token because the pieces
    (street, number, flat, postal code, province) carry no meaning alone and a
    partial mask would still identify the household.
    """
    offset = 0
    for line in search.split("\n"):
        span = _address_span_for_line(line, offset)
        if span is not None:
            yield span
        offset += len(line) + 1


def _address_span_for_line(line: str, offset: int) -> _Span | None:
    if len(line.strip()) < MIN_ADDRESS_LINE_CHARS:
        return None
    labelled = _ADDRESS_LABEL_RE.match(line)
    if labelled is not None:
        start, end = labelled.span("value")
        return _Span(offset + start, offset + end, ADDRESS_PLACEHOLDER, "addresses")
    if not _looks_like_address(line):
        return None
    start = offset + len(line) - len(line.lstrip())
    return _Span(start, offset + len(line.rstrip()), ADDRESS_PLACEHOLDER, "addresses")


def _looks_like_address(line: str) -> bool:
    if _ADDRESS_STRONG_RE.search(line) or _POSTAL_PROVINCE_RE.search(line):
        return True
    return len(_ADDRESS_WEAK_RE.findall(line)) >= 2


def _apply_spans(text: str, spans: list[_Span]) -> str:
    """Rebuild ``text`` with every accepted span replaced, left to right."""
    if not spans:
        return text
    parts: list[str] = []
    cursor = 0
    for span in spans:
        parts.append(text[cursor : span.start])
        parts.append(span.replacement)
        cursor = span.end
    parts.append(text[cursor:])
    return "".join(parts)
