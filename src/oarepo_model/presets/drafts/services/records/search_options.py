# SPDX-FileCopyrightText: 2025-2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

"""Module to generate record search options class."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast, override

from invenio_drafts_resources.services.records.config import SearchDraftsOptions
from invenio_records_resources.services.records.queryparser import QueryParser
from oarepo_runtime.services.queryparsers.transformer import (
    SearchQueryValidator,
)

from oarepo_model.customizations import (
    AddClass,
    AddDictionary,
    Customization,
    PrependMixin,
)
from oarepo_model.model import Dependency, ModelMixin
from oarepo_model.presets import Preset
from oarepo_model.presets.records_resources.services.records.search_options import (
    resolve_params_interpreters,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

    from oarepo_model.builder import InvenioModelBuilder
    from oarepo_model.model import InvenioModel


class DraftSearchOptionsPreset(Preset):
    """Preset for record search options class."""

    provides = ("DraftSearchOptions", "DraftFacetGroups")

    @override
    def apply(
        self,
        builder: InvenioModelBuilder,
        model: InvenioModel,
        dependencies: dict[str, Any],
    ) -> Generator[Customization]:
        yield AddDictionary("DraftFacetGroups", {}, exists_ok=True)

        class DraftSearchOptionsMixin(ModelMixin, SearchDraftsOptions):
            facets = cast("Mapping[str, Any]", Dependency("RecordFacets"))
            facet_groups = Dependency("DraftFacetGroups")
            extra_param_interpreter_classes = Dependency("extra_param_interpreter_classes")
            extra_sort_options = Dependency("extra_sort_options")

            @property
            def sort_options(self) -> Any:  # ty: ignore[invalid-property-type-override]
                return {**super().sort_options, **self.extra_sort_options}

            @property
            def params_interpreters_cls(self) -> Any:  # ty: ignore[invalid-property-type-override]
                return resolve_params_interpreters(
                    super().params_interpreters_cls,
                    self.extra_param_interpreter_classes,
                )

            query_parser_cls = staticmethod(  # ty: ignore[invalid-assignment]
                QueryParser.factory(
                    tree_transformer_cls=SearchQueryValidator,
                )
            )

        yield AddClass("DraftSearchOptions", clazz=SearchDraftsOptions)

        yield PrependMixin("DraftSearchOptions", DraftSearchOptionsMixin)
