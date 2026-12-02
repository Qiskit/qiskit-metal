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
"""Tests for PR-M2: ElementTetN1SecondKind, SparseFactorizer, PortROM sensitivities/BBQ, and QSkfemRenderer."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np
import scipy.linalg as la
import scipy.sparse as sp
import scipy.sparse.linalg as spla

from qiskit_metal import designs
from qiskit_metal.analyses.fem.linear_solver import (
    SparseFactorizer,
    available_linear_backends,
    select_linear_backend,
)
from qiskit_metal.analyses.simulation import (
    EigenmodeSim,
    LumpedElementsSim,
    SolverBackend,
)
from qiskit_metal.qlibrary.qubits.transmon_pocket import TransmonPocket


def _has_spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


_HAS_SKFEM = _has_spec("skfem")
_HAS_GMSH = _has_spec("gmsh")
_HAS_PYEPR = _has_spec("pyEPR")
_HAS_PYEPR_IMMITTANCE = _has_spec("pyEPR.calcs.immittance")


class TestSparseFactorizer(unittest.TestCase):
    def test_available_backends_and_scipy_solve(self):
        avail = available_linear_backends()
        self.assertIn("scipy", avail)
        chosen = select_linear_backend("auto")
        self.assertIn(chosen, avail)

        n = 40
        rng = np.random.default_rng(7)
        B = sp.diags([-1.0, 4.0, -1.0], [-1, 0, 1], shape=(n, n), format="csc")
        x_true_1d = rng.normal(size=n)
        rhs_1d = B @ x_true_1d
        x_true_2d = rng.normal(size=(n, 3))
        rhs_2d = B @ x_true_2d

        with SparseFactorizer(B, backend="scipy", spd=True) as fac:
            self.assertEqual(fac.backend_used, "scipy")
            x1 = fac.solve(rhs_1d)
            x2 = fac.solve(rhs_2d)
            self.assertLess(
                np.linalg.norm(x1 - x_true_1d) / np.linalg.norm(x_true_1d), 1e-12
            )
            self.assertLess(
                np.linalg.norm(x2 - x_true_2d) / np.linalg.norm(x_true_2d), 1e-12
            )

        with self.assertRaises(RuntimeError):
            fac.solve(rhs_1d)

        with self.assertRaises(ValueError):
            select_linear_backend("nonexistent_solver")

    def test_mocked_cudss_and_cupy_iterative_dispatch(self):
        """cuDSS solves 1D/2D RHS column-wise via 1D reset_operands; GMRES handles rtol/tol."""
        n = 16
        rng = np.random.default_rng(19)
        B = sp.diags([-1.0, 5.0, -1.0], [-1, 0, 1], shape=(n, n), format="csc")
        x1_true = rng.normal(size=n)
        rhs1 = B @ x1_true
        x2_true = rng.normal(size=(n, 2))
        rhs2 = B @ x2_true

        def _make_fake_pkg(name: str, *, is_pkg: bool = True) -> types.ModuleType:
            mod = types.ModuleType(name)
            mod.__spec__ = importlib.machinery.ModuleSpec(name, None, is_package=is_pkg)
            if is_pkg:
                mod.__path__ = []
            return mod

        class _GpuArray(np.ndarray):
            def get(self) -> np.ndarray:
                return np.asarray(self)

        fake_cp = _make_fake_pkg("cupy")
        fake_cp.asarray = lambda a, dtype=None: np.asarray(a, dtype=dtype).view(
            _GpuArray
        )
        fake_cp.asnumpy = lambda a: np.asarray(a)
        fake_cp.zeros = lambda shape, dtype=float: np.zeros(shape, dtype=dtype).view(
            _GpuArray
        )
        fake_cp_cuda = _make_fake_pkg("cupy.cuda")
        fake_cp_runtime = _make_fake_pkg("cupy.cuda.runtime", is_pkg=False)
        fake_cp_runtime.getDeviceCount = lambda: 1
        fake_cp_cudss = _make_fake_pkg("cupy.cuda.cudss", is_pkg=False)
        fake_cp_cuda.runtime = fake_cp_runtime
        fake_cp_cuda.cudss = fake_cp_cudss
        fake_cp.cuda = fake_cp_cuda

        class _FakeGpuCsr:
            def __init__(self, mat: sp.csr_matrix):
                self._mat = mat
                self.dtype = mat.dtype

            def diagonal(self) -> _GpuArray:
                return self._mat.diagonal().view(_GpuArray)

        fake_cpx = _make_fake_pkg("cupyx")
        fake_cpx_scipy = _make_fake_pkg("cupyx.scipy")
        fake_cpx_sp = _make_fake_pkg("cupyx.scipy.sparse")
        fake_cpx_sp.csr_matrix = _FakeGpuCsr

        seen_gmres_kwargs: list[dict] = []

        class _FakeLinearOperator:
            def __init__(self, shape, matvec=None, dtype=None):
                self.shape = shape
                self.matvec = matvec
                self.dtype = dtype

        def _gmres_rtol(A_gpu, b_gpu, M=None, rtol=1e-5):
            seen_gmres_kwargs.append(
                {"mode": "rtol", "rtol": rtol, "has_M": M is not None}
            )
            return np.asarray(spla.spsolve(A_gpu._mat.tocsc(), np.asarray(b_gpu))).view(
                _GpuArray
            ), 0

        def _gmres_tol(A_gpu, b_gpu, M=None, tol=1e-5):
            seen_gmres_kwargs.append(
                {"mode": "tol", "tol": tol, "has_M": M is not None}
            )
            return np.asarray(spla.spsolve(A_gpu._mat.tocsc(), np.asarray(b_gpu))).view(
                _GpuArray
            ), 0

        fake_cpx_sp_linalg = _make_fake_pkg("cupyx.scipy.sparse.linalg", is_pkg=False)
        fake_cpx_sp_linalg.LinearOperator = _FakeLinearOperator
        fake_cpx_sp_linalg.gmres = _gmres_rtol
        fake_cpx_sp.linalg = fake_cpx_sp_linalg
        fake_cpx_scipy.sparse = fake_cpx_sp
        fake_cpx.scipy = fake_cpx_scipy

        recorded_rhs_shapes: list[tuple[int, ...]] = []

        class _FakeDirectSolver:
            def __init__(self, csr_gpu, dummy_rhs):
                self._mat = csr_gpu._mat.tocsc()
                self._b = np.asarray(dummy_rhs)

            def plan(self):
                return None

            def factorize(self):
                self._lu = spla.splu(self._mat)

            def reset_operands(self, *, b):
                recorded_rhs_shapes.append(tuple(np.asarray(b).shape))
                self._b = np.asarray(b)

            def solve(self):
                return self._lu.solve(self._b).view(_GpuArray)

            def free(self):
                return None

        fake_nv = _make_fake_pkg("nvmath")
        fake_nv_sp = _make_fake_pkg("nvmath.sparse")
        fake_nv_adv = _make_fake_pkg("nvmath.sparse.advanced", is_pkg=False)
        fake_nv_adv.DirectSolver = _FakeDirectSolver
        fake_nv_sp.advanced = fake_nv_adv
        fake_nv.sparse = fake_nv_sp

        # Without nvmath, _has_cudss must return False even if cupy.cuda.cudss exists
        cupy_only = {
            "cupy": fake_cp,
            "cupy.cuda": fake_cp_cuda,
            "cupy.cuda.runtime": fake_cp_runtime,
            "cupy.cuda.cudss": fake_cp_cudss,
            "cupyx": fake_cpx,
            "cupyx.scipy": fake_cpx_scipy,
            "cupyx.scipy.sparse": fake_cpx_sp,
            "cupyx.scipy.sparse.linalg": fake_cpx_sp_linalg,
            "nvmath": None,
            "nvmath.sparse": None,
            "nvmath.sparse.advanced": None,
        }
        with patch.dict(sys.modules, cupy_only):
            avail_no_nvmath = available_linear_backends()
            self.assertNotIn("cudss", avail_no_nvmath)
            self.assertIn("cupy_iterative", avail_no_nvmath)

        # With nvmath present, cudss solves both 1D and 2D RHS strictly 1D per column
        full_gpu = dict(cupy_only)
        full_gpu.update(
            {
                "nvmath": fake_nv,
                "nvmath.sparse": fake_nv_sp,
                "nvmath.sparse.advanced": fake_nv_adv,
            }
        )
        with patch.dict(sys.modules, full_gpu):
            self.assertIn("cudss", available_linear_backends())
            with SparseFactorizer(B, backend="cudss") as fac:
                self.assertEqual(fac.backend_used, "cudss")
                sol1 = fac.solve(rhs1)
                sol2 = fac.solve(rhs2)
                np.testing.assert_allclose(sol1, x1_true, rtol=1e-12)
                np.testing.assert_allclose(sol2, x2_true, rtol=1e-12)
                self.assertEqual(recorded_rhs_shapes, [(n,), (n,), (n,)])

            # cupy_iterative with modern rtol signature
            with SparseFactorizer(B, backend="cupy_iterative") as fac_it:
                np.testing.assert_allclose(fac_it.solve(rhs1), x1_true, rtol=1e-12)
                np.testing.assert_allclose(fac_it.solve(rhs2), x2_true, rtol=1e-12)

            # cupy_iterative with legacy tol-only signature
            fake_cpx_sp_linalg.gmres = _gmres_tol
            with SparseFactorizer(B, backend="cupy_iterative") as fac_it_tol:
                np.testing.assert_allclose(fac_it_tol.solve(rhs1), x1_true, rtol=1e-12)

        self.assertEqual(seen_gmres_kwargs[0]["mode"], "rtol")
        self.assertEqual(seen_gmres_kwargs[-1]["mode"], "tol")


@unittest.skipUnless(_HAS_SKFEM, "scikit-fem not installed")
class TestElementTetN1SecondKind(unittest.TestCase):
    def test_dof_count_de_rham_kernel_and_affine_exactness(self):
        from skfem import Basis, BilinearForm, Functional, LinearForm, MeshTet, asm
        from skfem.helpers import curl, dot
        import scipy.sparse.linalg as spla

        from qiskit_metal.analyses.fem.elements import ElementTetN1SecondKind

        el = ElementTetN1SecondKind()
        self.assertEqual(el.doflocs.shape, (20, 3))
        single = MeshTet(
            np.array(
                [[0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
            ),
            np.array([[0], [1], [2], [3]]),
        )
        b1 = Basis(single, el)
        self.assertEqual(b1.N, 20)

        mesh = MeshTet.init_tensor(
            np.linspace(0.0, 1.0, 4),
            np.linspace(0.0, 1.0, 4),
            np.linspace(0.0, 1.0, 4),
        )
        basis = Basis(mesh, el)
        S = asm(BilinearForm(lambda u, v, w: dot(curl(u), curl(v))), basis)
        M = asm(BilinearForm(lambda u, v, w: dot(u, v)), basis)

        # De Rham exactness: any u in P2 has grad(u) strictly in ker(curl)
        def u_fn(p):
            x, y, z = p
            return x**2 + 2.0 * x * y - 3.0 * z**2 + 1.5 * x - 4.0 * y + 0.5 * z

        u_nodal = u_fn(mesh.p)
        e = mesh.edges
        lo, hi = np.minimum(e[0], e[1]), np.maximum(e[0], e[1])
        p_mid = 0.5 * (mesh.p[:, lo] + mesh.p[:, hi])
        c_e = 4.0 * u_fn(p_mid) - 2.0 * (u_nodal[lo] + u_nodal[hi])
        g = np.zeros(basis.N)
        g[basis.dofs.edge_dofs[0]] = u_nodal[hi] - u_nodal[lo]
        g[basis.dofs.edge_dofs[1]] = c_e
        curl_ratio = abs(float(g @ (S @ g))) / float(g @ (M @ g))
        self.assertLess(curl_ratio, 1e-12)

        # Affine vector field L2 projection
        def affine(x, y, z):
            return np.array(
                [
                    1.2 - 0.5 * x + 2.1 * y - 0.3 * z,
                    -0.7 + 1.1 * x + 0.4 * y + 0.9 * z,
                    0.3 + 0.2 * x - 1.3 * y + 0.6 * z,
                ]
            )

        rhs = asm(
            LinearForm(lambda v, w: dot(affine(w.x[0], w.x[1], w.x[2]), v)), basis
        )
        u_coeff = spla.spsolve(M.tocsc(), rhs)
        ff = float(
            Functional(
                lambda w: dot(
                    affine(w.x[0], w.x[1], w.x[2]),
                    affine(w.x[0], w.x[1], w.x[2]),
                )
            ).assemble(basis)
        )
        rel_l2 = np.sqrt(abs(ff - float(u_coeff @ rhs)) / ff)
        self.assertLess(rel_l2, 1e-6)

    def test_tm110_cavity_order2_outperforms_order1(self):
        from skfem import Basis, BilinearForm, ElementTetN0, MeshTet, asm
        from skfem.helpers import curl, dot

        from qiskit_metal.analyses.fem.elements import ElementTetN1SecondKind

        mesh = MeshTet.init_tensor(
            np.linspace(0.0, 1.0, 4),
            np.linspace(0.0, 1.0, 4),
            np.linspace(0.0, 0.4, 3),
        )
        exact = 2.0 * np.pi**2

        errs = {}
        for label, el in (("n0", ElementTetN0()), ("n1_k2", ElementTetN1SecondKind())):
            basis = Basis(mesh, el)
            S = asm(BilinearForm(lambda u, v, w: dot(curl(u), curl(v))), basis)
            M = asm(BilinearForm(lambda u, v, w: dot(u, v)), basis)
            pec = basis.get_dofs(facets=mesh.boundary_facets()).flatten()
            free = np.setdiff1d(np.arange(basis.N), pec)
            vals = la.eigvalsh(
                S[free][:, free].toarray(),
                M[free][:, free].toarray(),
            )
            nz = vals[vals > 1.0]
            self.assertGreater(len(nz), 0)
            # No spurious low-frequency mode below TM110
            self.assertGreater(nz[0], 0.9 * exact)
            errs[label] = abs(float(nz[0]) - exact) / exact

        self.assertLess(errs["n1_k2"], 0.01)
        self.assertLess(errs["n1_k2"], errs["n0"] / 5.0)


@unittest.skipUnless(_HAS_SKFEM and _HAS_GMSH, "skfem + gmsh not installed")
class TestPackageFEMAndQSkfemRenderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from qiskit_metal.analyses.fem.solver import Package, mesh_package

        cls.pkg = Package(
            Lx=2.2,
            Ly=2.2,
            Lz=1.4,
            t=0.45,
            eps_r=11.45,
            metals={
                "Q1.pad_top": np.array(
                    [[0.8, 1.2], [1.4, 1.2], [1.4, 1.5], [0.8, 1.5]]
                ),
                "Q1.pad_bot": np.array(
                    [[0.8, 0.7], [1.4, 0.7], [1.4, 1.0], [0.8, 1.0]]
                ),
            },
            junctions={"Q1": (np.array([1.1, 1.0]), np.array([1.1, 1.2]))},
        )
        cls.pmesh = mesh_package(cls.pkg, h_metal=0.22, h_max=0.65, h_junction=0.08)

    def test_maxwell_order1_vs_order2_and_portrom_grad_bbq(self):
        from qiskit_metal.analyses.fem.solver import Electrostatics, MaxwellFEM, PortROM

        lj = {"Q1": 10e-9}
        fem1 = MaxwellFEM(self.pmesh, order=1, linear_backend="scipy")
        fem2 = MaxwellFEM(self.pmesh, order=2, linear_backend="scipy")

        m1 = fem1.eigenmodes(6.0e9, n=1, inductors=lj)
        m2 = fem2.eigenmodes(6.0e9, n=1, inductors=lj)
        self.assertEqual(len(m1), 1)
        self.assertEqual(len(m2), 1)
        self.assertGreater(m1[0].f, 1e8)
        self.assertGreater(m2[0].f, 1e8)

        # Point field evaluation for both order=1 and order=2
        probe_pt = np.array([[1.1], [1.1], [0.6]])
        e1 = fem1.field(m1[0].u, probe_pt)
        e2 = fem2.field(m2[0].u, probe_pt)
        self.assertEqual(e1.shape, (3, 1))
        self.assertEqual(e2.shape, (3, 1))
        self.assertTrue(np.all(np.isfinite(e2)))

        jepr = fem2.junction_epr(m2, lj)
        self.assertEqual(jepr.p.shape, (1, 1))
        self.assertGreater(abs(float(jepr.p[0, 0])), 0.0)

        # PortROM analytic Hellmann-Feynman gradient vs centered finite differences
        rom = PortROM(fem1, ["Q1"], 5.5e9, n_moments=4, verbose=False)
        freqs, grad, pnames = rom.eigenmode_grad(lj, fmin=1e8)
        self.assertEqual(pnames, ["Q1"])
        h = 1e-12
        f_plus, _ = rom.eigenmodes({"Q1": 10e-9 + h}, fmin=1e8)
        f_minus, _ = rom.eigenmodes({"Q1": 10e-9 - h}, fmin=1e8)
        fd = (f_plus[0] - f_minus[0]) / (2.0 * h)
        rel_grad_err = abs(grad[0, 0] - fd) / abs(fd)
        self.assertLess(rel_grad_err, 1e-7)

        if _HAS_PYEPR_IMMITTANCE:
            band = np.linspace(max(0.5e9, freqs[0] - 1.5e9), freqs[0] + 1.5e9, 40)
            bbq = rom.to_bbq(band, lj, cos_trunc=6, fock_trunc=6)
            self.assertIsNotNone(bbq)

        # Electrostatics P1 vs P2 on the same mesh
        e_p1 = Electrostatics(self.pmesh, order=1, linear_backend="scipy")
        e_p2 = Electrostatics(self.pmesh, order=2, linear_backend="scipy")
        self.assertLess(
            e_p2.port_capacitance("Q1.pad_top", "Q1.pad_bot"),
            e_p1.port_capacitance("Q1.pad_top", "Q1.pad_bot") * 1.05,
        )

    def test_qskfem_renderer_through_simulation_classes_and_epr(self):
        design = designs.DesignPlanar({}, overwrite_enabled=True)
        design.chips.main.size.size_x = "2.2mm"
        design.chips.main.size.size_y = "2.2mm"
        TransmonPocket(design, "Q1")

        skfem_r = design.renderers.skfem
        self.assertIsInstance(skfem_r, SolverBackend)
        self.assertEqual(skfem_r.element_table_data, {})
        skfem_r.options["h_max"] = 0.75
        skfem_r.options["h_metal"] = 0.25

        sim_e = EigenmodeSim(design, "skfem")
        sim_e.setup.n_modes = 1
        sim_e.setup.vars.Lj = "10nH"
        sim_e.run_sim()
        self.assertIsNotNone(sim_e.modes)
        self.assertEqual(len(sim_e.modes.freq_ghz), 1)
        self.assertIsNotNone(sim_e.junction_epr)
        self.assertEqual(sim_e.provenance.materials["silicon"], (11.45, "not set"))

        if _HAS_PYEPR:
            from qiskit_metal.analyses.quantization import EPRanalysis

            epr = EPRanalysis(design)
            epr.sim = sim_e
            res = epr.run_epr()
            self.assertIn("0", res)
            self.assertIn("chi_O1", res["0"])

        sim_c = LumpedElementsSim(design, "skfem")
        sim_c.run_sim()
        self.assertEqual(sim_c.units, "fF")
        self.assertIn("ground", sim_c.capacitance_matrix.index)
        self.assertLess(
            abs(float(sim_c.capacitance_matrix.values.sum(axis=1).max())), 1e-6
        )

        # P1-trap guard refuses combining order=2 Capacitance with order=1 Modes
        with self.assertRaisesRegex(ValueError, "P1 trap"):
            sim_c.capacitance.assert_compatible_with_mode(sim_e.modes)

        # Same order (order=2) succeeds
        sim_c_p1 = LumpedElementsSim(design, "skfem")
        skfem_r.options["electrostatic_order"] = 1
        sim_c_p1.run_sim()
        sim_c_p1.capacitance.assert_compatible_with_mode(sim_e.modes)


if __name__ == "__main__":
    unittest.main()
