"""Skill taxonomy: indexing, alias resolution, ambiguity rules and loading."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.domain.enums import SkillCategory
from app.nlp.taxonomy import AmbiguityRule, SkillTaxonomy, get_taxonomy, load_taxonomy
from app.nlp.text_preprocessor import normalize_term, squash

# --------------------------------------------------------------- helpers


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _minimal_taxonomy(tmp_path: Path, **overrides: Any) -> Path:
    payload: dict[str, Any] = {
        "version": "9.9.9",
        "skills": [
            {"canonical_name": "Python", "category": "Programming Languages", "aliases": ["py3"]},
        ],
    }
    payload.update(overrides)
    return _write_json(tmp_path / "taxonomy.json", payload)


def _aliases(tmp_path: Path, **payload: Any) -> Path:
    return _write_json(tmp_path / "aliases.json", dict(payload))


# ------------------------------------------------------- alias resolution
@pytest.mark.parametrize(
    ("surface_form", "canonical_name"),
    [
        ("Postgres", "PostgreSQL"),
        ("postgres", "PostgreSQL"),
        ("K8s", "Kubernetes"),
        ("JS", "JavaScript"),
        ("ReactJS", "React"),
        ("react.js", "React"),
        ("makine öğrenmesi", "Machine Learning"),
        ("Makine Öğrenmesi", "Machine Learning"),
        ("Node", "Node.js"),
        ("NodeJS", "Node.js"),
        ("Node.JS", "Node.js"),
        ("yapay zeka", "Machine Learning"),
        ("amazon web services", "AWS"),
        ("restful api", "REST API"),
        ("OOP", "Object Oriented Programming"),
        (".NET", ".NET"),
        ("C++", "C++"),
        ("c#", "C#"),
    ],
)
def test_alias_resolution(taxonomy: SkillTaxonomy, surface_form: str, canonical_name: str) -> None:
    definition = taxonomy.resolve(surface_form)
    assert definition is not None, f"{surface_form!r} did not resolve"
    assert definition.canonical_name == canonical_name


def test_unknown_and_blank_surface_forms_resolve_to_none(taxonomy: SkillTaxonomy) -> None:
    assert taxonomy.resolve("Fictional Framework 9000") is None
    assert taxonomy.resolve("   ") is None
    assert taxonomy.resolve("") is None


def test_every_declared_alias_resolves_back_to_its_own_skill(taxonomy: SkillTaxonomy) -> None:
    """The shipped data file must not contain a surface form another skill steals."""
    unresolved: list[tuple[str, str, str | None]] = []
    for definition in taxonomy:
        for alias in (definition.canonical_name, *definition.aliases):
            found = taxonomy.resolve(alias)
            if found is None or found.canonical_name != definition.canonical_name:
                unresolved.append(
                    (definition.canonical_name, alias, found.canonical_name if found else None)
                )
    assert unresolved == []


def test_longest_surface_form_wins_a_key_collision(taxonomy: SkillTaxonomy) -> None:
    """``rest`` is an alias of ``REST API``; no bare ``REST`` skill may exist."""
    assert taxonomy.by_canonical("REST") is None
    rest = taxonomy.resolve("REST")
    assert rest is not None
    assert rest.canonical_name == "REST API"
    assert taxonomy.resolve("REST API") is rest


def test_by_canonical_returns_none_for_an_unknown_name(taxonomy: SkillTaxonomy) -> None:
    assert taxonomy.by_canonical("Definitely Not A Skill") is None
    assert taxonomy.by_canonical("Python") is not None


# ------------------------------------------------------------- structure
def test_scan_order_is_sorted_longest_first(taxonomy: SkillTaxonomy) -> None:
    lengths = [len(key) for key, _ in taxonomy.scan_order]
    assert lengths == sorted(lengths, reverse=True)
    assert lengths[0] > lengths[-1]


def test_scan_order_covers_exactly_the_indexed_keys(taxonomy: SkillTaxonomy) -> None:
    assert {key for key, _ in taxonomy.scan_order} == set(taxonomy.all_keys)
    assert len(taxonomy.scan_order) == len(taxonomy.all_keys)


def test_canonical_names_are_unique(taxonomy: SkillTaxonomy) -> None:
    names = [definition.canonical_name for definition in taxonomy]
    assert len(names) == len(set(names)) == len(taxonomy)


def test_categories_partition_the_taxonomy(taxonomy: SkillTaxonomy) -> None:
    grouped = taxonomy.categories()
    assert sum(len(items) for items in grouped.values()) == len(taxonomy)
    assert set(grouped) <= set(SkillCategory)
    assert SkillCategory.SOFT_SKILLS in grouped


def test_soft_skill_flag_follows_the_category(taxonomy: SkillTaxonomy) -> None:
    communication = taxonomy.by_canonical("Communication")
    python = taxonomy.by_canonical("Python")
    assert communication is not None
    assert python is not None
    assert communication.is_soft_skill is True
    assert python.is_soft_skill is False


def test_keys_and_squashed_keys_are_normalised_forms(taxonomy: SkillTaxonomy) -> None:
    node = taxonomy.by_canonical("Node.js")
    assert node is not None
    assert node.keys == {"node.js", "nodejs", "node js", "node"}
    assert node.squashed_keys == {"nodejs", "node"}
    assert node.longest_key_length == len("node.js")
    for key in node.keys:
        assert normalize_term(key) == key
    for key in node.squashed_keys:
        assert squash(key) == key


def test_an_empty_taxonomy_is_usable() -> None:
    empty = SkillTaxonomy([], {}, (), "0")
    assert len(empty) == 0
    assert list(empty) == []
    assert empty.resolve("Python") is None


# ----------------------------------------------------------- ambiguity
def test_cv_is_an_ambiguous_term_requiring_vision_context(taxonomy: SkillTaxonomy) -> None:
    """``CV`` means "özgeçmiş" far more often than it means Computer Vision."""
    assert taxonomy.is_ambiguous("CV") is True
    rule = taxonomy.ambiguity_rule("CV")
    assert rule is not None
    assert rule.canonical_name == "Computer Vision"
    assert rule.is_satisfied("CV'mi ekte gönderiyorum, teşekkürler.") is False
    assert rule.is_satisfied("OpenCV ile CV projeleri geliştirdim.") is True


@pytest.mark.parametrize("term", ["cv", "CV", "c", "C", "go", "Go", "ml", "ML", "r", "R"])
def test_ambiguity_lookup_is_case_and_accent_insensitive(
    taxonomy: SkillTaxonomy, term: str
) -> None:
    assert taxonomy.is_ambiguous(term) is True
    assert taxonomy.ambiguity_rule(term) is not None


def test_unambiguous_terms_have_no_rule(taxonomy: SkillTaxonomy) -> None:
    assert taxonomy.is_ambiguous("Python") is False
    assert taxonomy.ambiguity_rule("Kubernetes") is None


def test_ambiguity_rule_folds_the_context_before_matching() -> None:
    rule = AmbiguityRule(
        term="cv",
        canonical_name="Computer Vision",
        require_context=("goruntu", "opencv"),
    )
    assert rule.is_satisfied("Görüntü İşleme projesi") is True
    assert rule.is_satisfied("Özgeçmişimi ekte gönderiyorum") is False


def test_negative_contexts_are_stored_folded(taxonomy: SkillTaxonomy) -> None:
    assert "bilgisi aranmamaktadir" in taxonomy.negative_contexts
    assert "not required" in taxonomy.negative_contexts
    for marker in taxonomy.negative_contexts:
        assert marker == marker.lower()
        assert marker.isascii()


# --------------------------------------------------------------- loading
def test_get_taxonomy_is_a_process_wide_singleton() -> None:
    assert get_taxonomy() is get_taxonomy()
    assert load_taxonomy() is not get_taxonomy()


def test_load_taxonomy_reads_version_and_negative_contexts(tmp_path: Path) -> None:
    loaded = load_taxonomy(
        _minimal_taxonomy(tmp_path),
        _aliases(tmp_path, negative_contexts=["ARANMIYOR", "Gerekmiyor"]),
    )
    assert loaded.version == "9.9.9"
    assert loaded.negative_contexts == ("aranmiyor", "gerekmiyor")
    assert len(loaded) == 1


def test_load_taxonomy_defaults_the_version_when_absent(tmp_path: Path) -> None:
    taxonomy_file = _write_json(
        tmp_path / "taxonomy.json",
        {"skills": [{"canonical_name": "Go", "category": "Programming Languages"}]},
    )
    loaded = load_taxonomy(taxonomy_file, _aliases(tmp_path))
    assert loaded.version == "0"
    definition = loaded.resolve("go")
    assert definition is not None
    assert definition.aliases == ()


def test_load_taxonomy_merges_duplicate_canonical_entries(tmp_path: Path) -> None:
    taxonomy_file = _minimal_taxonomy(
        tmp_path,
        skills=[
            {"canonical_name": "Python", "category": "Programming Languages", "aliases": ["py3"]},
            {
                "canonical_name": "Python",
                "category": "Programming Languages",
                "aliases": ["python-lang"],
            },
        ],
    )
    loaded = load_taxonomy(taxonomy_file, _aliases(tmp_path))
    assert len(loaded) == 1
    for alias in ("py3", "python-lang", "Python"):
        definition = loaded.resolve(alias)
        assert definition is not None
        assert definition.canonical_name == "Python"


def test_load_taxonomy_adds_synthetic_skills_and_extra_aliases(tmp_path: Path) -> None:
    loaded = load_taxonomy(
        _minimal_taxonomy(tmp_path),
        _aliases(
            tmp_path,
            synthetic_skills=[
                {"canonical_name": "Algorithms", "category": "Programming Languages"}
            ],
            extra_aliases={"algoritmalar": "Algorithms", "yılan dili": "Python"},
        ),
    )
    assert len(loaded) == 2
    algorithms = loaded.resolve("algoritmalar")
    python = loaded.resolve("yılan dili")
    assert algorithms is not None
    assert python is not None
    assert algorithms.canonical_name == "Algorithms"
    assert python.canonical_name == "Python"


def test_load_taxonomy_rejects_an_extra_alias_for_an_unknown_skill(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="extra_aliases references unknown canonical skill"):
        load_taxonomy(
            _minimal_taxonomy(tmp_path),
            _aliases(tmp_path, extra_aliases={"k8s": "Kubernetes"}),
        )


def test_load_taxonomy_rejects_an_ambiguous_term_for_an_unknown_skill(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="ambiguous_terms references unknown canonical skill"):
        load_taxonomy(
            _minimal_taxonomy(tmp_path),
            _aliases(
                tmp_path,
                ambiguous_terms={
                    "cv": {"canonical_name": "Computer Vision", "require_context": ["opencv"]}
                },
            ),
        )


def test_load_taxonomy_indexes_ambiguous_terms_on_their_normalised_form(tmp_path: Path) -> None:
    loaded = load_taxonomy(
        _minimal_taxonomy(tmp_path),
        _aliases(
            tmp_path,
            ambiguous_terms={
                "PY": {"canonical_name": "Python", "require_context": ["Pip", "DJANGO"]}
            },
        ),
    )
    rule = loaded.ambiguity_rule("py")
    assert rule is not None
    assert rule.require_context == ("pip", "django")
    assert rule.is_satisfied("Django ile geliştirme") is True
