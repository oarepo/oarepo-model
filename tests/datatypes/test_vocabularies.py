# SPDX-FileCopyrightText: 2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

from __future__ import annotations

import pytest

from oarepo_model.datatypes import vocabularies
from oarepo_model.datatypes.vocabularies import AwardsVocabularyLabels


@pytest.mark.parametrize(
    ("vocabulary_type", "service_id"),
    [
        # specialized vocabularies have their own service and index
        ("affiliations", "affiliations"),
        ("funders", "funders"),
        ("awards", "awards"),
        # generic vocabularies go through the default vocabularies service
        ("languages", None),
    ],
)
def test_facet_labels_use_vocabulary_service(datatype_registry, vocabulary_type, service_id):
    """Facet labels must be looked up in the service that actually holds the vocabulary.

    Awards used to be looked up in the generic vocabularies service, where they are
    not, and the facet failed with "Facet awards not found".
    """
    vocabulary_type_ = datatype_registry.get_type("vocabulary")
    labels = vocabulary_type_._get_facet_kwargs("metadata.x", {"vocabulary-type": vocabulary_type})["value_labels"]
    assert labels.vocabulary == vocabulary_type
    assert labels.service_id == service_id


@pytest.mark.parametrize(
    ("vocab", "expected"),
    [
        ({"id": "a::1", "number": "1", "title": {"en": "Award"}}, "localized:Award"),
        ({"id": "a::1", "number": "1"}, "1"),
        ({"id": "a::1", "number": "1", "title": {}}, "1"),
        ({"id": "a::1"}, "a::1"),
    ],
)
def test_awards_label_fallback(monkeypatch, vocab, expected):
    """Award 'title' is optional in invenio (a number is enough) - the label must not crash without it."""
    monkeypatch.setattr(vocabularies, "lazy_get_label", lambda title: f"localized:{title['en']}")
    labels = AwardsVocabularyLabels()
    assert labels.fields == ("id", "title", "number")
    assert labels._vocab_to_label(vocab) == expected
