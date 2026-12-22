# SPDX-FileCopyrightText: 2025-2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

"""Reference to a controlled vocabulary term: ``vocabulary``.

A ``pid-relation`` to a term of the vocabulary given in ``vocabulary-type``. The
client sends only the term id (``{"id": "en"}``); the rest is copied from the term
when the record is saved.

- Generic vocabularies (``languages``, ``resourcetypes``, ...) copy the term's
  ``title`` and are serialized for the UI as ``{id, title_l10n}``.
- ``affiliations``, ``funders``, ``awards`` and ``subjects`` use Invenio's own schemas
  and copy their predefined fields (e.g. ``name`` and ``identifiers``).

``keys`` adds fields to copy. ``props`` (the whole dictionary) and
``props.<name>`` (a single value, indexed as ``keyword``) need no type definition.
A facet is generated on ``<field>.id`` with labels from the vocabulary, plus one for
each added keyword key such as ``props.<name>``.

Example (model YAML):

```yaml
language:
  type: vocabulary
  vocabulary-type: languages
affiliation:
  type: vocabulary
  vocabulary-type: affiliations
resource_type:
  type: vocabulary
  vocabulary-type: resourcetypes
  keys: ["id", "props.csl"]
```

See https://nrp-cz.github.io/docs/customize/model_backend/model_reference#vocabulary
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast, override

from invenio_vocabularies.services.facets import VocabularyLabels, lazy_get_label

from .base import FacetMixin
from .relations import PIDRelation

if TYPE_CHECKING:
    from collections.abc import Mapping

    from invenio_records_resources.records.systemfields.pid import PIDFieldContext
    from marshmallow import Schema

    from oarepo_model.utils import ArrayPathMember


#: Vocabulary types that ship their own (invenio contrib) relation schema and
#: representation. They must not fall back to the generic ``{id, title_l10n}``
#: handling, as their stored shape differs (e.g. affiliations/funders use
#: ``name`` rather than ``title``).
SPECIALIZED_VOCABULARY_TYPES = ("affiliations", "funders", "awards", "subjects")


class SubjectsVocabularyLabels(VocabularyLabels):
    """Facet labels for the ``subjects`` vocabulary.

    Subjects live in their own service and index (not in the generic
    vocabularies one), so they must be looked up through the ``subjects``
    service. A subject's ``title`` (localized) is optional, while ``subject``
    (plain string) is always present - the label falls back to it. ``pid`` is
    fetched too: the subjects service builds a ``self`` link for every hit and
    fails without it.
    """

    def __init__(self, **kwargs: Any) -> None:
        """Initialize the labels for the subjects service."""
        super().__init__("subjects", service_id="subjects", **kwargs)
        # a tuple, as upstream uses: it is part of a hashed cache key (the stub's list[str] is wrong)
        self.fields = ("id", "title", "subject", "pid")  # ty: ignore[invalid-assignment]

    def _vocab_to_label(self, vocab: Mapping[str, Any]) -> Any:
        """Return the localized title, falling back to the plain subject string."""
        if vocab.get("title"):
            return lazy_get_label(vocab["title"])
        return vocab.get("subject") or vocab["id"]


class VocabularyDataType(FacetMixin, PIDRelation):
    """A reference to a controlled vocabulary.

    Usage:
    ```yaml
    a:
        type: vocabulary
        vocabulary-type: languages
    ```

    As vocabulary inherits from RelationDataType, you can use parameters from
    relations as well, such as `keys`, `pid_field`, `cache_key`, etc.
    """

    TYPE = "vocabulary"

    @override
    def _default_key_properties(self, element: dict[str, Any]) -> Mapping[str, dict[str, Any]]:
        """Vocabulary-type-specific default fields, over PIDRelation's searchable 'id'.

        The 'id' handling is inherited from PIDRelation._default_key_properties
        (searchable/facetable - a vocabulary's target is always known, so no
        override is needed for it).
        """
        vocabulary_fields = (
            default_vocabulary_fields_in_relations.get(element["vocabulary-type"])
            or default_vocabulary_fields_in_relations["*"]
        )
        return {
            **super()._default_key_properties(element),
            **{key: value for prop in vocabulary_fields for key, value in prop.items()},
        }

    @override
    def _lookup_target_element(
        self,
        properties: dict[str, Any],
        key: str,
        types: Mapping[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Resolve 'props' keys, which vocabularies declare as a free-form string dict.

        A vocabulary has no oarepo model to introspect, so 'props' (copied as a whole)
        maps to a dynamic object and 'props.<name>' (a single string value) to keyword.
        """
        if key == "props":
            return {"type": "dynamic-object"}
        if key.startswith("props."):
            return {"type": "keyword"}
        return super()._lookup_target_element(properties, key, types=types)

    @override
    def create_marshmallow_schema(self, element: dict[str, Any]) -> type[Schema]:
        match element["vocabulary-type"]:
            case "affiliations":
                from invenio_vocabularies.contrib.affiliations.schema import (
                    AffiliationRelationSchema,
                )

                return cast("type[Schema]", AffiliationRelationSchema)
            case "funders":
                from invenio_vocabularies.contrib.funders.schema import (
                    FunderRelationSchema,
                )

                return cast("type[Schema]", FunderRelationSchema)
            case "awards":
                from invenio_vocabularies.contrib.awards.schema import (
                    AwardRelationSchema,
                )

                return cast("type[Schema]", AwardRelationSchema)
            case "subjects":
                from invenio_vocabularies.contrib.subjects.schema import (
                    SubjectRelationSchema,
                )

                return cast("type[Schema]", SubjectRelationSchema)
            case _generic:
                return super().create_marshmallow_schema(element)

    @override
    def create_ui_marshmallow_schema(self, element: dict[str, Any]) -> type[Schema]:
        # The generic i18ndict UI serialization is not implemented yet (returns {}),
        # so without this a vocabulary reference would emit an empty `ui` block.
        # Emit the standard {id, title_l10n} UI representation for *generic* vocabularies.
        # For specialized contrib vocabularies, keep the existing UI serialization behavior.
        if element["vocabulary-type"] in SPECIALIZED_VOCABULARY_TYPES:
            return super().create_ui_marshmallow_schema(element)

        from invenio_vocabularies.resources.schema import VocabularyL10Schema

        return cast("type[Schema]", VocabularyL10Schema)

    @override
    def _relation_key_names(
        self,
        element: dict[str, Any],
        path: list[ArrayPathMember],
    ) -> list[str]:
        names = self._key_names(element.get("keys", [])) | self._default_key_properties(element).keys()
        return sorted(names)

    @override
    def _relation_pid_field(
        self,
        element: dict[str, Any],
        path: list[ArrayPathMember],
    ) -> PIDFieldContext:
        match element["vocabulary-type"]:
            case "affiliations":
                from invenio_vocabularies.contrib.affiliations.api import Affiliation

                return Affiliation.pid
            case "funders":
                from invenio_vocabularies.contrib.funders.api import Funder

                return Funder.pid
            case "awards":
                from invenio_vocabularies.contrib.awards.api import Award

                return Award.pid
            case "subjects":
                from invenio_vocabularies.contrib.subjects.api import Subject

                return Subject.pid
            case vocab_type:
                from invenio_vocabularies.records.api import Vocabulary

                return cast(
                    "PIDFieldContext",
                    Vocabulary.pid.with_type_ctx(vocab_type),
                )

    @override
    def _relation_cache_key(
        self,
        element: dict[str, Any],
        path: list[ArrayPathMember],
    ) -> str | None:
        return super()._relation_cache_key(element, path) or element["vocabulary-type"]

    @override
    def get_facet(
        self,
        path: str,
        element: dict[str, Any],
        nested_facets: list[Any],
        facets: dict[str, list],
        path_suffix: str = "",
        ignored_keys: set[str] | None = None,
    ) -> Any:
        # MRO puts FacetMixin before PIDRelation (see class VocabularyDataType
        # bases below), so super() here is FacetMixin.get_facet - a leaf
        # implementation that produces a single facet for this vocabulary
        # reference itself (not a recursive property walk).
        facets = super().get_facet(
            path,
            element,
            nested_facets,
            facets,
            path_suffix=path_suffix or ".id",
        )
        # User-declared 'keys' (e.g. "props.alpha3") get facets like any pid-relation's
        # keys; the default ones (id, title, specialized-vocabulary fields) are skipped
        # so that a vocabulary without extra keys still has only the facet above.
        return PIDRelation.get_facet(
            self,
            path,
            element,
            nested_facets,
            facets,
            ignored_keys={*(ignored_keys or ()), *self._default_key_properties(element)},
        )

    @override
    def _get_facet_kwargs(
        self,
        path: str,
        element: dict[str, Any],
    ) -> dict[str, Any]:
        vocabulary_type = element["vocabulary-type"]

        if vocabulary_type in {"affiliations", "funders"}:
            return {
                "value_labels": VocabularyLabels(
                    vocabulary_type,
                    service_id=vocabulary_type,
                ),
            }

        if vocabulary_type == "subjects":
            return {"value_labels": SubjectsVocabularyLabels()}

        return {"value_labels": VocabularyLabels(vocabulary_type)}


default_vocabulary_fields_in_relations: dict[str, list[dict[str, Any]]] = {
    "affiliations": [
        {
            "identifiers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "scheme": {"type": "keyword"},
                        "identifier": {"type": "keyword"},
                    },
                },
            },
        },
        {"name": {"type": "keyword"}},
    ],
    "funders": [
        {
            "identifiers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "scheme": {"type": "keyword"},
                        "identifier": {"type": "keyword"},
                    },
                },
            },
        },
        {"name": {"type": "keyword"}},
    ],
    "awards": [
        {"title": {"type": "i18ndict"}},
        {"number": {"type": "keyword"}},
        {
            "identifiers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "scheme": {"type": "keyword"},
                        "identifier": {"type": "keyword"},
                    },
                },
            },
        },
        {"acronym": {"type": "keyword"}},
        {"program": {"type": "keyword"}},
        {
            "subjects": {
                "type": "array",
                "items": {"type": "vocabulary", "vocabulary-type": "subjects"},
            },
        },
        {
            "organizations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "scheme": {"type": "keyword"},
                        "id": {"type": "keyword"},
                        "organization": {"type": "keyword"},
                    },
                },
            },
        },
    ],
    "subjects": [
        {"subject": {"type": "keyword"}},
        {"scheme": {"type": "keyword"}},
        {"props": {"type": "dynamic-object"}},
    ],
    "*": [{"title": {"type": "i18ndict"}}],
}
