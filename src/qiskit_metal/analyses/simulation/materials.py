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
"""Solver-neutral material records and resolution (Stage 1, step 1.7).

Material properties are explicit options — never constants buried inside a
solver backend. :func:`default_materials` supplies permittivities only (no
loss tangent, conductivity, or surface-interface layer has a default).

Resolution order for a named material:
    1. User / model overrides (``sim.model.materials`` or backend options).
    2. Layer-stack row fields (optional ``eps_r`` / ``tan_delta`` columns).
    3. :func:`default_materials`.

An unknown material raises :class:`UnresolvedMaterialError` rather than
falling back silently.

Design and rationale: ``docs/architecture/solver_backends.md``, section 3.7.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from qiskit_metal.toolbox_python.attr_dict import Dict

if TYPE_CHECKING:
    from qiskit_metal.designs import QDesign

__all__ = [
    "Material",
    "UnresolvedMaterialError",
    "default_materials",
    "materials_provenance",
    "resolve_design_materials",
    "resolve_material",
]


class UnresolvedMaterialError(KeyError):
    """Raised when a requested material name has no known electromagnetic properties."""

    def __str__(self) -> str:
        return self.args[0] if self.args else "Unresolved material"


def _normalize_float_or_tuple(
    value: Any,
) -> float | tuple[float, float, float] | None:
    if value is None:
        return None
    if isinstance(value, (tuple, list)):
        if len(value) != 3:
            raise ValueError(
                f"Expected scalar or 3-component tensor tuple, got {value!r}."
            )
        return (float(value[0]), float(value[1]), float(value[2]))
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        return float(text)
    return float(value)


def _normalize_axes(
    axes: Any,
) -> (
    tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ]
    | None
):
    if axes is None:
        return None
    if len(axes) != 3 or any(len(row) != 3 for row in axes):
        raise ValueError(f"Expected 3x3 material axes, got {axes!r}.")
    return (
        (float(axes[0][0]), float(axes[0][1]), float(axes[0][2])),
        (float(axes[1][0]), float(axes[1][1]), float(axes[1][2])),
        (float(axes[2][0]), float(axes[2][1]), float(axes[2][2])),
    )


@dataclass(frozen=True)
class Material:
    """Electromagnetic specification of one material.

    Attributes:
        name: Canonical material name (e.g. ``"silicon"``, ``"sapphire"``).
        eps_r: Isotropic relative permittivity ``float`` or diagonal
            anisotropic principal components ``(eps_x, eps_y, eps_z)``.
        tan_delta: Optional loss tangent (scalar or 3-tuple). ``None`` means
            lossless / not set.
        mu_r: Relative permeability (default ``1.0``).
        conductivity: Optional bulk conductivity in S/m.
        london_depth_m: Optional London penetration depth in meters.
        axes: Optional 3x3 principal axes matrix (rows are unit vectors) when
            ``eps_r`` or ``tan_delta`` is anisotropic.
    """

    name: str
    eps_r: float | tuple[float, float, float]
    tan_delta: float | tuple[float, float, float] | None = None
    mu_r: float = 1.0
    conductivity: float | None = None
    london_depth_m: float | None = None
    axes: (
        tuple[
            tuple[float, float, float],
            tuple[float, float, float],
            tuple[float, float, float],
        ]
        | None
    ) = None

    @property
    def is_anisotropic(self) -> bool:
        """True when permittivity or loss tangent is a 3-component tensor."""
        return isinstance(self.eps_r, tuple) or isinstance(self.tan_delta, tuple)

    def eps_r_scalar(self) -> float:
        """Return scalar ``eps_r`` or raise if the material is anisotropic."""
        if isinstance(self.eps_r, tuple):
            raise ValueError(
                f"Material {self.name!r} is anisotropic (eps_r={self.eps_r!r}); "
                "use a backend supporting anisotropic materials or provide a scalar override."
            )
        return float(self.eps_r)

    def eps_r_tensor(self) -> tuple[float, float, float]:
        """Return principal relative permittivity components ``(ex, ey, ez)``."""
        if isinstance(self.eps_r, tuple):
            return self.eps_r
        v = float(self.eps_r)
        return (v, v, v)

    def provenance_summary(self) -> tuple[Any, Any]:
        """Summary ``(eps_r, tan_delta_or_not_set)`` recorded on result Provenance."""
        return (
            self.eps_r,
            self.tan_delta if self.tan_delta is not None else "not set",
        )


def default_materials() -> Dict:
    """Default solver-neutral material option dictionary.

    Holds relative permittivities only (Decision D4). Loss tangents,
    conductivities, and interface layers must be opted into explicitly.
    """
    return Dict(
        vacuum=Dict(eps_r=1.0),
        air=Dict(eps_r=1.0006),
        silicon=Dict(eps_r=11.45),
        sapphire=Dict(
            eps_r=(9.3, 9.3, 11.5),
            axes=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        ),
        sio2=Dict(eps_r=3.9),
        al2o3=Dict(eps_r=9.8),
    )


def _lookup_entry(mapping: Mapping | None, name: str) -> Any | None:
    if mapping is None:
        return None
    if name in mapping:
        return mapping[name]
    lowered = name.lower()
    for key, val in mapping.items():
        if str(key).lower() == lowered:
            return val
    return None


def _entry_to_fields(entry: Any) -> dict[str, Any]:
    if entry is None:
        return {}
    if isinstance(entry, Material):
        fields: dict[str, Any] = {
            "eps_r": entry.eps_r,
            "mu_r": entry.mu_r,
        }
        if entry.tan_delta is not None:
            fields["tan_delta"] = entry.tan_delta
        if entry.conductivity is not None:
            fields["conductivity"] = entry.conductivity
        if entry.london_depth_m is not None:
            fields["london_depth_m"] = entry.london_depth_m
        if entry.axes is not None:
            fields["axes"] = entry.axes
        return fields
    if isinstance(entry, Mapping):
        out: dict[str, Any] = {}
        for key in (
            "eps_r",
            "tan_delta",
            "mu_r",
            "conductivity",
            "london_depth_m",
            "axes",
        ):
            if key in entry and entry[key] is not None:
                out[key] = entry[key]
        return out
    raise TypeError(
        f"Material entry must be a Mapping or Material, got {type(entry).__name__}."
    )


def resolve_material(
    name: str,
    *,
    overrides: Mapping | None = None,
    layer_row: Mapping | None = None,
    defaults: Mapping | None = None,
) -> Material:
    """Resolve one material by name.

    Precedence:
        1. ``overrides`` (``sim.model.materials`` or backend options)
        2. ``layer_row`` optional ``eps_r`` / ``tan_delta`` columns
        3. ``defaults`` (``default_materials()`` when ``None``)

    Raises:
        UnresolvedMaterialError: if ``name`` has no ``eps_r`` in any source.
    """
    clean_name = str(name).strip()
    if not clean_name:
        raise UnresolvedMaterialError("Empty material name cannot be resolved.")

    default_db = default_materials() if defaults is None else defaults

    merged: dict[str, Any] = {}
    default_entry = _lookup_entry(default_db, clean_name)
    if default_entry is not None:
        merged.update(_entry_to_fields(default_entry))

    if layer_row is not None:
        for key in (
            "eps_r",
            "tan_delta",
            "mu_r",
            "conductivity",
            "london_depth_m",
            "axes",
        ):
            if key in layer_row:
                val = layer_row[key]
                if val is not None and not (isinstance(val, float) and math.isnan(val)):
                    if isinstance(val, str) and not val.strip():
                        continue
                    merged[key] = val

    override_entry = _lookup_entry(overrides, clean_name)
    if override_entry is not None:
        merged.update(_entry_to_fields(override_entry))

    if "eps_r" not in merged or merged["eps_r"] is None:
        raise UnresolvedMaterialError(
            f"Unknown material {clean_name!r}: not defined in model.materials, "
            "layer stack, or default_materials."
        )

    eps_r = _normalize_float_or_tuple(merged["eps_r"])
    if eps_r is None:
        raise UnresolvedMaterialError(
            f"Material {clean_name!r} has an empty or NaN eps_r definition."
        )
    tan_delta = _normalize_float_or_tuple(merged.get("tan_delta"))
    mu_raw = _normalize_float_or_tuple(merged.get("mu_r", 1.0))
    mu_r = (
        float(mu_raw) if not isinstance(mu_raw, tuple) and mu_raw is not None else 1.0
    )
    cond_raw = _normalize_float_or_tuple(merged.get("conductivity"))
    conductivity = (
        float(cond_raw)
        if not isinstance(cond_raw, tuple) and cond_raw is not None
        else None
    )
    ld_raw = _normalize_float_or_tuple(merged.get("london_depth_m"))
    london_depth_m = (
        float(ld_raw) if not isinstance(ld_raw, tuple) and ld_raw is not None else None
    )
    axes = _normalize_axes(merged.get("axes"))

    return Material(
        name=clean_name,
        eps_r=eps_r,
        tan_delta=tan_delta,
        mu_r=mu_r,
        conductivity=conductivity,
        london_depth_m=london_depth_m,
        axes=axes,
    )


def resolve_design_materials(
    design: "QDesign | None",
    *,
    overrides: Mapping | None = None,
    names: Iterable[str] | None = None,
    defaults: Mapping | None = None,
) -> dict[str, Material]:
    """Resolve all materials referenced by a design's chips / layer stack.

    Always includes ``"vacuum"`` plus any substrate/dielectric material found in
    ``design.ls.ls_df`` or ``design.chips`` and any explicit ``names``.
    """
    layer_rows: dict[str, dict[str, Any]] = {}
    ordered_names: list[str] = ["vacuum"]

    if design is not None:
        chips = getattr(design, "chips", None)
        if isinstance(chips, Mapping):
            for chip_cfg in chips.values():
                mat_name = (
                    chip_cfg.get("material") if isinstance(chip_cfg, Mapping) else None
                )
                if mat_name:
                    mat_str = str(mat_name).strip().strip("'\"")
                    if mat_str and mat_str not in ordered_names:
                        ordered_names.append(mat_str)

        ls = getattr(design, "ls", None)
        ls_df = getattr(ls, "ls_df", None) if ls is not None else None
        if ls_df is not None and not ls_df.empty and "material" in ls_df.columns:
            for _, row in ls_df.iterrows():
                mat_str = str(row["material"]).strip().strip("'\"")
                if not mat_str:
                    continue
                if mat_str not in ordered_names:
                    ordered_names.append(mat_str)
                row_extra: dict[str, Any] = {}
                for col in ("eps_r", "tan_delta", "conductivity", "london_depth_m"):
                    if col in row.index:
                        row_extra[col] = row[col]
                if row_extra and mat_str not in layer_rows:
                    layer_rows[mat_str] = row_extra

    if names is not None:
        for extra_name in names:
            clean = str(extra_name).strip()
            if clean and clean not in ordered_names:
                ordered_names.append(clean)

    resolved: dict[str, Material] = {}
    for mat_name in ordered_names:
        resolved[mat_name] = resolve_material(
            mat_name,
            overrides=overrides,
            layer_row=layer_rows.get(mat_name),
            defaults=defaults,
        )
    return resolved


def materials_provenance(
    resolved: Mapping[str, Material],
) -> dict[str, tuple[Any, Any]]:
    """Build the ``Provenance.materials`` mapping ``{name: (eps_r, tan_delta_or_not_set)}``."""
    return {name: mat.provenance_summary() for name, mat in resolved.items()}
