# This code is part of Qiskit.
#
# (C) Copyright IBM 2017, 2026.
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at http://www.apache.org/licenses/LICENSE-2.0.
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.
"""Entry-point plugin discovery for external renderers and qlibrary packs.

Uses only the Python standard library (``importlib.metadata``) so that importing
Qiskit Metal in lite/headless environments remains lightweight and fault-tolerant.
"""

from __future__ import annotations

from importlib.metadata import EntryPoint, entry_points
import logging
from typing import Any

RENDERER_ENTRY_POINT_GROUP = "qiskit_metal.renderers"
QLIBRARY_ENTRY_POINT_GROUP = "qiskit_metal.qlibrary"

_logger = logging.getLogger(__name__)
_EXTRA_QLIBRARY_ROOTS: dict[str, Any] = {}

__all__ = [
    "QLIBRARY_ENTRY_POINT_GROUP",
    "RENDERER_ENTRY_POINT_GROUP",
    "discover_qlibrary_plugins",
    "discover_renderer_plugins",
    "get_registered_qlibrary_roots",
    "load_qlibrary_plugins",
    "parse_entry_point_target",
    "register_qlibrary_plugin_root",
    "unregister_qlibrary_plugin_root",
]


def parse_entry_point_target(value: str) -> tuple[str, str]:
    """Parse ``'pkg.mod:AttrName [extra]'`` into ``('pkg.mod', 'AttrName')``."""
    raw = str(value).strip()
    # Strip optional extras suffix if present
    if "[" in raw:
        raw = raw.split("[", 1)[0].strip()
    module_path, sep, attr_path = raw.partition(":")
    module_path = module_path.strip()
    attr_path = attr_path.strip()
    if not sep or not module_path or not attr_path:
        raise ValueError(
            f"Malformed entry point target {value!r}; expected 'module:Attribute'."
        )
    return module_path, attr_path


def _iter_entry_points(group: str) -> list[EntryPoint]:
    """Return entry points for *group* fault-tolerantly across Python versions."""
    try:
        eps = entry_points(group=group)
        return list(eps)
    except Exception as exc:  # pragma: no cover - defensive
        _logger.warning("Failed enumerating entry points for %r: %s", group, exc)
        return []


def discover_renderer_plugins(
    group: str = RENDERER_ENTRY_POINT_GROUP,
) -> dict[str, tuple[str, str]]:
    """Discover third-party renderer plugins without eagerly importing them.

    Returns a mapping ``{renderer_name: (module_path, class_name)}`` suitable
    for ``QDesign._start_renderers``.
    """
    discovered: dict[str, tuple[str, str]] = {}
    for ep in _iter_entry_points(group):
        try:
            target = parse_entry_point_target(ep.value)
        except Exception as exc:
            _logger.warning(
                "Skipping invalid renderer entry point %r (%r): %s",
                getattr(ep, "name", ep),
                getattr(ep, "value", None),
                exc,
            )
            continue
        discovered[ep.name] = target
    return discovered


def register_qlibrary_plugin_root(name: str, target: Any) -> None:
    """Register an external qlibrary module, package, or component class in-process."""
    if not name or not isinstance(name, str):
        raise ValueError("Plugin name must be a non-empty string.")
    _EXTRA_QLIBRARY_ROOTS[name] = target


def unregister_qlibrary_plugin_root(name: str) -> None:
    """Remove an in-process registered qlibrary plugin root if present."""
    _EXTRA_QLIBRARY_ROOTS.pop(name, None)


def get_registered_qlibrary_roots() -> dict[str, Any]:
    """Return a shallow copy of in-process registered qlibrary plugin roots."""
    return dict(_EXTRA_QLIBRARY_ROOTS)


def discover_qlibrary_plugins(
    group: str = QLIBRARY_ENTRY_POINT_GROUP,
) -> dict[str, Any]:
    """Discover qlibrary plugins from entry points and explicit registrations.

    Entry-point targets are returned lazily as ``(module_path, attr_name)``
    tuples unless already registered in-process via
    :func:`register_qlibrary_plugin_root`.
    """
    plugins: dict[str, Any] = {}
    for ep in _iter_entry_points(group):
        try:
            plugins[ep.name] = parse_entry_point_target(ep.value)
        except Exception as exc:
            _logger.warning(
                "Skipping invalid qlibrary entry point %r (%r): %s",
                getattr(ep, "name", ep),
                getattr(ep, "value", None),
                exc,
            )
    plugins.update(_EXTRA_QLIBRARY_ROOTS)
    return plugins


def load_qlibrary_plugins(
    group: str = QLIBRARY_ENTRY_POINT_GROUP,
) -> dict[str, Any]:
    """Load and return all qlibrary entry-point plugins and registered roots."""
    loaded: dict[str, Any] = {}
    for ep in _iter_entry_points(group):
        try:
            loaded[ep.name] = ep.load()
        except Exception as exc:
            _logger.warning(
                "Failed loading qlibrary plugin %r (%r): %s",
                getattr(ep, "name", ep),
                getattr(ep, "value", None),
                exc,
            )
    loaded.update(_EXTRA_QLIBRARY_ROOTS)
    return loaded
