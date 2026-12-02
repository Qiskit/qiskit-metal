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
"""Solver-neutral scikit-fem + gmsh backend (:class:`QSkfemRenderer`).

All heavy dependencies (``gmsh``, ``skfem``, ``scipy``) are imported lazily
inside :meth:`prepare`, :meth:`solve`, and :meth:`_initiate_renderer`, keeping
``import qiskit_metal`` and ``DesignPlanar()`` lite-compatible.
"""

from __future__ import annotations

import hashlib
import math
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from qiskit_metal import Dict
from qiskit_metal.analyses.simulation.capabilities import Capabilities
from qiskit_metal.renderers.renderer_base import QRendererAnalysis

if TYPE_CHECKING:
    from qiskit_metal.analyses.simulation.problem import SimulationProblem
    from qiskit_metal.designs import QDesign

__all__ = ["QSkfemRenderer"]


def _require_skfem_and_gmsh():
    """Raise an actionable ImportError if ``[skfem]`` deps are absent."""
    missing = []
    for mod in ("gmsh", "skfem"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        raise ImportError(
            f"QSkfemRenderer requires {', '.join(missing)}. "
            "Install with: pip install 'quantum-metal[skfem]'"
        )


def _sweep_freqs_ghz(study) -> np.ndarray:
    sweep = getattr(study, "sweep", None)
    if sweep is None:
        return np.array([float(study.adapt_freq_ghz)], dtype=float)
    start = getattr(sweep, "start_ghz", None)
    stop = getattr(sweep, "stop_ghz", None)
    count = getattr(sweep, "count", None) or 21
    step = getattr(sweep, "step_ghz", None)
    points = getattr(sweep, "points_ghz", None)
    if points is not None:
        return np.asarray(points, dtype=float)
    if start is not None and stop is not None:
        if step:
            n = max(2, round((float(stop) - float(start)) / float(step)) + 1)
            return np.linspace(float(start), float(stop), n)
        return np.linspace(float(start), float(stop), int(count))
    return np.array([float(study.adapt_freq_ghz)], dtype=float)


class QSkfemRenderer(QRendererAnalysis):
    """Open-source scikit-fem + gmsh solver backend implementing ``SolverBackend``."""

    name = "skfem"
    # Intentionally empty so loading QSkfemRenderer does not alter existing
    # QGeometry component column metadata counts (see tests/test_designs.py).
    element_table_data: dict = {}

    capabilities = Capabilities(
        label="gmsh + scikit-fem",
        studies=frozenset({"eigenmode", "electrostatic", "driven"}),
        simulation_classes=True,
        ports=frozenset({"lumped_line", "lumped_sheet"}),
        junctions=frozenset({"inductor", "port", "open"}),
        boundaries=frozenset(
            {
                "pec",
                "pmc_wall",
                "pmc_symmetry",
                "pec_symmetry",
                "open_electrostatic",
            }
        ),
        outputs=frozenset(
            {
                "frequencies",
                "junction_epr",
                "capacitance",
                "network",
                "fields",
            }
        ),
        geometry=frozenset({"ground_cutouts", "sheet_metal"}),
        materials=frozenset({"options", "from_layer_stack"}),
        element_orders=(1, 2),
        adaptive_refinement=False,
        parallel="threads",
        requires=("quantum-metal[skfem] (gmsh, scikit-fem)",),
        notes=(
            "Supports 1st- and 2nd-order H(curl) eigenmodes (ElementTetN0 and "
            "ElementTetN1SecondKind), P1/P2 electrostatics, PortROM/BBQ, and "
            "pluggable sparse linear solvers (SciPy, CHOLMOD, CUDA cuDSS, PETSc)."
        ),
    )

    default_options = Dict(
        order=1,
        electrostatic_order=2,
        linear_backend="auto",
        h_max=0.45,
        h_metal=0.12,
        h_junction=None,
        grow=3.0,
        sample_holder_top="1.2mm",
        sample_holder_bottom="0.0mm",
        cuts=("pmc", "pmc"),
        rom_moments=4,
        f_target_ghz=5.5,
        default_lj_h=10e-9,
    )

    def __init__(
        self,
        design: "QDesign",
        initiate: bool = False,
        options: Dict | None = None,
    ) -> None:
        self._problem: SimulationProblem | None = None
        self._package = None
        self._pmesh = None
        self._mesh_id: str | None = None
        self._mesh_cache_key: str | None = None
        self._resolved_materials: dict = {}
        self._last_fem = None
        self._last_rom = None
        self._last_electrostatics = None
        super().__init__(
            design,
            initiate=initiate,
            options=options,
        )

    @property
    def initialized(self) -> bool:
        return self.initiated

    def _initiate_renderer(self) -> bool:
        _require_skfem_and_gmsh()
        return True

    def _close_renderer(self) -> bool:
        return True

    def render_chips(self):
        return None

    def render_chip(self, name):
        return None

    def render_components(self, selection=None):
        return None

    def render_component(self, component):
        return None

    def render_element(self, element):
        return None

    def render_element_path(self, path):
        return None

    def render_element_poly(self, poly):
        return None

    def render_element_junction(self, junc):
        return None

    def save_screenshot(self, path: str | None = None, show: bool = True):
        return None

    def render_design(self, selection=None, open_pins=None, **kwargs):
        from qiskit_metal.analyses.simulation.problem import SimulationProblem

        problem = SimulationProblem.from_run_args(
            self.design,
            components=selection,
            open_terminations=open_pins,
            port_list=kwargs.get("port_list"),
            jj_to_port=kwargs.get("jj_to_port"),
            ignored_jjs=kwargs.get("ignored_jjs"),
            box_plus_buffer=kwargs.get("box_plus_buffer", True),
        )
        self.prepare(problem)

    def prepare(self, problem: "SimulationProblem") -> None:
        """Build resolved materials and 3D tetrahedral mesh for ``problem``."""
        _require_skfem_and_gmsh()
        from qiskit_metal.analyses.fem.solver import Package, mesh_package
        from qiskit_metal.analyses.simulation.materials import resolve_design_materials
        from qiskit_metal.analyses.simulation.problem import length_m

        self._problem = problem
        design = problem.design

        self._resolved_materials = resolve_design_materials(
            design,
            overrides=getattr(problem, "materials", None),
        )
        dielectric_mat = None
        for key, mat in self._resolved_materials.items():
            if key != "vacuum":
                dielectric_mat = mat
                break
        eps_r = dielectric_mat.eps_r_scalar() if dielectric_mat is not None else 11.45

        def mm(val) -> float:
            return float(design.parse_value(val))

        chip = (
            design.chips["main"]
            if "main" in design.chips
            else next(iter(design.chips.values()))
        )
        size_cfg = chip["size"]
        Lx = mm(size_cfg["size_x"])
        Ly = mm(size_cfg["size_y"])
        cx = mm(size_cfg.get("center_x", 0.0))
        cy = mm(size_cfg.get("center_y", 0.0))
        x0 = cx - 0.5 * Lx
        y0 = cy - 0.5 * Ly

        t = 0.75
        ls = getattr(design, "ls", None)
        ls_df = getattr(ls, "ls_df", None) if ls is not None else None
        if ls_df is not None and not ls_df.empty and (ls_df["layer"] == 3).any():
            t = abs(mm(ls_df.loc[ls_df["layer"] == 3, "thickness"].iloc[0]))
        elif "size_z" in size_cfg:
            parsed_z = abs(mm(size_cfg["size_z"]))
            if parsed_z > 0.0:
                t = parsed_z

        vars_dict = getattr(design, "variables", {}) or {}
        if "sample_holder_top" in vars_dict and "sample_holder_bottom" in vars_dict:
            Lz = mm(vars_dict["sample_holder_top"]) + mm(
                vars_dict["sample_holder_bottom"]
            )
        else:
            Lz = mm(self._options["sample_holder_top"]) + mm(
                self._options["sample_holder_bottom"]
            )
        if Lz <= t:
            Lz = t + 1.2

        comp_filter = set(problem.components) if problem.components else None
        comps = {c.id: cname for cname, c in design.components.items()}
        metals: dict[str, np.ndarray] = {}
        polys = design.qgeometry.tables.get("poly")
        if polys is not None and not polys.empty:
            non_sub = polys[~polys["subtract"].astype(bool)]
            for _, row in non_sub.iterrows():
                cname = comps.get(row["component"])
                if comp_filter is not None and cname not in comp_filter:
                    continue
                if row.geometry is None or row.geometry.is_empty:
                    continue
                geoms = (
                    list(row.geometry.geoms)
                    if hasattr(row.geometry, "geoms")
                    else [row.geometry]
                )
                for idx_g, poly in enumerate(geoms):
                    xy = np.asarray(poly.exterior.coords)[:-1] - (x0, y0)
                    label = f"{cname}.{row['name']}"
                    if idx_g > 0:
                        label = f"{label}_{idx_g}"
                    metals[label] = xy

        paths = design.qgeometry.tables.get("path")
        if paths is not None and not paths.empty:
            non_sub_p = paths[~paths["subtract"].astype(bool)]
            for _, row in non_sub_p.iterrows():
                cname = comps.get(row["component"])
                if comp_filter is not None and cname not in comp_filter:
                    continue
                if row.geometry is None or row.geometry.is_empty:
                    continue
                width = mm(row.get("width", 0.01))
                buf = row.geometry.buffer(
                    0.5 * max(width, 1e-3), cap_style=2, join_style=2
                )
                xy = np.asarray(buf.exterior.coords)[:-1] - (x0, y0)
                metals[f"{cname}.{row['name']}"] = xy

        junctions: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        active_junctions: set[str] = set()
        junc_table = design.qgeometry.tables.get("junction")
        if junc_table is not None and not junc_table.empty:
            from qiskit_metal.analyses.simulation.problem import JunctionRef

            for _, row in junc_table.iterrows():
                cname = comps.get(row["component"])
                if comp_filter is not None and cname not in comp_filter:
                    continue
                jref = JunctionRef(cname, row["name"])
                jspec = problem.junctions.get(jref)
                coords = np.asarray(row.geometry.coords)
                a = coords[0, :2] - (x0, y0)
                b = coords[-1, :2] - (x0, y0)
                jname = cname if cname not in junctions else f"{cname}.{row['name']}"
                # Keep junction geometry embedded in the mesh for every study on
                # this design so electrostatic and eigenmode runs share one mesh_id;
                # only non-open junctions receive inductors during solve().
                junctions[jname] = (a, b)
                if jspec is None or jspec.mode != "open":
                    active_junctions.add(jname)
        self._active_junctions = active_junctions

        # Ensure metals and junctions stay inside the package box
        if metals or junctions:
            pts_list = list(metals.values())
            if junctions:
                pts_list.extend(np.vstack([a, b]) for a, b in junctions.values())
            all_xy = np.vstack(pts_list)
            pad_xy = 0.25
            minx, miny = float(all_xy[:, 0].min()), float(all_xy[:, 1].min())
            maxx, maxy = float(all_xy[:, 0].max()), float(all_xy[:, 1].max())
            shift_x = max(0.0, pad_xy - minx)
            shift_y = max(0.0, pad_xy - miny)
            if shift_x > 0.0 or shift_y > 0.0:
                shift = np.array([shift_x, shift_y])
                metals = {k: v + shift for k, v in metals.items()}
                junctions = {
                    k: (a + shift, b + shift) for k, (a, b) in junctions.items()
                }
                maxx += shift_x
                maxy += shift_y
            Lx = max(Lx, maxx + pad_xy)
            Ly = max(Ly, maxy + pad_xy)

        h_max = float(self._options["h_max"])
        h_metal = float(self._options["h_metal"])
        h_junction = self._options["h_junction"]
        mesh_spec = getattr(problem, "mesh", None)
        if mesh_spec is not None:
            if mesh_spec.max_size is not None:
                h_max = length_m(mesh_spec.max_size, design) * 1e3
            if mesh_spec.min_size is not None:
                h_metal = min(h_metal, length_m(mesh_spec.min_size, design) * 1e3)
            for ref in mesh_spec.refine:
                sz_mm = length_m(ref.size, design) * 1e3
                if ref.select.junction is not None or ref.select.role == "junction":
                    h_junction = (
                        sz_mm if h_junction is None else min(float(h_junction), sz_mm)
                    )
                else:
                    h_metal = min(h_metal, sz_mm)

        grow = float(self._options["grow"])
        cache_hasher = hashlib.sha256()
        cache_hasher.update(
            f"{Lx:.9g}:{Ly:.9g}:{Lz:.9g}:{t:.9g}:{eps_r:.9g}:"
            f"{h_metal:.9g}:{h_max:.9g}:{grow:.9g}:{h_junction!r}".encode("utf-8")
        )
        for name in sorted(metals):
            cache_hasher.update(name.encode("utf-8"))
            cache_hasher.update(
                np.ascontiguousarray(metals[name], dtype=float).tobytes()
            )
        for name in sorted(junctions):
            a_pt, b_pt = junctions[name]
            cache_hasher.update(name.encode("utf-8"))
            cache_hasher.update(np.ascontiguousarray(a_pt, dtype=float).tobytes())
            cache_hasher.update(np.ascontiguousarray(b_pt, dtype=float).tobytes())
        cache_key = cache_hasher.hexdigest()

        self._package = Package(
            Lx=Lx,
            Ly=Ly,
            Lz=Lz,
            t=t,
            eps_r=eps_r,
            metals=metals,
            junctions=junctions,
        )
        if self._pmesh is None or self._mesh_cache_key != cache_key:
            self._pmesh = mesh_package(
                self._package,
                region="full",
                h_metal=h_metal,
                h_max=h_max,
                grow=grow,
                h_junction=h_junction,
                verbose=False,
            )
            self._mesh_cache_key = cache_key
        sig = (
            f"{self._pmesh.p.shape}:{self._pmesh.t.shape}:"
            f"{float(self._pmesh.p.sum()):.6f}:{Lx:.4f}:{Ly:.4f}:{Lz:.4f}:{eps_r:.6f}"
        )
        self._mesh_id = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:16]

    def _provenance(self, *, order: int, unknowns: int) -> "Provenance":
        import skfem
        from qiskit_metal.analyses.simulation.materials import materials_provenance
        from qiskit_metal.analyses.simulation.results import MeshStats, Provenance

        edge_lengths = np.linalg.norm(
            self._pmesh.p[:, self._pmesh.t[1]] - self._pmesh.p[:, self._pmesh.t[0]],
            axis=0,
        )
        mesh_stats = MeshStats(
            elements=int(self._pmesh.t.shape[1]),
            unknowns=int(unknowns),
            h_min=float(edge_lengths.min()) if len(edge_lengths) else None,
            h_max=float(edge_lengths.max()) if len(edge_lengths) else None,
            mesh_id=self._mesh_id,
            element_order=int(order),
        )
        return Provenance(
            backend=self.name,
            backend_version=getattr(skfem, "__version__", None),
            element_order=int(order),
            mesh=mesh_stats,
            converged=None,
            materials=materials_provenance(self._resolved_materials),
        )

    def _inductors_for_study(self, study) -> dict[str, float]:
        from qiskit_metal.analyses.simulation.problem import circuit_value

        vars_dict = (study.backend_settings or {}).get("vars") or {}
        lj_default = float(self._options["default_lj_h"])
        if "Lj" in vars_dict:
            lj_default = circuit_value(
                vars_dict["Lj"], "H", self._problem.design, vars_dict
            )

        inductors: dict[str, float] = {}
        junc_specs = self._problem.junctions or {}
        # Map component -> L_H from SimulationProblem when available
        by_name: dict[str, float] = {}
        for jref, spec in junc_specs.items():
            if spec.mode == "inductor" and spec.L is not None:
                val = circuit_value(spec.L, "H", self._problem.design, vars_dict)
                by_name[jref.component] = val
                by_name[f"{jref.component}.{jref.element}"] = val

        for pname in self._pmesh.junction_segs:
            if pname in getattr(self, "_active_junctions", set()):
                inductors[pname] = by_name.get(pname, lj_default)
        return inductors

    def solve(self, study) -> Any:
        """Execute ``study`` on the prepared tetrahedral mesh."""
        if self._pmesh is None or self._problem is None:
            raise RuntimeError(
                "QSkfemRenderer.prepare(problem) must be called before solve()."
            )

        from qiskit_metal.analyses.fem.solver import Electrostatics, MaxwellFEM, PortROM
        from qiskit_metal.analyses.simulation.problem import (
            DrivenStudy,
            EigenmodeStudy,
            ElectrostaticStudy,
        )
        from qiskit_metal.analyses.simulation.results import (
            Capacitance,
            Convergence,
            EigenmodeResult,
            Modes,
            Network,
        )

        if isinstance(study, EigenmodeStudy):
            order = int(
                study.order if study.order is not None else self._options["order"]
            )
            fem = MaxwellFEM(
                self._pmesh,
                cuts=tuple(self._options["cuts"]),
                order=order,
                linear_backend=str(self._options["linear_backend"]),
            )
            self._last_fem = fem
            inductors = self._inductors_for_study(study)
            f_min_hz = float(study.min_freq_ghz) * 1e9 if study.min_freq_ghz else 0.0
            f_target_hz = max(f_min_hz, float(self._options["f_target_ghz"]) * 1e9)
            modes = fem.eigenmodes(
                f_target_hz, n=int(study.n_modes), inductors=inductors
            )
            freqs_ghz = np.asarray([m.f / 1e9 for m in modes], dtype=float)
            jepr = fem.junction_epr(modes, inductors) if inductors else None
            prov = self._provenance(order=order, unknowns=fem.n_dofs)
            row_data: dict[str, Any] = {
                "pass": [1],
                "n_dofs": [fem.n_dofs],
            }
            for idx_m, fg in enumerate(freqs_ghz):
                row_data[f"mode_{idx_m}_GHz"] = [float(fg)]
            return EigenmodeResult(
                modes=Modes(freq_ghz=freqs_ghz, q=None, fields=modes, provenance=prov),
                junction_epr=jepr,
                convergence=Convergence(table=pd.DataFrame(row_data)),
                provenance=prov,
            )

        if isinstance(study, ElectrostaticStudy):
            order = int(
                study.order
                if study.order is not None
                else self._options["electrostatic_order"]
            )
            elec = Electrostatics(
                self._pmesh,
                order=order,
                linear_backend=str(self._options["linear_backend"]),
            )
            self._last_electrostatics = elec
            names = sorted(elec.names)
            idx_map = [elec.index(n) for n in names]
            c_ff = elec.C[np.ix_(idx_map, idx_map)] * 1e15
            # Synthesize ground row/column so rows & cols sum to zero (Maxwell form)
            n_cond = len(names)
            full_c = np.zeros((n_cond + 1, n_cond + 1), dtype=float)
            g_coupl = -c_ff.sum(axis=1)
            full_c[0, 0] = float(c_ff.sum())
            full_c[0, 1:] = g_coupl
            full_c[1:, 0] = g_coupl
            full_c[1:, 1:] = c_ff
            labels = ["ground"] + names
            df = pd.DataFrame(full_c, index=labels, columns=labels)
            prov = self._provenance(order=order, unknowns=len(elec._interior))
            return Capacitance(
                matrix=df,
                units="fF",
                per_pass=[df],
                ground_row="synthesized",
                method=f"skfem-P{order}",
                provenance=prov,
                convergence=Convergence(
                    table=pd.DataFrame(
                        {
                            "pass": [1],
                            "order": [order],
                            "n_dofs": [len(elec._interior)],
                            "max_C_fF": [float(np.max(np.diag(full_c)))],
                        }
                    )
                ),
            )

        if isinstance(study, DrivenStudy):
            order = int(
                study.order if study.order is not None else self._options["order"]
            )
            fem = MaxwellFEM(
                self._pmesh,
                cuts=tuple(self._options["cuts"]),
                order=order,
                linear_backend=str(self._options["linear_backend"]),
            )
            self._last_fem = fem
            ports = list(fem.ports.keys())
            if not ports:
                raise ValueError(
                    "DrivenStudy requires at least one port or junction line in the mesh."
                )
            freqs_ghz = _sweep_freqs_ghz(study)
            f_center_hz = float(np.median(freqs_ghz)) * 1e9
            rom = PortROM(
                fem,
                ports,
                f_center_hz,
                n_moments=int(self._options["rom_moments"]),
                verbose=False,
            )
            self._last_rom = rom
            zmat = rom.impedance(freqs_ghz * 1e9, ports=ports)
            prov = self._provenance(order=order, unknowns=fem.n_dofs)
            return Network(
                freq_ghz=freqs_ghz,
                ports=ports,
                z0=np.full(len(ports), 50.0, dtype=float),
                Z=zmat,
                provenance=prov,
                convergence=Convergence(
                    table=pd.DataFrame({"pass": [1], "n_dofs": [fem.n_dofs]})
                ),
            )

        raise TypeError(
            f"Unsupported study type for QSkfemRenderer: {type(study).__name__}"
        )
