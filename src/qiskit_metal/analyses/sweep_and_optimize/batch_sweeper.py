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
"""Batch solver-neutral sweeps, DOE sampling, and HDF5 virtual-chip dataset export.

Uses ``scipy.stats.qmc`` for Latin Hypercube / Sobol design-of-experiments
and keeps ``h5py`` strictly lazy inside ``export_virtual_chip_hdf5`` and
``load_virtual_chip_hdf5`` so core imports remain lite-compatible.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import itertools
import json
from pathlib import Path
from typing import Any, Callable, Literal, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy.stats import qmc

from qiskit_metal.analyses.simulation.problem import (
    EigenmodeStudy,
    ElectrostaticStudy,
    SimulationProblem,
)

__all__ = [
    "BatchSweeper",
    "SweepRecord",
    "export_virtual_chip_hdf5",
    "load_virtual_chip_hdf5",
]


def _require_h5py():
    try:
        import h5py

        return h5py
    except ImportError as exc:
        raise ImportError(
            "HDF5 virtual-chip dataset export requires h5py. "
            "Install with: pip install 'quantum-metal[hdf5]'"
        ) from exc


@dataclass
class SweepRecord:
    """Single point evaluated by :class:`BatchSweeper`."""

    params: dict[str, Any]
    metrics: dict[str, Any] = field(default_factory=dict)
    eigenmode: Any = None
    capacitance: Any = None
    epr: dict[str, Any] | None = None
    error: str | None = None


def _numeric_scalar(val: Any) -> float | None:
    if isinstance(val, (int, float, np.floating, np.integer)) and not isinstance(
        val, bool
    ):
        return float(val)
    return None


class BatchSweeper:
    """Orchestrate parameter-grid and DOE sweeps across any ``SolverBackend``.

    Args:
        design_factory: Zero-argument callable returning an initialized ``QDesign``
            for each sweep point (enables race-free parallel evaluation).
        backend_factory: Callable ``(design) -> SolverBackend``.
        component_name: Target component whose ``options`` receive sweep values.
        epr_analyze: If ``True``, run ``EPRanalysis`` quantization on each
            ``EigenmodeResult`` and record ``f_q_GHz`` and ``alpha_MHz``.
        max_workers: Thread pool worker count (``1`` runs sequentially).
    """

    def __init__(
        self,
        design_factory: Callable[[], Any],
        backend_factory: Callable[[Any], Any],
        *,
        component_name: str = "Q1",
        epr_analyze: bool = False,
        max_workers: int = 1,
    ) -> None:
        if int(max_workers) < 1:
            raise ValueError(f"max_workers must be >= 1, got {max_workers}.")
        self.design_factory = design_factory
        self.backend_factory = backend_factory
        self.component_name = str(component_name)
        self.epr_analyze = bool(epr_analyze)
        self.max_workers = int(max_workers)

    def _evaluate_one(
        self,
        params: Mapping[str, Any],
        *,
        study: Any,
        run_capacitance: bool,
    ) -> SweepRecord:
        design = self.design_factory()
        comp = design.components[self.component_name]
        for key, val in params.items():
            comp.options[key] = val
        design.rebuild()

        backend = self.backend_factory(design)
        problem = SimulationProblem.from_run_args(design)
        backend.prepare(problem)

        active_study = study if study is not None else EigenmodeStudy(n_modes=1)
        eig_res = (
            backend.solve(active_study)
            if isinstance(active_study, EigenmodeStudy)
            else None
        )
        cap_res = (
            backend.solve(ElectrostaticStudy())
            if run_capacitance
            else (
                backend.solve(active_study)
                if isinstance(active_study, ElectrostaticStudy)
                else None
            )
        )

        metrics: dict[str, Any] = {}
        epr_out = None
        if eig_res is not None:
            for k, fg in enumerate(np.asarray(eig_res.modes.freq_ghz, dtype=float)):
                metrics[f"mode_{k}_GHz"] = float(fg)
            if eig_res.junction_epr is not None and eig_res.junction_epr.p.size:
                metrics["p_00"] = float(eig_res.junction_epr.p[0, 0])
            if self.epr_analyze and eig_res.junction_epr is not None:
                from qiskit_metal.analyses.quantization import EPRanalysis

                epr = EPRanalysis(design)
                epr_res = epr.run_from_arrays(
                    freqs_GHz=eig_res.modes.freq_ghz,
                    Ljs_H=eig_res.junction_epr.L,
                    p_signed=eig_res.junction_epr.p,
                    junction_names=eig_res.junction_epr.junctions,
                    cos_trunc=6,
                    fock_trunc=7,
                    print_result=False,
                )
                epr_out = epr_res
                var0 = epr_res.get("0", {})
                if "f_ND" in var0 and len(var0["f_ND"]):
                    # Note: pyEPR f_ND is in MHz; store both GHz and MHz explicitly
                    metrics["f_ND_MHz"] = float(np.asarray(var0["f_ND"]).flat[0])
                if "chi_ND" in var0:
                    chi = np.asarray(var0["chi_ND"], dtype=float)
                    if chi.ndim == 2 and chi.shape[0] > 0:
                        metrics["alpha_MHz"] = -float(chi[0, 0])

        if cap_res is not None:
            df = cap_res.matrix
            metrics["max_C_fF"] = float(np.max(np.diag(df.to_numpy(dtype=float))))
            if df.shape[0] >= 3:
                metrics["C_12_fF"] = float(abs(df.iloc[1, 2]))

        return SweepRecord(
            params=dict(params),
            metrics=metrics,
            eigenmode=eig_res,
            capacitance=cap_res,
            epr=epr_out,
        )

    def _run_points(
        self,
        points: Sequence[dict[str, Any]],
        *,
        study: Any = None,
        run_capacitance: bool = False,
    ) -> tuple[pd.DataFrame, list[SweepRecord]]:
        if self.max_workers == 1 or len(points) <= 1:
            records = [
                self._evaluate_one(pt, study=study, run_capacitance=run_capacitance)
                for pt in points
            ]
        else:
            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                records = list(
                    pool.map(
                        lambda pt: self._evaluate_one(
                            pt, study=study, run_capacitance=run_capacitance
                        ),
                        points,
                    )
                )

        rows = []
        for idx, rec in enumerate(records):
            row: dict[str, Any] = {"sweep_index": idx}
            row.update(rec.params)
            row.update(rec.metrics)
            rows.append(row)
        return pd.DataFrame(rows), records

    def run_grid(
        self,
        param_grid: Mapping[str, Sequence[Any]],
        *,
        fixed_options: Mapping[str, Any] | None = None,
        study: Any = None,
        run_capacitance: bool = False,
    ) -> tuple[pd.DataFrame, list[SweepRecord]]:
        """Evaluate the Cartesian product of *param_grid*."""
        keys = list(param_grid.keys())
        base = dict(fixed_options or {})
        points = []
        for combo in itertools.product(*(param_grid[k] for k in keys)):
            pt = dict(base)
            pt.update(dict(zip(keys, combo)))
            points.append(pt)
        return self._run_points(points, study=study, run_capacitance=run_capacitance)

    def run_doe(
        self,
        bounds: Mapping[str, tuple[float, float]],
        *,
        n_samples: int = 8,
        method: Literal["lhs", "sobol", "random"] = "lhs",
        seed: int = 42,
        unit: str = "",
        fixed_options: Mapping[str, Any] | None = None,
        study: Any = None,
        run_capacitance: bool = False,
    ) -> tuple[pd.DataFrame, list[SweepRecord]]:
        """Sample *bounds* via Latin Hypercube, Sobol, or uniform random DOE."""
        keys = list(bounds.keys())
        d = len(keys)
        if d == 0:
            raise ValueError("bounds must specify at least one parameter.")
        lo = np.array([float(bounds[k][0]) for k in keys], dtype=float)
        hi = np.array([float(bounds[k][1]) for k in keys], dtype=float)

        kind = str(method).lower()
        n_int = int(n_samples)
        if kind == "lhs":
            sampler = qmc.LatinHypercube(d=d, seed=seed)
            unit_pts = sampler.random(n=n_int)
        elif kind == "sobol":
            sampler = qmc.Sobol(d=d, scramble=True, seed=seed)
            unit_pts = sampler.random(n=n_int)
        elif kind == "random":
            rng = np.random.default_rng(seed)
            unit_pts = rng.random((n_int, d))
        else:
            raise ValueError(
                f"Unsupported DOE method {method!r}; expected 'lhs', 'sobol', or 'random'."
            )

        scaled = qmc.scale(unit_pts, lo, hi)
        base = dict(fixed_options or {})
        points = []
        for row_vals in scaled:
            pt = dict(base)
            for k, val in zip(keys, row_vals):
                pt[k] = f"{float(val):.6g}{unit}" if unit else float(val)
            points.append(pt)
        return self._run_points(points, study=study, run_capacitance=run_capacitance)


def export_virtual_chip_hdf5(
    filepath: str | Path,
    records: Sequence[SweepRecord],
    *,
    design_metadata: Mapping[str, Any] | None = None,
    schema_version: str = "1.0",
) -> Path:
    """Persist sweep records (parameters, modes, EPR, capacitance) to HDF5."""
    h5py = _require_h5py()
    out_path = Path(filepath)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    param_keys = sorted({k for r in records for k in r.params})
    metric_keys = sorted({k for r in records for k in r.metrics})
    str_dtype = h5py.string_dtype(encoding="utf-8")

    with h5py.File(out_path, "w") as h5f:
        h5f.attrs["schema_version"] = str(schema_version)
        h5f.attrs["num_records"] = len(records)
        if design_metadata is not None:
            h5f.attrs["design_metadata"] = json.dumps(dict(design_metadata))

        p_grp = h5f.create_group("parameters")
        for key in param_keys:
            vals = [r.params.get(key) for r in records]
            nums = [_numeric_scalar(v) for v in vals]
            if all(n is not None for n in nums):
                p_grp.create_dataset(key, data=np.asarray(nums, dtype=np.float64))
            else:
                p_grp.create_dataset(
                    key,
                    data=np.asarray(
                        ["" if v is None else str(v) for v in vals], dtype=object
                    ),
                    dtype=str_dtype,
                )

        m_grp = h5f.create_group("metrics")
        for key in metric_keys:
            vals = [r.metrics.get(key, np.nan) for r in records]
            nums = [_numeric_scalar(v) if v is not None else float("nan") for v in vals]
            if any(not np.isnan(n) for n in nums if n is not None) or all(
                n is not None for n in nums
            ):
                m_grp.create_dataset(key, data=np.asarray(nums, dtype=np.float64))

        rec_root = h5f.create_group("records")
        for idx, rec in enumerate(records):
            rg = rec_root.create_group(f"rec_{idx:05d}")
            rg.attrs["params_json"] = json.dumps(
                {
                    k: (float(v) if _numeric_scalar(v) is not None else str(v))
                    for k, v in rec.params.items()
                }
            )
            if rec.eigenmode is not None:
                eg = rg.create_group("eigenmode")
                eg.create_dataset(
                    "freqs_ghz",
                    data=np.asarray(rec.eigenmode.modes.freq_ghz, dtype=np.float64),
                )
                if rec.eigenmode.junction_epr is not None:
                    jepr = rec.eigenmode.junction_epr
                    eg.create_dataset(
                        "p_signed", data=np.asarray(jepr.p, dtype=np.float64)
                    )
                    eg.create_dataset("L_H", data=np.asarray(jepr.L, dtype=np.float64))
                    eg.create_dataset(
                        "junction_names",
                        data=np.asarray(jepr.junctions, dtype=object),
                        dtype=str_dtype,
                    )
            if rec.capacitance is not None:
                cg = rg.create_group("capacitance")
                df = rec.capacitance.matrix
                cg.attrs["units"] = str(rec.capacitance.units)
                cg.create_dataset("matrix", data=df.to_numpy(dtype=np.float64))
                cg.create_dataset(
                    "labels",
                    data=np.asarray([str(x) for x in df.index], dtype=object),
                    dtype=str_dtype,
                )

    return out_path


def load_virtual_chip_hdf5(filepath: str | Path) -> dict[str, Any]:
    """Load an HDF5 virtual-chip dataset created by :func:`export_virtual_chip_hdf5`."""
    h5py = _require_h5py()
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"HDF5 archive not found: {str(path)!r}.")

    with h5py.File(path, "r") as h5f:
        schema_version = str(h5f.attrs.get("schema_version", ""))
        num_records = int(h5f.attrs.get("num_records", 0))
        meta_raw = h5f.attrs.get("design_metadata")
        metadata = json.loads(str(meta_raw)) if meta_raw else {}

        param_cols: dict[str, Any] = {}
        if "parameters" in h5f:
            for key, ds in h5f["parameters"].items():
                arr = ds[()]
                if arr.dtype.kind in ("O", "S"):
                    param_cols[key] = [
                        v.decode("utf-8")
                        if isinstance(v, (bytes, bytearray))
                        else str(v)
                        for v in arr
                    ]
                else:
                    param_cols[key] = arr

        metric_cols: dict[str, Any] = {}
        if "metrics" in h5f:
            for key, ds in h5f["metrics"].items():
                metric_cols[key] = ds[()]

        records_data: list[dict[str, Any]] = []
        if "records" in h5f:
            for name in sorted(h5f["records"].keys()):
                rg = h5f["records"][name]
                item: dict[str, Any] = {
                    "params": json.loads(str(rg.attrs.get("params_json", "{}"))),
                }
                if "eigenmode" in rg:
                    eg = rg["eigenmode"]
                    eig_d: dict[str, Any] = {"freqs_ghz": eg["freqs_ghz"][()]}
                    if "p_signed" in eg:
                        eig_d["p_signed"] = eg["p_signed"][()]
                        eig_d["L_H"] = eg["L_H"][()]
                    item["eigenmode"] = eig_d
                if "capacitance" in rg:
                    cg = rg["capacitance"]
                    labels = [
                        v.decode("utf-8")
                        if isinstance(v, (bytes, bytearray))
                        else str(v)
                        for v in cg["labels"][()]
                    ]
                    item["capacitance"] = pd.DataFrame(
                        cg["matrix"][()], index=labels, columns=labels
                    )
                records_data.append(item)

    return {
        "schema_version": schema_version,
        "num_records": num_records,
        "design_metadata": metadata,
        "parameters": pd.DataFrame(param_cols),
        "metrics": pd.DataFrame(metric_cols),
        "records": records_data,
    }
