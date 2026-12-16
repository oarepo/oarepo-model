# SPDX-FileCopyrightText: 2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

from __future__ import annotations

import pytest

from oarepo_model.datatypes import vocabularies
from oarepo_model.datatypes.vocabularies import SubjectsVocabularyLabels


@pytest.mark.parametrize(
    ("vocabulary_type", "service_id"),
    [
        # specialized vocabularies have their own service and index
        ("affiliations", "affiliations"),
        ("funders", "funders"),
        ("subjects", "subjects"),
        # generic vocabularies go through the default vocabularies service
        ("languages", None),
    ],
)
def test_facet_labels_use_vocabulary_service(datatype_registry, vocabulary_type, service_id):
    """Facet labels must be looked up in the service that actually holds the vocabulary.

    Subjects used to be looked up in the generic vocabularies service, found nothing,
    and the facet showed raw ids instead of labels.
    """
    vocabulary_type_ = datatype_registry.get_type("vocabulary")
    labels = vocabulary_type_._get_facet_kwargs("metadata.x", {"vocabulary-type": vocabulary_type})["value_labels"]
    assert labels.vocabulary == vocabulary_type
    assert labels.service_id == service_id


@pytest.mark.parametrize(
    ("vocab", "expected"),
    [
        ({"id": "hrt", "subject": "Heart", "title": {"en": "Heart (title)"}}, "localized:Heart (title)"),
        ({"id": "ab", "subject": "Agricultural biotechnology"}, "Agricultural biotechnology"),
        ({"id": "ab", "subject": "Agricultural biotechnology", "title": {}}, "Agricultural biotechnology"),
        ({"id": "xx"}, "xx"),
    ],
)
def test_subjects_label_fallback(monkeypatch, vocab, expected):
    """Subject 'title' is optional in invenio - the label must not crash without it."""
    monkeypatch.setattr(vocabularies, "lazy_get_label", lambda title: f"localized:{title['en']}")
    labels = SubjectsVocabularyLabels()
    assert labels.fields == ("id", "title", "subject", "pid")
    assert labels._vocab_to_label(vocab) == expected
