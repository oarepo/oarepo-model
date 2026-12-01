# SPDX-FileCopyrightText: 2025-2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

from __future__ import annotations

import sys
import types
from typing import TYPE_CHECKING, Any

import marshmallow
import pytest

if TYPE_CHECKING:
    from oarepo_model.datatypes.relations import PIDRelation


@pytest.fixture
def datatype_registry():
    from oarepo_model.datatypes.registry import DataTypeRegistry

    registry = DataTypeRegistry()
    registry.load_entry_points()
    return registry


@pytest.fixture
def pid_relation(datatype_registry) -> PIDRelation:
    return datatype_registry.get_type({"type": "pid-relation"})


@pytest.fixture
def register_fake_runtime_model():
    """Register (and clean up) a real 'runtime_models_<name>' module for a test.

    Not a mock - PIDRelation._get_target_properties just does
    importlib.import_module("runtime_models_<name>") (see
    oarepo_model.utils.import_runtime_model), so a genuine types.ModuleType
    inserted into sys.modules is enough to exercise the real import
    machinery, without needing to actually build a full oarepo model.
    """
    created = []

    def _register(model_name: str, **attrs: Any) -> None:
        module_name = f"runtime_models_{model_name}"
        module = types.ModuleType(module_name)
        for key, value in attrs.items():
            setattr(module, key, value)
        sys.modules[module_name] = module
        created.append(module_name)

    yield _register

    for module_name in created:
        del sys.modules[module_name]


# ---------------------------------------------------------------------------
# PIDRelation._get_properties / _lookup_target_element / _get_target_properties
# ---------------------------------------------------------------------------


def test_get_properties_reraises_when_model_unresolvable_and_not_ignoring(pid_relation):
    element = {"model": "does_not_exist_at_all", "keys": ["id"]}
    with pytest.raises(ModuleNotFoundError):
        pid_relation._get_properties(element, ignore_missing=False)


def test_get_properties_raises_key_error_with_model_name_in_message(pid_relation, register_fake_runtime_model):
    register_fake_runtime_model("fake_empty_model")  # no oarepo_model_arguments -> target_properties == {}
    element = {"model": "fake_empty_model", "keys": ["nonexistent_key"]}
    with pytest.raises(KeyError, match=r"nonexistent_key.*fake_empty_model"):
        pid_relation._get_properties(element, ignore_missing=False)


def test_get_properties_raises_key_error_without_model_name(pid_relation):
    # no "model" key at all - target_properties is {} without even trying to import anything.
    element = {"keys": ["nonexistent_key"]}
    with pytest.raises(KeyError, match="Model name is not available"):
        pid_relation._get_properties(element, ignore_missing=False)


def test_get_properties_raises_type_error_for_invalid_key_type(pid_relation):
    element = {"keys": [123]}
    with pytest.raises(TypeError, match="Invalid key type"):
        pid_relation._get_properties(element)


def test_lookup_target_element_returns_none_for_malformed_properties_value(pid_relation):
    # "parent.properties" is a string, not a dict - the path can't be descended into.
    malformed_properties = {"parent": {"properties": "not-a-dict"}}
    assert pid_relation._lookup_target_element(malformed_properties, "parent.child") is None


def test_get_target_properties_returns_empty_when_no_model_metadata(pid_relation, register_fake_runtime_model):
    register_fake_runtime_model("fake_no_metadata")
    properties = pid_relation._get_target_properties({"model": "fake_no_metadata"})
    assert properties == {}


def test_get_target_properties_includes_record_and_metadata_type_properties(
    pid_relation,
    register_fake_runtime_model,
):
    from oarepo_runtime.api import ModelMetadata

    model_metadata = ModelMetadata(
        types={
            "Record": {"properties": {"pid": {"type": "keyword"}}},
            "Metadata": {"properties": {"title": {"type": "keyword"}}},
        },
        record_type="Record",
        metadata_type="Metadata",
    )
    register_fake_runtime_model(
        "fake_with_record_type",
        oarepo_model_arguments={"model_metadata": model_metadata},
    )
    properties = pid_relation._get_target_properties({"model": "fake_with_record_type"})
    assert properties["pid"] == {"type": "keyword"}
    assert properties["metadata"] == {"properties": {"title": {"type": "keyword"}}}


def test_vocabulary_key_is_mapped_as_object(pid_relation, register_fake_runtime_model):
    """A vocabulary key of the target model maps as an object, not a scalar keyword (issue #114)."""
    from oarepo_runtime.api import ModelMetadata

    model_metadata = ModelMetadata(
        types={
            "Metadata": {
                "properties": {"activity_type": {"type": "vocabulary", "vocabulary-type": "activity_types"}},
            },
        },
        metadata_type="Metadata",
    )
    register_fake_runtime_model("fake_with_vocabulary", oarepo_model_arguments={"model_metadata": model_metadata})
    element = {"type": "pid-relation", "keys": ["id", "metadata.activity_type"], "model": "fake_with_vocabulary"}

    mapping = pid_relation.create_mapping(element)

    activity_type = mapping["properties"]["metadata"]["properties"]["activity_type"]
    assert activity_type["type"] == "object"
    assert activity_type["properties"]["id"] == {"type": "keyword", "ignore_above": 256}


def test_vocabulary_props_keys_resolve_without_explicit_type(datatype_registry):
    """Vocabulary 'props' keys need no explicit type (issue #140)."""
    element = {"type": "vocabulary", "vocabulary-type": "languages", "keys": ["id", "props.url"]}
    vocabulary = datatype_registry.get_type(element)

    props = vocabulary.create_mapping(element)["properties"]["props"]
    assert props["properties"] == {"url": {"type": "keyword", "ignore_above": 256}}
    assert vocabulary.create_marshmallow_schema(element)().dump({"id": "en", "props": {"url": "x"}})["props"] == {
        "url": "x"
    }

    element["keys"] = ["id", "props"]
    assert vocabulary.create_mapping(element)["properties"]["props"] == {"type": "object", "dynamic": "true"}


@pytest.mark.parametrize(
    ("element", "expected_facets"),
    [
        ({"vocabulary-type": "languages"}, {"metadata.l"}),
        # a dynamic object has no known fields to aggregate on
        ({"vocabulary-type": "languages", "keys": ["id", "props"]}, {"metadata.l"}),
        ({"vocabulary-type": "languages", "keys": ["id", "props.alpha3"]}, {"metadata.l", "metadata.l.props.alpha3"}),
        # default keys of specialized vocabularies (identifiers, acronym, ...) stay facet-less
        ({"vocabulary-type": "awards"}, {"metadata.l"}),
    ],
)
def test_vocabulary_facets_for_declared_keys_only(datatype_registry, element, expected_facets):
    """A vocabulary gets its id facet plus one per user-declared keyword key."""
    element = {"type": "vocabulary", **element}
    facets = datatype_registry.get_type(element).get_facet("metadata.l", element, [], {})
    assert set(facets) == expected_facets


# ---------------------------------------------------------------------------
# PIDRelation._relation_pid_field / _relation_key_names
# ---------------------------------------------------------------------------


def test_relation_pid_field_calls_resolved_pid_field(pid_relation):
    def _pid_field_getter(element: dict[str, Any]) -> list[str]:
        return element["keys"]

    element = {"pid_field": _pid_field_getter, "keys": ["id"]}
    assert pid_relation._relation_pid_field(element, []) == ["id"]


@pytest.mark.parametrize(
    ("element", "match"),
    [
        ({"pid_field": 42}, "could not be imported"),  # a non-string, non-callable, truthy value
        ({"record_cls": object()}, "does not have a 'pid' attribute"),
        ({}, "Either 'pid_field' or 'record_cls'"),
    ],
    ids=["pid_field_not_callable", "record_cls_has_no_pid", "neither_pid_field_nor_record_cls"],
)
def test_relation_pid_field_raises_value_error(pid_relation, element, match):
    with pytest.raises(ValueError, match=match):
        pid_relation._relation_pid_field(element, [])


def test_relation_key_names_raises_type_error_for_invalid_key_type(pid_relation):
    element = {"keys": [123]}
    with pytest.raises(TypeError, match="Invalid key type"):
        pid_relation._relation_key_names(element, [])


def test_relations(
    app,
    identity_simple,
    empty_model,
    relation_model,
    search,
    search_clear,
    location,
):
    TargetRecord = empty_model.Record
    target_service = empty_model.proxies.current_service

    # Create the target records

    rec1_id = target_service.create(
        identity_simple,
        {"files": {"enabled": False}, "metadata": {"title": "Record 1"}},
    ).id
    rec2_id = target_service.create(
        identity_simple,
        {"files": {"enabled": False}, "metadata": {"title": "Record 2"}},
    ).id
    rec3_id = target_service.create(
        identity_simple,
        {"files": {"enabled": False}, "metadata": {"title": "Record 3"}},
    ).id

    # Refresh to make changes live
    TargetRecord.index.refresh()

    relation_service = relation_model.proxies.current_service

    relation_rec = relation_service.create(
        identity_simple,
        {
            "files": {
                "enabled": False,
            },
            "metadata": {
                "direct": {
                    "id": rec1_id,
                },
                "array": [
                    {"id": rec1_id},
                    {"id": rec2_id},
                ],
                "object": {
                    "a": {"id": rec1_id},
                },
                "double_array": [
                    {"array": [{"id": rec1_id}, {"id": rec2_id}]},
                    {"array": [{"id": rec3_id}]},
                ],
                "triple_array": [
                    {
                        "array": [
                            {"array": [{"id": rec1_id}]},
                            {"array": [{"id": rec2_id}, {"id": rec3_id}]},
                        ]
                    }
                ],
            },
        },
    )

    md = relation_rec.data["metadata"]
    assert md["direct"]["id"] == rec1_id
    assert md["direct"]["metadata"]["title"] == "Record 1"

    assert len(md["array"]) == 2
    assert md["array"][0]["id"] == rec1_id
    assert md["array"][0]["metadata"]["title"] == "Record 1"
    assert md["array"][1]["id"] == rec2_id
    assert md["array"][1]["metadata"]["title"] == "Record 2"

    assert md["object"]["a"]["id"] == rec1_id
    assert md["object"]["a"]["metadata"]["title"] == "Record 1"

    assert len(md["double_array"]) == 2
    assert len(md["double_array"][0]["array"]) == 2
    assert md["double_array"][0]["array"][0]["id"] == rec1_id
    assert md["double_array"][0]["array"][0]["metadata"]["title"] == "Record 1"
    assert md["double_array"][0]["array"][1]["id"] == rec2_id
    assert md["double_array"][0]["array"][1]["metadata"]["title"] == "Record 2"
    assert len(md["double_array"][1]["array"]) == 1
    assert md["double_array"][1]["array"][0]["id"] == rec3_id
    assert md["double_array"][1]["array"][0]["metadata"]["title"] == "Record 3"

    assert len(md["triple_array"]) == 1
    assert len(md["triple_array"][0]["array"]) == 2
    assert len(md["triple_array"][0]["array"][1]["array"]) == 2
    assert len(md["triple_array"][0]["array"][0]["array"]) == 1
    assert md["triple_array"][0]["array"][0]["array"][0]["id"] == rec1_id
    assert md["triple_array"][0]["array"][0]["array"][0]["metadata"]["title"] == "Record 1"
    assert len(md["triple_array"][0]["array"][1]["array"]) == 2
    assert md["triple_array"][0]["array"][1]["array"][0]["id"] == rec2_id
    assert md["triple_array"][0]["array"][1]["array"][0]["metadata"]["title"] == "Record 2"
    assert md["triple_array"][0]["array"][1]["array"][1]["id"] == rec3_id
    assert md["triple_array"][0]["array"][1]["array"][1]["metadata"]["title"] == "Record 3"


# ---------------------------------------------------------------------------
# pid-relation id facet: searchable by default, lazy-relation opts out
# ---------------------------------------------------------------------------


def test_pid_relation_default_key_properties_make_id_searchable(pid_relation):
    """A plain pid-relation's 'id' yields a facet (a keyword needs no lookup)."""
    facets = pid_relation.get_facet(
        "metadata.direct",
        {"type": "pid-relation", "keys": ["id"]},
        [],
        {},
    )
    assert "metadata.direct.id" in facets
    assert "metadata.direct.@v" not in facets


def test_lazy_pid_relation_keeps_id_facet(datatype_registry):
    """A lazy (self-referencing) relation gets an 'id' facet.

    The 'id' link is always present and always a keyword, so no target
    introspection is needed - unlike the user-declared 'keys'.
    """
    lazy = datatype_registry.get_type({"type": "lazy-pid-relation"})
    facets = lazy.get_facet(
        "metadata.direct",
        {"type": "lazy-pid-relation", "keys": ["id"], "model": "some_model"},
        [],
        {},
    )
    assert "metadata.direct.id" in facets


def test_relation_facets(
    app,
    identity_simple,
    empty_model,
    relation_model,
    search,
    search_clear,
    location,
):
    """A plain pid-relation's 'id' is registered as a facet and can filter.

    test_recursive_relations_facets in test_recursive_relations.py covers the
    self-referencing (lazy) counterpart keeping its facets suppressed.
    """
    assert hasattr(relation_model.facets, "metadata.direct.id")

    target_service = empty_model.proxies.current_service
    rec1_id = target_service.create(
        identity_simple,
        {"files": {"enabled": False}, "metadata": {"title": "Facet Target 1"}},
    ).id
    rec2_id = target_service.create(
        identity_simple,
        {"files": {"enabled": False}, "metadata": {"title": "Facet Target 2"}},
    ).id

    relation_service = relation_model.proxies.current_service
    relation_service.create(
        identity_simple,
        {"files": {"enabled": False}, "metadata": {"direct": {"id": rec1_id}}},
    )
    relation_model.Record.index.refresh()

    hit = relation_service.search(identity_simple, facets={"metadata.direct.id": [rec1_id]})
    assert hit.total == 1
    no_hit = relation_service.search(identity_simple, facets={"metadata.direct.id": [rec2_id]})
    assert no_hit.total == 0


# ---------------------------------------------------------------------------
# RelationSchema.load: id-less payloads keep their declared 'keys' metadata
# ---------------------------------------------------------------------------


def test_pid_relation_schema_load_without_id_keeps_declared_keys(app, relation_model):
    """An id-less payload keeps the metadata the relation declares in 'keys'.

    Relation fields that tolerate a missing target (unstrict relations) never
    dereference such a payload - stripping it to {} would lose data the field
    is meant to keep, while an unknown key must still be rejected.
    """
    schema_cls = relation_model.proxies.current_service.schema._schema_cls
    field = schema_cls().fields["metadata"].schema.fields["direct"]

    assert field.schema.load({"metadata": {"title": "No-id title"}}) == {"metadata": {"title": "No-id title"}}
    assert field.schema.load({}) == {}
    with pytest.raises(marshmallow.ValidationError):
        field.schema.load({"not_a_declared_key": "x"})


def test_pid_relation_schema_load_with_id_still_drops_other_keys(app, relation_model):
    """An id-carrying payload is still reduced to {"id": ...} - copies come from the target."""
    schema_cls = relation_model.proxies.current_service.schema._schema_cls
    field = schema_cls().fields["metadata"].schema.fields["direct"]

    assert field.schema.load({"id": "some-id", "metadata": {"title": "Whatever"}}) == {"id": "some-id"}


def test_lazy_pid_relation_schema_load_without_id_keeps_declared_keys(app, recursive_relation_model):
    """The lazy (self-referencing) relation's proxied schema handles id-less payloads too."""
    schema_cls = recursive_relation_model.proxies.current_service.schema._schema_cls
    field = schema_cls().fields["metadata"].schema.fields["direct"]

    assert field.schema.load({"metadata": {"title": "Lazy no-id title"}}) == {"metadata": {"title": "Lazy no-id title"}}
    with pytest.raises(marshmallow.ValidationError):
        field.schema.load({"not_a_declared_key": "x"})
