"""Skill taxonomy loading and lookup.

The taxonomy lives in JSON (``app/data/skill_taxonomy.json`` plus the
supplementary ``skill_aliases.json``) so that it can be reviewed, diffed and
extended without touching Python. Nothing here is hard-coded.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import DATA_DIR
from app.domain.enums import SkillCategory
from app.nlp.text_preprocessor import fold, normalize_term, squash

TAXONOMY_FILE = DATA_DIR / "skill_taxonomy.json"
ALIASES_FILE = DATA_DIR / "skill_aliases.json"


@dataclass(frozen=True, slots=True)
class AmbiguityRule:
    """Context requirement for a short or overloaded surface form."""

    term: str
    canonical_name: str
    require_context: tuple[str, ...]

    def is_satisfied(self, context: str) -> bool:
        folded = fold(context)
        return any(marker in folded for marker in self.require_context)


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    """One canonical skill and every surface form that resolves to it."""

    canonical_name: str
    category: SkillCategory
    aliases: tuple[str, ...] = ()
    #: Normalised lookup keys (canonical + aliases).
    keys: frozenset[str] = field(default_factory=frozenset)
    #: Separator-free keys, e.g. ``nodejs`` for ``Node.js``.
    squashed_keys: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_soft_skill(self) -> bool:
        return self.category is SkillCategory.SOFT_SKILLS

    @property
    def longest_key_length(self) -> int:
        return max((len(key) for key in self.keys), default=0)


class SkillTaxonomy:
    """Indexed, read-only view over the skill vocabulary."""

    def __init__(
        self,
        skills: list[SkillDefinition],
        ambiguity_rules: dict[str, AmbiguityRule],
        negative_contexts: tuple[str, ...],
        version: str,
    ) -> None:
        self._skills = skills
        self._by_canonical = {skill.canonical_name: skill for skill in skills}
        self._ambiguity_rules = ambiguity_rules
        self._negative_contexts = negative_contexts
        self._version = version

        exact: dict[str, SkillDefinition] = {}
        squashed: dict[str, SkillDefinition] = {}
        for skill in skills:
            for key in skill.keys:
                # Longer canonical entries win a collision (``rest api`` over ``rest``).
                current = exact.get(key)
                if current is None or skill.longest_key_length > current.longest_key_length:
                    exact[key] = skill
            for key in skill.squashed_keys:
                if key and key not in squashed:
                    squashed[key] = skill
        self._exact = exact
        self._squashed = squashed
        #: Surface forms sorted longest-first, used for greedy phrase scanning.
        self._scan_order: tuple[tuple[str, SkillDefinition], ...] = tuple(
            sorted(exact.items(), key=lambda item: len(item[0]), reverse=True)
        )

    # ------------------------------------------------------------- metadata
    @property
    def version(self) -> str:
        return self._version

    @property
    def negative_contexts(self) -> tuple[str, ...]:
        return self._negative_contexts

    def __len__(self) -> int:
        return len(self._skills)

    def __iter__(self) -> Iterator[SkillDefinition]:
        return iter(self._skills)

    @property
    def scan_order(self) -> tuple[tuple[str, SkillDefinition], ...]:
        return self._scan_order

    @property
    def all_keys(self) -> tuple[str, ...]:
        return tuple(self._exact)

    # --------------------------------------------------------------- lookup
    def by_canonical(self, canonical_name: str) -> SkillDefinition | None:
        return self._by_canonical.get(canonical_name)

    def resolve(self, surface_form: str) -> SkillDefinition | None:
        """Resolve a surface form via exact then separator-free matching."""
        key = normalize_term(surface_form)
        if not key:
            return None
        found = self._exact.get(key)
        if found is not None:
            return found
        return self._squashed.get(squash(surface_form))

    def ambiguity_rule(self, surface_form: str) -> AmbiguityRule | None:
        return self._ambiguity_rules.get(normalize_term(surface_form))

    def is_ambiguous(self, surface_form: str) -> bool:
        return normalize_term(surface_form) in self._ambiguity_rules

    def categories(self) -> dict[SkillCategory, list[SkillDefinition]]:
        grouped: dict[SkillCategory, list[SkillDefinition]] = {}
        for skill in self._skills:
            grouped.setdefault(skill.category, []).append(skill)
        return grouped


def _build_definition(payload: dict[str, object]) -> SkillDefinition:
    canonical = str(payload["canonical_name"])
    category = SkillCategory(str(payload["category"]))
    raw_aliases = payload.get("aliases")
    alias_items: list[object] = list(raw_aliases) if isinstance(raw_aliases, list) else []
    aliases = tuple(str(item) for item in alias_items)

    surface_forms = (canonical, *aliases)
    keys = frozenset(filter(None, (normalize_term(form) for form in surface_forms)))
    squashed_keys = frozenset(filter(None, (squash(form) for form in surface_forms)))
    return SkillDefinition(
        canonical_name=canonical,
        category=category,
        aliases=aliases,
        keys=keys,
        squashed_keys=squashed_keys,
    )


def load_taxonomy(
    taxonomy_file: Path = TAXONOMY_FILE,
    aliases_file: Path = ALIASES_FILE,
) -> SkillTaxonomy:
    """Read both data files and return an indexed taxonomy.

    Raises ``ValueError`` on a malformed file so a broken deployment fails
    loudly at startup rather than silently matching nothing.
    """
    taxonomy_payload = json.loads(taxonomy_file.read_text(encoding="utf-8"))
    alias_payload = json.loads(aliases_file.read_text(encoding="utf-8"))

    entries: list[dict[str, object]] = list(taxonomy_payload["skills"])
    entries.extend(alias_payload.get("synthetic_skills", []))

    definitions: dict[str, SkillDefinition] = {}
    for entry in entries:
        definition = _build_definition(entry)
        existing = definitions.get(definition.canonical_name)
        if existing is None:
            definitions[definition.canonical_name] = definition
        else:
            definitions[definition.canonical_name] = SkillDefinition(
                canonical_name=existing.canonical_name,
                category=existing.category,
                aliases=tuple({*existing.aliases, *definition.aliases}),
                keys=existing.keys | definition.keys,
                squashed_keys=existing.squashed_keys | definition.squashed_keys,
            )

    # Extra aliases may only point at an already declared canonical skill.
    for alias, canonical in alias_payload.get("extra_aliases", {}).items():
        target = definitions.get(str(canonical))
        if target is None:
            raise ValueError(f"extra_aliases references unknown canonical skill: {canonical!r}")
        definitions[target.canonical_name] = SkillDefinition(
            canonical_name=target.canonical_name,
            category=target.category,
            aliases=(*target.aliases, str(alias)),
            keys=target.keys | {normalize_term(str(alias))},
            squashed_keys=target.squashed_keys | {squash(str(alias))},
        )

    rules: dict[str, AmbiguityRule] = {}
    for term, spec in alias_payload.get("ambiguous_terms", {}).items():
        canonical_name = str(spec["canonical_name"])
        if canonical_name not in definitions:
            raise ValueError(
                f"ambiguous_terms references unknown canonical skill: {canonical_name!r}"
            )
        rules[normalize_term(str(term))] = AmbiguityRule(
            term=str(term),
            canonical_name=canonical_name,
            require_context=tuple(fold(item) for item in spec["require_context"]),
        )

    negative = tuple(fold(item) for item in alias_payload.get("negative_contexts", []))
    version = str(taxonomy_payload.get("version", "0"))
    return SkillTaxonomy(list(definitions.values()), rules, negative, version)


@functools.lru_cache(maxsize=1)
def get_taxonomy() -> SkillTaxonomy:
    """Process-wide taxonomy singleton."""
    return load_taxonomy()
