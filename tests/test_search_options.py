# SPDX-FileCopyrightText: 2025-2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

"""Draft and record search options must run the same parameter interpreters and extra sort options.

The interpreters registered on `extra_param_interpreter_classes` (the geo ones by
`GeoPreset`) and the sort options on `extra_sort_options` are consumed by both
`RecordSearchOptions` and `DraftSearchOptions`; draft search is the same query
language as record search, so anything registered must be honoured by both.
"""

from __future__ import annotations

import inspect

from oarepo_runtime.services.facets.params import GroupedFacetsParam

from oarepo_model.api import model
from oarepo_model.customizations import AddToDictionary
from oarepo_model.presets.drafts import drafts_preset
from oarepo_model.presets.records_resources import records_resources_preset
from oarepo_model.presets.records_resources.services.records.params.spherical import (
    GeoDistanceParam,
)


def _model(name: str, customizations=()):
    return model(
        name=name,
        version="1.0.0",
        presets=[records_resources_preset, drafts_preset],
        types=[{"Metadata": {"properties": {"title": {"type": "keyword"}}}}],
        metadata_type="Metadata",
        customizations=list(customizations),
    )


def test_draft_and_record_search_options_resolve_the_same_interpreters():
    """Apart from the drafts' own AllVersionsParam, both must run the same interpreters."""
    m = _model("search_options_same_interpreters")

    record = m.RecordSearchOptions().params_interpreters_cls
    draft = [clazz for clazz in m.DraftSearchOptions().params_interpreters_cls if inspect.isclass(clazz)]

    assert draft == record


def test_geo_interpreters_are_registered_on_draft_search_options():
    m = _model("search_options_draft_geo")

    extra = m.RecordSearchOptions().extra_param_interpreter_classes
    assert GeoDistanceParam in extra, "the test model must actually register extra interpreters"

    draft = m.DraftSearchOptions().params_interpreters_cls
    assert set(extra) <= set(draft)


def test_extra_interpreters_run_before_the_facets_interpreter():
    m = _model("search_options_interpreter_order")

    for options in (m.RecordSearchOptions(), m.DraftSearchOptions()):
        classes = options.params_interpreters_cls
        assert classes.index(GeoDistanceParam) < classes.index(GroupedFacetsParam)


def test_extra_sort_option_is_offered_next_to_the_default_ones_in_record_and_draft_search():
    m = _model(
        "search_options_extra_sort",
        [AddToDictionary("extra_sort_options", key="title", value={"title": "Title", "fields": ["metadata.title"]})],
    )

    record = m.RecordSearchOptions().sort_options
    draft = m.DraftSearchOptions().sort_options

    assert record["title"] == draft["title"] == {"title": "Title", "fields": ["metadata.title"]}
    assert {"bestmatch", "newest", "oldest"} <= record.keys()
    assert {"bestmatch", "updated-desc", "version"} <= draft.keys()
