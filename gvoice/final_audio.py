"""Where a project's finished audio is and how its page folders are named.

The one place for both rules, shared by `gvoice.audit_run` and the ``gvv-portal-content`` skill script. The audio is
``<final>/<language>/<page>/<nn-section>.wav``, and a folder ``galivelop-<slug>`` may hold the page ``<slug>``.
"""
from __future__ import annotations

from pathlib import Path

from . import paths

PAGE_PREFIX = "galivelop-"


def final_dir(project: str) -> Path:
    """``<data>/proyectos/<project>/final``."""
    paths.project_data_dir(project)  # the name check
    return paths.data_dir() / "proyectos" / project / "final"


def page_name(name: str) -> str:
    """A page folder, or a ``page/nn-section`` key, without the prefix."""
    return name.removeprefix(PAGE_PREFIX)


def page_folders(slug: str) -> tuple:
    """The folder names that may hold the page `slug`, the exact one first."""
    return (slug, PAGE_PREFIX + slug)
