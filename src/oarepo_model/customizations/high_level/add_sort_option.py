# SPDX-FileCopyrightText: 2026 CESNET z.s.p.o
# SPDX-License-Identifier: MIT

"""Customization adding a sort option to the record and draft search options."""

from __future__ import annotations

from typing import Any

from ..add_to_dictionary import AddToDictionary


class AddSortOption(AddToDictionary):
    """Add a sort option selected by ``?sort=<name>``, e.g. ``AddSortOption("title", "Title", "metadata.title")``."""

    def __init__(self, name: str, title: str, *fields: str | dict[str, Any]):
        """Fields use the OpenSearch sort syntax; a default option of the same name is replaced."""
        super().__init__("extra_sort_options", key=name, value={"title": title, "fields": list(fields)})
