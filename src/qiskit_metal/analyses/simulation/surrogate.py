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
"""Fast callable surrogates and analytic physics models implementing ``SolverBackend``.

Uses only the Python stdlib, NumPy, SciPy, and Stage-1 dataclasses so importing
this module stays completely lite-compatible.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Callable

import numpy as np
import pandas as pd
from scipy.constants import e as _E_CHG
from scipy.constants import epsilon_0 as _EPS0
from scipy.constants import h as _H_PLANCK
from scipy.special import ellipk

from qiskit_metal.analyses.simulation.capabilities import Capabilities
from qiskit_metal.analyses.simulation.materials import (
    materials_provenance,
    resolve_design_materials,
)
from qiskit_metal.analyses.simulation.problem import (
    EigenmodeStudy,
    ElectrostaticStudy,
    circuit_value,
    length_m,
)
from qiskit_metal.analyses.simulation.results import (
    Capacitance,
    EigenmodeResult,
    JunctionEPR,
    MeshStats,
    Modes,
    Provenance,
)

if TYPE_CHECKING:
    from qiskit_metal.analyses.simulation.problem import SimulationProblem

__all__ = ["AnalyticTransmonBackend", "SurrogateBackend"]

_PHI0_RED = _H_PLANCK / (2.0 * math.pi * 2.0 * _E_CHG)


def _k_ratio(k: float) -> float:
    """Compute K(k') / K(k) smoothly with clamping away from endpoints."""
    k_c = min(max(float(k), 1e-6), 1.0 - 1e-6)
    kp = math.sqrt(max(1.0 - k_c * k_c, 1e-12))
    return float(ellipk(kp * kp) / ellipk(k_c * k_c))


def estimate_transmon_capacitance_ff(
    pad_width_m: float,
    pad_height_m: float,
    pad_gap_m: float,
    *,
    pocket_width_m: float | None = None,
    pocket_height_m: float | None = None,
    eps_r: float = 11.45,
) -> tuple[float, float, float]:
    """Coplanar-pocket elliptic-integral estimate of ``(C_12_fF, C_g_fF, C_sigma_fF)``.

    Models the direct pad-to-pad coplanar capacitance (parallel plates/strips
    across ``pad_gap_m``) and pad-to-ground capacitance across the surrounding
    pocket clearance on a half-space substrate with ``eps_eff = (1 + eps_r) / 2``.
    """
    eps_eff = 0.5 * (1.0 + float(eps_r))
    w = max(float(pad_width_m), 1e-7)
    h = max(float(pad_height_m), 1e-7)
    g = max(float(pad_gap_m), 1e-7)

    # Inter-pad coplanar capacitance across central gap g between strips of height h
    k_12 = g / (g + 2.0 * h)
    c12_f = _EPS0 * eps_eff * w * _k_ratio(k_12)

    # Pad-to-ground capacitance across pocket gap (estimated from pocket margin or g)
    if pocket_width_m is not None and pocket_width_m > w:
        side_gap = max(0.5 * (pocket_width_m - w), 1e-6)
    else:
        side_gap = max(2.0 * g, 20e-6)
    if pocket_height_m is not None and pocket_height_m > (2.0 * h + g):
        end_gap = max(0.5 * (pocket_height_m - 2.0 * h - g), 1e-6)
    else:
        end_gap = side_gap
    k_g = end_gap / (end_gap + h)
    perim_g = 2.0 * h + w
    cg_f = 0.65 * _EPS0 * eps_eff * perim_g * _k_ratio(k_g)

    c_sigma_f = c12_f + 0.5 * cg_f
    return c12_f * 1e15, cg_f * 1e15, c_sigma_f * 1e15


class SurrogateBackend:
    """Adapter turning fast Python/ML surrogates into a Stage-1 ``SolverBackend``."""

    name = "surrogate"
    element_table_data: dict = {}

    capabilities = Capabilities(
        label="Surrogate / Analytic Model",
        studies=frozenset({"eigenmode", "electrostatic"}),
        simulation_classes=True,
        ports=frozenset(),
        junctions=frozenset({"inductor", "open"}),
        boundaries=frozenset({"pec", "open_electrostatic"}),
        outputs=frozenset({"frequencies", "junction_epr", "capacitance"}),
        geometry=frozenset({"ground_cutouts", "sheet_metal"}),
        materials=frozenset({"options", "from_layer_stack"}),
        element_orders=(1,),
        adaptive_refinement=False,
        parallel="threads",
        requires=(),
        notes="Fast user-callable surrogate or analytic physics model.",
    )

    def __init__(
        self,
        *,
        eigenmode_fn: Callable[[Any, EigenmodeStudy, dict], EigenmodeResult]
        | None = None,
        electrostatic_fn: Callable[[Any, ElectrostaticStudy, dict], Capacitance]
        | None = None,
        name: str = "surrogate",
    ) -> None:
        self.name = str(name)
        self._eigenmode_fn = eigenmode_fn
        self._electrostatic_fn = electrostatic_fn
        self._problem: SimulationProblem | None = None
        self._resolved_materials: dict = {}

    def prepare(self, problem: "SimulationProblem") -> None:
        """Store ``problem`` and resolve design materials."""
        self._problem = problem
        self._resolved_materials = resolve_design_materials(
            problem.design,
            overrides=getattr(problem, "materials", None),
        )

    def solve(self, study: Any) -> Any:
        """Evaluate the registered surrogate callable for *study*."""
        if self._problem is None:
            raise RuntimeError(
                f"{type(self).__name__}.prepare(problem) must be called before solve()."
            )
        if isinstance(study, EigenmodeStudy):
            if self._eigenmode_fn is None:
                raise NotImplementedError("No eigenmode surrogate callable configured.")
            return self._eigenmode_fn(self._problem, study, self._resolved_materials)
        if isinstance(study, ElectrostaticStudy):
            if self._electrostatic_fn is None:
                raise NotImplementedError(
                    "No electrostatic surrogate callable configured."
                )
            return self._electrostatic_fn(
                self._problem, study, self._resolved_materials
            )
        raise TypeError(
            f"Unsupported study type for {type(self).__name__}: {type(study).__name__}."
        )


class AnalyticTransmonBackend(SurrogateBackend):
    """Fast dependency-free analytical physics backend for transmon qubits.

    Computes elliptic-integral pad/pocket capacitance matrices (Maxwell form in
    fF) and dressed-base harmonic frequency ``f0 = 1 / (2*pi*sqrt(Lj * C_sigma))``
    with inductive participation ``p = 1.0``, usable seamlessly with
    ``EigenmodeSim``, ``LumpedElementsSim``, ``EPRanalysis``, and ``BatchSweeper``.
    """

    def __init__(self, *, default_lj_h: float = 10e-9) -> None:
        super().__init__(name="analytic_transmon")
        self.default_lj_h = float(default_lj_h)

    def _extract_transmon_params(
        self, problem: "SimulationProblem", study: Any
    ) -> tuple[str, float, float, float, float | None, float | None, float, float]:
        design = problem.design
        comp_filter = list(problem.components or [])
        if comp_filter:
            comp_name = comp_filter[0]
            comp = design.components[comp_name]
        else:
            comp_name, comp = next(iter(design.components.items()))

        opts = getattr(comp, "options", {}) or {}
        if "pad_width" in opts and "pad_height" in opts:
            pad_w = length_m(opts["pad_width"], design)
            pad_h = length_m(opts["pad_height"], design)
            pad_gap = length_m(opts.get("pad_gap", "30um"), design)
            pock_w = (
                length_m(opts["pocket_width"], design)
                if "pocket_width" in opts
                else None
            )
            pock_h = (
                length_m(opts["pocket_height"], design)
                if "pocket_height" in opts
                else None
            )
        else:
            # Fallback to bounding boxes of non-subtracted poly geometries
            polys = design.qgeometry.tables.get("poly")
            sub = polys[(polys["component"] == comp.id) & (~polys["subtract"])]
            if sub.empty:
                raise ValueError(
                    f"Component {comp_name!r} has no pad polygons for AnalyticTransmonBackend."
                )
            bounds = [g.bounds for g in sub.geometry]
            pad_w = max(b[2] - b[0] for b in bounds) * 1e-3
            pad_h = max(b[3] - b[1] for b in bounds) * 1e-3
            pad_gap = 30e-6
            pock_w = pock_h = None

        eps_r = 11.45
        for key, mat in self._resolved_materials.items():
            if key != "vacuum":
                eps_r = float(mat.eps_r_scalar())
                break

        vars_dict = (getattr(study, "backend_settings", None) or {}).get("vars") or {}
        if "Lj" in vars_dict:
            lj_h = circuit_value(vars_dict["Lj"], "H", design, vars_dict)
        elif "hfss_inductance" in opts:
            lj_h = circuit_value(opts["hfss_inductance"], "H", design, vars_dict)
        elif "aedt_hfss_inductance" in opts:
            lj_h = circuit_value(opts["aedt_hfss_inductance"], "H", design, vars_dict)
        else:
            lj_h = self.default_lj_h

        return comp_name, pad_w, pad_h, pad_gap, pock_w, pock_h, eps_r, lj_h

    def solve(self, study: Any) -> Any:
        """Compute analytic transmon ``EigenmodeResult`` or ``Capacitance``."""
        if self._problem is None:
            raise RuntimeError(
                "AnalyticTransmonBackend.prepare(problem) must be called before solve()."
            )
        cname, pw, ph, pg, kw, kh, eps_r, lj_h = self._extract_transmon_params(
            self._problem, study
        )
        c12_ff, cg_ff, c_sig_ff = estimate_transmon_capacitance_ff(
            pw, ph, pg, pocket_width_m=kw, pocket_height_m=kh, eps_r=eps_r
        )
        mesh_id = f"analytic:{cname}"
        prov = Provenance(
            backend=self.name,
            element_order=1,
            mesh=MeshStats(elements=1, unknowns=2, mesh_id=mesh_id, element_order=1),
            converged=True,
            materials=materials_provenance(self._resolved_materials),
        )

        if isinstance(study, ElectrostaticStudy):
            # 3x3 Maxwell capacitance matrix: [ground, pad_bot, pad_top]
            c_diag = c12_ff + cg_ff
            g_diag = 2.0 * cg_ff
            mat = np.array(
                [
                    [g_diag, -cg_ff, -cg_ff],
                    [-cg_ff, c_diag, -c12_ff],
                    [-cg_ff, -c12_ff, c_diag],
                ],
                dtype=float,
            )
            labels = ["ground", f"{cname}.pad_bot", f"{cname}.pad_top"]
            df = pd.DataFrame(mat, index=labels, columns=labels)
            return Capacitance(
                matrix=df,
                units="fF",
                per_pass=[df],
                ground_row="solved",
                method="analytic-cpw-elliptic",
                provenance=prov,
            )

        if isinstance(study, EigenmodeStudy):
            c_sig_f = c_sig_ff * 1e-15
            f0_ghz = (1.0 / (2.0 * math.pi * math.sqrt(lj_h * c_sig_f))) / 1e9
            freqs = np.array([f0_ghz], dtype=float)
            jepr = JunctionEPR(
                p=np.array([[1.0]], dtype=float),
                junctions=[f"{cname}_rect_jj"],
                L=np.array([lj_h], dtype=float),
            )
            modes = Modes(freq_ghz=freqs, q=None, fields=None, provenance=prov)
            return EigenmodeResult(modes=modes, junction_epr=jepr, provenance=prov)

        raise TypeError(
            f"Unsupported study type for AnalyticTransmonBackend: {type(study).__name__}."
        )
