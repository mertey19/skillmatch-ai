"""Cutting a posting into blocks and into level-annotated requirement items.

A block inherits its requirement level from its heading ("Aranan Nitelikler"
→ required, "Tercih Sebebi" → preferred, anything else → unspecified) and
every bullet inside it may override that level with a marker of its own. The
duty bullets are read out of the same blocks, so they live here too.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.domain.enums import RequirementLevel
from app.nlp.experience_extractor import best_marker, compile_markers
from app.nlp.section_detector import HeadingVocabulary
from app.nlp.text_preprocessor import (
    extract_bullets,
    fold,
    is_bullet_line,
    split_lines,
    split_sentences,
    strip_bullet,
)
from app.parsers.job.text import unique_folded

# --------------------------------------------------------------- block keys
JOB_KEY_RESPONSIBILITIES = "responsibilities"
JOB_KEY_REQUIRED = "required"
JOB_KEY_PREFERRED = "preferred"
#: Blocks that describe the employer rather than the job. Experience,
#: education and language expectations are not read out of them: "üniversite
#: iş birlikleri" in a company blurb is not an education requirement.
NON_BODY_BLOCK_KEYS: frozenset[str] = frozenset({"benefits", "company"})

_LEVEL_BY_BLOCK_KEY: Mapping[str, RequirementLevel] = {
    JOB_KEY_REQUIRED: RequirementLevel.REQUIRED,
    JOB_KEY_PREFERRED: RequirementLevel.PREFERRED,
}

# ------------------------------------------------------------------- tuning
#: Requirement markers dropped before compilation. Marker matching tolerates a
#: short inflectional suffix, which turns "artı" into "artık" ("from now on")
#: and would silently downgrade a hard requirement to a nice-to-have. The
#: inflected forms that matter ("artıdır") are separate vocabulary entries.
UNSAFE_REQUIREMENT_MARKERS: frozenset[str] = frozenset({"arti"})

#: Shorter fragments are punctuation, not a requirement item.
MIN_ITEM_CHARS = 3
#: A line at least this long that does not close a sentence was wrapped by a
#: page width, not written as a list item: bullet-less enumerations ("Kod
#: incelemesi yapmak") are far shorter than the width text wraps at. Re-joining
#: those lines is what keeps a skill in the same item as its "zorunludur".
WRAP_MIN_CHARS = 45
MIN_RESPONSIBILITY_CHARS = 8
MAX_RESPONSIBILITIES = 40

#: Punctuation that closes a sentence, so the next line starts a new thought.
_SENTENCE_END_CHARS = (".", "!", "?", ":", ";", "…")


# ------------------------------------------------------------ value objects
@dataclass(frozen=True, slots=True)
class Block:
    """One heading-delimited region of the posting."""

    key: str | None
    heading: str | None
    content: str
    level: RequirementLevel

    @property
    def is_body(self) -> bool:
        """False for the blocks that describe the employer, not the job."""
        return self.key not in NON_BODY_BLOCK_KEYS


@dataclass(frozen=True, slots=True)
class Item:
    """A single bullet or sentence together with the level that applies to it."""

    text: str
    level: RequirementLevel
    is_body: bool


class BlockReader:
    """Cuts a posting at its headings and annotates the items with a level."""

    def __init__(self, vocabulary: HeadingVocabulary) -> None:
        self._vocabulary = vocabulary
        markers = vocabulary.requirement_markers
        self._required_markers = compile_markers(
            {RequirementLevel.REQUIRED: _safe_markers(markers.get(RequirementLevel.REQUIRED, ()))}
        )
        self._preferred_markers = compile_markers(
            {RequirementLevel.PREFERRED: _safe_markers(markers.get(RequirementLevel.PREFERRED, ()))}
        )

    def split(self, text: str) -> list[Block]:
        """Cut the posting at every recognised block heading."""
        lines = text.splitlines()
        boundaries: list[tuple[int, str, str, str]] = []
        for index, line in enumerate(lines):
            if not line.strip():
                continue
            match = self._vocabulary.match_job_heading_line(line)
            if match is not None:
                boundaries.append((index, match.section_key, match.heading, match.inline_content))

        blocks: list[Block] = []
        first = boundaries[0][0] if boundaries else len(lines)
        preamble = "\n".join(lines[:first]).strip()
        if preamble:
            blocks.append(
                Block(
                    key=None,
                    heading=None,
                    content=preamble,
                    level=RequirementLevel.UNSPECIFIED,
                )
            )

        for position, (index, key, heading, inline) in enumerate(boundaries):
            end = boundaries[position + 1][0] if position + 1 < len(boundaries) else len(lines)
            body = lines[index + 1 : end]
            parts = [inline, *body] if inline else body
            blocks.append(
                Block(
                    key=key,
                    heading=heading,
                    content="\n".join(parts).strip(),
                    level=_LEVEL_BY_BLOCK_KEY.get(key, RequirementLevel.UNSPECIFIED),
                )
            )
        return blocks

    def items(self, blocks: Sequence[Block]) -> list[Item]:
        """Flatten the blocks into level-annotated bullets."""
        items: list[Item] = []
        for block in blocks:
            for text in _split_items(block.content):
                items.append(
                    Item(
                        text=text,
                        level=self._item_level(text, block.level),
                        is_body=block.is_body,
                    )
                )
        return items

    def _item_level(self, text: str, block_level: RequirementLevel) -> RequirementLevel:
        """Let a bullet's own wording override the level of its block.

        A "tercihen" inside a requirements block downgrades that one bullet,
        and it wins over a competing "zorunlu" in an unlabelled block: calling
        a nice-to-have mandatory is the more damaging of the two mistakes.
        """
        folded = fold(text)
        if best_marker(self._preferred_markers, folded) is not None:
            return RequirementLevel.PREFERRED
        if (
            block_level is RequirementLevel.UNSPECIFIED
            and best_marker(self._required_markers, folded) is not None
        ):
            return RequirementLevel.REQUIRED
        return block_level


# --------------------------------------------------------- module helpers
def responsibility_bullets(blocks: Sequence[Block], title: str | None) -> tuple[list[str], bool]:
    """Duty bullets, with a documented fallback for heading-less postings.

    Three of the four semantic comparisons are made against these bullets,
    so a posting that simply never writes "Sorumluluklar" must not lose
    them; the general body is used instead and the caller is told.
    """
    bullets: list[str] = []
    for block in blocks:
        if block.key == JOB_KEY_RESPONSIBILITIES:
            bullets.extend(extract_bullets(_unwrap(block.content)))

    used_fallback = False
    if not bullets:
        used_fallback = True
        for block in blocks:
            if block.key is not None:
                continue
            bullets.extend(extract_bullets(_unwrap(_drop_title_line(block.content, title))))

    cleaned = unique_folded(
        bullet for bullet in bullets if len(bullet.strip()) >= MIN_RESPONSIBILITY_CHARS
    )
    return cleaned[:MAX_RESPONSIBILITIES], used_fallback


def _safe_markers(values: Sequence[str]) -> tuple[str, ...]:
    """Drop the markers whose suffix-tolerant form matches unrelated words."""
    return tuple(value for value in values if value not in UNSAFE_REQUIREMENT_MARKERS)


def _unwrap(content: str) -> str:
    """Re-join the lines a fixed page width cut in the middle of a sentence.

    A continuation is appended to a line only when that line is wide enough to
    have been wrapped and does not end a sentence, and when the continuation is
    not itself a bullet — so a real list, bulleted or not, is left intact.
    """
    joined: list[str] = []
    for raw_line in content.split("\n"):
        line = raw_line.strip()
        previous = joined[-1] if joined else ""
        if (
            line
            and not is_bullet_line(line)
            and len(previous) >= WRAP_MIN_CHARS
            and not previous.endswith(_SENTENCE_END_CHARS)
        ):
            joined[-1] = f"{previous} {line}"
            continue
        joined.append(line)
    return "\n".join(joined)


def _split_items(content: str) -> list[str]:
    """Split a block into the smallest units a requirement level applies to."""
    items: list[str] = []
    for line in split_lines(_unwrap(content)):
        stripped = strip_bullet(line)
        if not stripped:
            continue
        for part in split_sentences(stripped) or [stripped]:
            if len(part) >= MIN_ITEM_CHARS:
                items.append(part)
    return items


def _drop_title_line(content: str, title: str | None) -> str:
    """Remove the leading title line so it cannot pose as a responsibility."""
    if title is None:
        return content
    lines = content.split("\n")
    needle = fold(title)
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if needle in fold(line):
            return "\n".join([*lines[:index], *lines[index + 1 :]])
        break
    return content
