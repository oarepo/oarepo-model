# SPDX-FileCopyrightText: 2025-2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

from __future__ import annotations

from invenio_records_resources.proxies import current_service_registry


def test_vocabularies(
    app,
    identity_simple,
    empty_model,
    vocabulary_model,
    vocabulary_fixtures,
    search,
    search_clear,
    location,
):
    record_with_vocabulary_service = vocabulary_model.proxies.current_service

    vocabulary_rec = record_with_vocabulary_service.create(
        identity_simple,
        {
            "files": {
                "enabled": False,
            },
            "metadata": {
                "language": {
                    "id": "en",
                },
                "language_prop": {"id": "en"},
                "language_props": {"id": "en"},
                "affiliation": {"id": "02ex6cf31"},
                "funder": {
                    "id": "05k73zm37",
                },
                "award": {
                    "id": "01cwqze88::1R01HL141112-01",
                },
                "subject": {"id": "ab"},
            },
        },
    )

    md = vocabulary_rec.data["metadata"]

    assert md == {
        "language": {"id": "en", "title": {"cs": "Angličtina", "en": "English"}},
        "language_prop": {"id": "en", "title": {"cs": "Angličtina", "en": "English"}, "props": {"alpha3": "eng"}},
        "language_props": {"id": "en", "title": {"cs": "Angličtina", "en": "English"}, "props": {"alpha3": "eng"}},
        "affiliation": {
            "id": "02ex6cf31",
            "name": "Brookhaven National Laboratory",
            "identifiers": [{"scheme": "ror", "identifier": "02ex6cf31"}],
        },
        "funder": {
            "id": "05k73zm37",
            "name": "Academy of Finland",
        },
        "award": {
            "id": "01cwqze88::1R01HL141112-01",
            "title": {
                "en": "Studies of mRNA translational regulations in erythropoiesis",
            },
            "number": "1R01HL141112-01",
            "identifiers": [
                {"scheme": "doi", "identifier": "10.1234/01cwqze88::1R01HL141112-01"},
            ],
            "acronym": "mRNA",
            "program": "NATIONAL_HEART,_LUNG,_AND_BLOOD_INSTITUTE",
        },
        "subject": {
            "id": "ab",
            "subject": "Agricultural biotechnology",
            "scheme": "FOS",
            "props": {
                "classification": "FOS",
            },
        },
    }

    # props copied via 'keys' are indexed and searchable (issue #140)
    vocabulary_model.Record.index.refresh()
    for field in ("language_prop", "language_props"):
        hits = record_with_vocabulary_service.search(
            identity_simple, params={"q": f"metadata.{field}.props.alpha3:eng"}
        )
        assert hits.total == 1, field

    # a single declared props key also gets a facet
    facet = "metadata.language_prop.props.alpha3"
    assert record_with_vocabulary_service.search(identity_simple, facets={facet: ["eng"]}).total == 1
    assert record_with_vocabulary_service.search(identity_simple, facets={facet: ["ces"]}).total == 0


def test_subjects_facet_labels(
    app,
    identity_simple,
    empty_model,
    vocabulary_model,
    vocabulary_fixtures,
    search,
    search_clear,
    location,
):
    """Subjects facet shows labels, not ids.

    Subjects live in their own service/index, not in the generic vocabularies one -
    looking them up there found nothing and the UI fell back to raw ids.
    """
    # the fixture loader does not refresh the subjects index
    current_service_registry.get("subjects").record_cls.index.refresh()

    service = vocabulary_model.proxies.current_service
    for subject_id in ("ab", "hrt"):
        service.create(
            identity_simple,
            {"files": {"enabled": False}, "metadata": {"subject": {"id": subject_id}}},
        )
    vocabulary_model.Record.index.refresh()

    buckets = service.search(identity_simple).to_dict()["aggregations"]["metadata.subject"]["buckets"]
    labels = {b["key"]: str(b["label"]) for b in buckets}
    assert labels == {
        # no title in the vocabulary -> falls back to the plain 'subject' string
        "ab": "Agricultural biotechnology",
        # localized title wins over 'subject'
        "hrt": "Heart (title)",
    }
