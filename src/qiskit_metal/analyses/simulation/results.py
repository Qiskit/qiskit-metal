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
"""Solver-neutral result dataclasses, provenance, and the SolverBackend protocol.

Every solver backend (built-in or downstream plugin) accepts a
:class:`~qiskit_metal.analyses.simulation.problem.SimulationProblem` in
:meth:`SolverBackend.prepare` and returns structured results from
:meth:`SolverBackend.solve`:

- Eigenmode studies -> :class:`EigenmodeResult` (or :class:`Modes`)
- Electrostatic studies -> :class:`Capacitance`
- Driven studies -> :class:`Network`
- Magnetostatic studies -> :class:`Inductance`

Design and rationale: ``docs/architecture/solver_backends.md``, sections 3.10 and 3.12.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Protocol, runtime_checkable

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from qiskit_metal.analyses.simulation.capabilities import Capabilities
    from qiskit_metal.analyses.simulation.problem import SimulationProblem

__all__ = [
    "Capacitance",
    "Convergence",
    "EigenmodeResult",
    "Inductance",
    "JunctionEPR",
    "MeshStats",
    "Modes",
    "Network",
    "Provenance",
    "SolverBackend",
]


@dataclass(frozen=True)
class MeshStats:
    """Discretization summary attached to :class:`Provenance`.

    Attributes:
        elements: Number of volume (or active) mesh elements.
        unknowns: Number of algebraic DOFs in the solved linear system.
        h_min: Minimum element edge size (meters or design units, documented per backend).
        h_max: Maximum element edge size.
        mesh_id: Stable identifier for the mesh realization (used by the P1-trap guard).
        element_order: Finite-element polynomial/basis order on this mesh.
    """

    elements: int
    unknowns: int
    h_min: float | None = None
    h_max: float | None = None
    mesh_id: str | None = None
    element_order: int | None = None


@dataclass
class Provenance:
    """Backend metadata and assumptions recorded alongside simulation outputs."""

    backend: str
    backend_version: str | None = None
    element_order: int | None = None
    mesh: MeshStats | None = None
    converged: bool | None = None
    ignored_settings: dict[str, Any] = field(default_factory=dict)
    materials: dict[str, tuple[Any, Any]] = field(default_factory=dict)


@dataclass
class Convergence:
    """Pass-by-pass or mesh-by-mesh convergence history."""

    table: pd.DataFrame


@dataclass
class Modes:
    """Eigenfrequencies and quality factors from an eigenmode solve."""

    freq_ghz: np.ndarray
    q: np.ndarray | None = None
    fields: Any = None
    provenance: Provenance | None = None


@dataclass
class JunctionEPR:
    """Signed energy participation matrix and junction parameters.

    ``p`` has shape ``(n_modes, n_junctions)`` with sign carrying junction
    voltage orientation (``Pm = |p|``, ``Sm = sign(p)`` in pyEPR).
    """

    p: np.ndarray
    junctions: list[str]
    L: np.ndarray
    C: np.ndarray | None = None
    p_cap: np.ndarray | None = None
    surface_epr: dict[str, np.ndarray] | None = None

    def __post_init__(self) -> None:
        self.p = np.asarray(self.p, dtype=float)
        self.L = np.asarray(self.L, dtype=float)
        if self.C is not None:
            self.C = np.asarray(self.C, dtype=float)
        if self.p_cap is not None:
            self.p_cap = np.asarray(self.p_cap, dtype=float)
        if self.p.ndim != 2:
            raise ValueError(
                f"JunctionEPR.p must be 2D (n_modes, n_junctions); got shape {self.p.shape}."
            )
        if self.p.shape[1] != len(self.junctions):
            raise ValueError(
                f"JunctionEPR.p columns ({self.p.shape[1]}) != len(junctions) ({len(self.junctions)})."
            )
        if self.L.shape != (len(self.junctions),):
            raise ValueError(
                f"JunctionEPR.L shape {self.L.shape} != ({len(self.junctions)},)."
            )


@dataclass
class EigenmodeResult:
    """Combined output of an eigenmode solver run."""

    modes: Modes
    junction_epr: JunctionEPR | None = None
    convergence: Convergence | None = None
    provenance: Provenance | None = None


@dataclass
class Capacitance:
    """Maxwell capacitance matrix and discretization metadata."""

    matrix: pd.DataFrame
    units: str = "fF"
    per_pass: list[pd.DataFrame] | None = None
    ground_row: Literal["solved", "synthesized"] = "solved"
    method: str = ""
    provenance: Provenance | None = None
    convergence: Convergence | None = None

    def assert_compatible_with_mode(self, modes: Modes) -> None:
        """Refuse mixing an electrostatic solve and an eigenmode solve from
        incompatible element orders or meshes (the Stage-1 P1-trap guard).

        In a lowest-order Nédélec eigenmode solve (``order=1``), the static
        field lives in P1; combining it with a P2 capacitance (or a different
        mesh) silently double-counts or miscalibrates static capacitive energy.
        """
        cap_mesh = self.provenance.mesh if self.provenance is not None else None
        mode_mesh = modes.provenance.mesh if modes.provenance is not None else None

        cap_order = (
            self.provenance.element_order
            if self.provenance is not None and self.provenance.element_order is not None
            else (cap_mesh.element_order if cap_mesh is not None else None)
        )
        mode_order = (
            modes.provenance.element_order
            if modes.provenance is not None
            and modes.provenance.element_order is not None
            else (mode_mesh.element_order if mode_mesh is not None else None)
        )

        if cap_order is not None and mode_order is not None and cap_order != mode_order:
            raise ValueError(
                f"Incompatible discretization orders (P1 trap): capacitance has "
                f"element_order={cap_order} (method={self.method!r}), while modes "
                f"have element_order={mode_order}. Both must use the same order."
            )

        if (
            cap_mesh is not None
            and mode_mesh is not None
            and cap_mesh.mesh_id is not None
            and mode_mesh.mesh_id is not None
            and cap_mesh.mesh_id != mode_mesh.mesh_id
        ):
            raise ValueError(
                f"Incompatible meshes (P1 trap): capacitance mesh_id={cap_mesh.mesh_id!r} "
                f"does not match modes mesh_id={mode_mesh.mesh_id!r}."
            )


@dataclass
class Network:
    """Multi-port frequency-domain network parameters (Z, Y, S)."""

    freq_ghz: np.ndarray
    ports: list[str]
    z0: np.ndarray
    Z: np.ndarray | None = None
    Y: np.ndarray | None = None
    S: np.ndarray | None = None
    provenance: Provenance | None = None
    convergence: Convergence | None = None

    def _impedance_array(self) -> np.ndarray:
        """Return complex Z array of shape ``(n_freq, n_ports, n_ports)``."""
        if self.Z is not None:
            return np.asarray(self.Z, dtype=np.complex128)
        n_f = len(self.freq_ghz)
        n_p = len(self.ports)
        if self.Y is not None:
            Y = np.asarray(self.Y, dtype=np.complex128)
            Z = np.empty_like(Y)
            for k in range(n_f):
                Z[k] = np.linalg.inv(Y[k])
            return Z
        if self.S is not None:
            S = np.asarray(self.S, dtype=np.complex128)
            z0 = np.asarray(self.z0, dtype=float)
            if z0.ndim == 0:
                z0 = np.full(n_p, float(z0))
            sqrt_z0 = np.diag(np.sqrt(z0))
            eye = np.eye(n_p, dtype=np.complex128)
            Z = np.empty_like(S)
            for k in range(n_f):
                Z[k] = sqrt_z0 @ np.linalg.solve(eye - S[k], eye + S[k]) @ sqrt_z0
            return Z
        raise ValueError("Network contains none of Z, Y, or S matrices.")

    def to_dataframes(self) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return ``(df_z, df_y, df_s)`` flattened tables indexed by ``freq_GHz``."""
        freqs = np.asarray(self.freq_ghz, dtype=float)
        n_p = len(self.ports)
        names = [
            f"{self.ports[i]}_{self.ports[j]}" for i in range(n_p) for j in range(n_p)
        ]

        def _pack(arr: np.ndarray | None) -> pd.DataFrame:
            if arr is None:
                return pd.DataFrame(index=pd.Index(freqs, name="freq_GHz"))
            arr_c = np.asarray(arr, dtype=np.complex128).reshape(len(freqs), n_p * n_p)
            return pd.DataFrame(
                arr_c, index=pd.Index(freqs, name="freq_GHz"), columns=names
            )

        Z = (
            self._impedance_array()
            if self.Z is not None or self.S is not None or self.Y is not None
            else None
        )
        Y = self.Y
        if Y is None and Z is not None:
            Y = np.empty_like(Z)
            for k in range(len(freqs)):
                Y[k] = np.linalg.inv(Z[k])
        return _pack(Z), _pack(Y), _pack(self.S)

    def to_bbq(
        self,
        ljs_h: Any,
        *,
        method: str = "aaa",
        cos_trunc: int = 8,
        fock_trunc: int | tuple[int, ...] = 8,
        use_full_cos: bool = False,
        solver: str = "dvr",
        return_modes: bool = False,
        show_fit: bool = False,
    ) -> Any:
        """Quantize the multi-port impedance response using black-box quantization.

        Delegates lazily to :func:`pyEPR.calcs.immittance.immittance_quantization`.
        """
        try:
            from pyEPR.calcs.immittance import immittance_quantization
        except ImportError as exc:
            raise ImportError(
                "Network.to_bbq() requires pyEPR with black-box immittance "
                "quantization. Install with: pip install 'quantum-metal[epr]'"
            ) from exc

        zmat = self._impedance_array()
        freqs_hz = np.asarray(self.freq_ghz, dtype=float) * 1e9
        ljs_arr = np.asarray(ljs_h, dtype=float)
        return immittance_quantization(
            freqs_hz,
            zmat,
            ljs_arr,
            method=method,
            cos_trunc=cos_trunc,
            fock_trunc=fock_trunc,
            use_full_cos=use_full_cos,
            solver=solver,
            return_modes=return_modes,
            show_fit=show_fit,
        )


@dataclass
class Inductance:
    """Magnetostatic inductance matrix and discretization metadata."""

    matrix: pd.DataFrame
    units: str = "pH"
    provenance: Provenance | None = None
    convergence: Convergence | None = None


@runtime_checkable
class SolverBackend(Protocol):
    """Protocol implemented by solver-neutral backends (built-in or plugin)."""

    capabilities: "Capabilities"

    def prepare(self, problem: "SimulationProblem") -> None:
        """Translate geometry, boundary conditions, ports, and materials."""
        ...

    def solve(self, study: Any) -> Any:
        """Run the requested study and return structured neutral results."""
        ...
