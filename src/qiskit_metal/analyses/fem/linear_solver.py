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
"""Hardware-agnostic sparse linear solver abstraction for finite-element models.

Supports:
- ``"scipy"``: SciPy SuperLU (always available, CPU)
- ``"cholmod"``: SuiteSparse CHOLMOD via ``scikit-sparse`` (SPD CPU)
- ``"cudss"``: NVIDIA cuDSS via ``nvmath`` / ``cupy`` (CUDA GPU, CUDA 13+)
- ``"cupy_iterative"``: CuPy GPU preconditioned GMRES / CG (CUDA / ROCm GPU)
- ``"petsc"``: ``petsc4py`` parallel distributed KSP/LU (MPI clusters)

All accelerator modules are imported lazily on demand so importing this module
in a lite install adds zero heavy dependencies.
"""

from __future__ import annotations

import importlib.util
import inspect
import time
from typing import Any

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

__all__ = [
    "SparseFactorizer",
    "available_linear_backends",
    "select_linear_backend",
]

_ALL_BACKENDS = ("scipy", "cholmod", "cudss", "cupy_iterative", "petsc")


def _has_spec(name: str) -> bool:
    """Return True if ``name`` can be resolved without importing it."""
    try:
        return importlib.util.find_spec(name) is not None
    except (ModuleNotFoundError, ValueError):
        return False


def _has_gpu_cupy() -> bool:
    if not _has_spec("cupy"):
        return False
    try:
        import cupy as cp

        return int(cp.cuda.runtime.getDeviceCount()) > 0
    except Exception:
        return False


def _has_cudss() -> bool:
    if not _has_gpu_cupy():
        return False
    if _has_spec("nvmath"):
        try:
            import nvmath.sparse.advanced  # noqa: F401

            return True
        except Exception:
            pass
    return False


def available_linear_backends() -> list[str]:
    """Return list of sparse linear solver backends usable in this runtime."""
    avail = ["scipy"]
    if _has_spec("sksparse.cholmod"):
        avail.append("cholmod")
    if _has_cudss():
        avail.append("cudss")
    if _has_gpu_cupy():
        avail.append("cupy_iterative")
    if _has_spec("petsc4py.PETSc"):
        avail.append("petsc")
    return avail


def select_linear_backend(preferred: str = "auto", *, spd: bool = False) -> str:
    """Choose an active backend name for sparse factorization/solve."""
    avail = available_linear_backends()
    if preferred == "auto":
        if "cudss" in avail:
            return "cudss"
        if spd and "cholmod" in avail:
            return "cholmod"
        return "scipy"
    if preferred not in _ALL_BACKENDS:
        raise ValueError(
            f"Unknown linear backend {preferred!r}; expected one of {_ALL_BACKENDS}."
        )
    if preferred not in avail:
        raise RuntimeError(
            f"Requested linear backend {preferred!r} is unavailable in this environment. "
            f"Available backends: {avail}."
        )
    return preferred


def _solve_cols(b: np.ndarray, solve_1d) -> np.ndarray:
    """Solve 1D vector or 2D column-stacked RHS using a 1D column solver."""
    if b.ndim == 1:
        return solve_1d(b)
    if b.ndim == 2:
        return np.column_stack([solve_1d(b[:, j]) for j in range(b.shape[1])])
    raise ValueError(
        f"Expected 1D or 2D RHS array, got {b.ndim}D with shape {b.shape}."
    )


class SparseFactorizer:
    """Reusable sparse direct/iterative solver factorizing ``A`` once for many RHS."""

    def __init__(
        self,
        A: sp.spmatrix,
        *,
        backend: str = "auto",
        symmetric: bool = True,
        hermitian: bool = False,
        spd: bool = False,
    ) -> None:
        A_csc = sp.csc_matrix(A)
        if A_csc.ndim != 2 or A_csc.shape[0] != A_csc.shape[1]:
            raise ValueError(f"Expected square sparse matrix, got shape {A_csc.shape}.")

        self.shape = A_csc.shape
        self.nnz = int(A_csc.nnz)
        self.symmetric = bool(symmetric)
        self.hermitian = bool(hermitian)
        self.spd = bool(spd)
        self.backend_requested = backend
        self.backend_used = select_linear_backend(backend, spd=spd)
        self._solver: Any = None
        self._device_matrix: Any = None
        self._petsc_ksp: Any = None
        self._closed = False

        t0 = time.perf_counter()
        if self.backend_used == "scipy":
            self._solver = spla.splu(A_csc)
        elif self.backend_used == "cholmod":
            from sksparse.cholmod import cholesky

            try:
                self._solver = cholesky(A_csc)
            except Exception:
                # CHOLMOD requires SPD matrices; fall back cleanly to SuperLU for
                # symmetric indefinite shift-invert Maxwell systems.
                self.backend_used = "scipy"
                self._solver = spla.splu(A_csc)
        elif self.backend_used == "cudss":
            self._init_cudss(A_csc)
        elif self.backend_used == "cupy_iterative":
            self._init_cupy_iterative(A_csc)
        elif self.backend_used == "petsc":
            self._init_petsc(A_csc)
        self.factor_time_s = float(time.perf_counter() - t0)

    def _init_cudss(self, A_csc: sp.csc_matrix) -> None:
        import cupy as cp
        import cupyx.scipy.sparse as cpx_sp

        csr_gpu = cpx_sp.csr_matrix(A_csc.tocsr())
        self._device_matrix = csr_gpu
        try:
            import nvmath.sparse.advanced as nvsp

            dummy_rhs = cp.zeros(self.shape[0], dtype=csr_gpu.dtype)
            solver = nvsp.DirectSolver(csr_gpu, dummy_rhs)
            solver.plan()
            solver.factorize()
            self._solver = ("nvmath", solver)
            return
        except Exception:
            self._solver = None

        # Fallback inside CUDA env to CuPy SPSolve / SuperLU if nvmath DirectSolver unavailable
        self.backend_used = "scipy"
        self._device_matrix = None
        self._solver = spla.splu(A_csc)

    def _init_cupy_iterative(self, A_csc: sp.csc_matrix) -> None:
        import cupyx.scipy.sparse as cpx_sp

        csr_gpu = cpx_sp.csr_matrix(A_csc.tocsr())
        self._device_matrix = csr_gpu
        diag = csr_gpu.diagonal()
        inv_diag = 1.0 / np.where(np.abs(diag.get()) > 0, diag.get(), 1.0)
        import cupy as cp

        self._solver = ("cupy_iter", cp.asarray(inv_diag))

    def _init_petsc(self, A_csc: sp.csc_matrix) -> None:
        from petsc4py import PETSc

        A_csr = A_csc.tocsr()
        pmat = PETSc.Mat().createAIJ(
            size=A_csr.shape,
            csr=(A_csr.indptr, A_csr.indices, A_csr.data),
        )
        pmat.assemble()
        ksp = PETSc.KSP().create()
        ksp.setOperators(pmat)
        ksp.setType("preonly")
        ksp.getPC().setType("cholesky" if self.spd else "lu")
        ksp.setUp()
        self._petsc_ksp = ksp
        self._device_matrix = pmat

    def solve(self, rhs: np.ndarray) -> np.ndarray:
        """Solve ``A x = rhs`` for a 1D vector or 2D column-stacked RHS."""
        if self._closed:
            raise RuntimeError("SparseFactorizer has already been closed.")
        b = np.asarray(rhs)
        if b.shape[0] != self.shape[0]:
            raise ValueError(
                f"RHS leading dimension {b.shape[0]} != matrix size {self.shape[0]}."
            )

        if self.backend_used == "scipy":
            return self._solver.solve(b)

        if self.backend_used == "cholmod":
            return _solve_cols(b, self._solver)

        if self.backend_used == "cudss":
            import cupy as cp

            kind, solver = self._solver
            assert kind == "nvmath"
            dtype = self._device_matrix.dtype

            def _solve_cudss_1d(vec_np: np.ndarray) -> np.ndarray:
                b_gpu = cp.asarray(vec_np, dtype=dtype)
                solver.reset_operands(b=b_gpu)
                x_gpu = solver.solve()
                return cp.asnumpy(x_gpu)

            return _solve_cols(b, _solve_cudss_1d)

        if self.backend_used == "cupy_iterative":
            import cupy as cp
            from cupyx.scipy.sparse.linalg import LinearOperator, gmres

            _, inv_diag = self._solver
            n = self.shape[0]
            dtype = self._device_matrix.dtype
            precond = LinearOperator((n, n), matvec=lambda v: inv_diag * v, dtype=dtype)
            tol_key = "rtol" if "rtol" in inspect.signature(gmres).parameters else "tol"

            def _solve_1d(vec_np: np.ndarray) -> np.ndarray:
                kwargs = {"M": precond, tol_key: 1e-10}
                x_g, info = gmres(
                    self._device_matrix,
                    cp.asarray(vec_np, dtype=dtype),
                    **kwargs,
                )
                if info != 0:
                    raise RuntimeError(f"CuPy GMRES failed to converge (info={info}).")
                return cp.asnumpy(x_g)

            return _solve_cols(b, _solve_1d)

        if self.backend_used == "petsc":
            from petsc4py import PETSc

            def _solve_1d(vec_np: np.ndarray) -> np.ndarray:
                vx = PETSc.Vec().createSeq(self.shape[0])
                vb = PETSc.Vec().createWithArray(
                    np.asarray(vec_np, dtype=PETSc.ScalarType)
                )
                self._petsc_ksp.solve(vb, vx)
                return vx.getArray().copy()

            return _solve_cols(b, _solve_1d)

        raise RuntimeError(f"Unsupported backend state {self.backend_used!r}.")

    def close(self) -> None:
        """Release solver handles and optional GPU/PETSc allocations."""
        if self._closed:
            return
        if isinstance(self._solver, tuple) and self._solver[0] == "nvmath":
            try:
                self._solver[1].free()
            except Exception:
                pass
        if self._petsc_ksp is not None:
            try:
                self._petsc_ksp.destroy()
            except Exception:
                pass
        self._solver = None
        self._device_matrix = None
        self._petsc_ksp = None
        self._closed = True

    def __enter__(self) -> "SparseFactorizer":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
