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
"""Unit and integration tests for PR-M6:
- SurrogateBackend & AnalyticTransmonBackend (SolverBackend compliance + EPR + P1-trap)
- BatchSweeper (grid, LHS/Sobol DOE, parallel workers, EPR analysis)
- Virtual-chip HDF5 export/load (lazy h5py)
- DifferentiableTransmonPocket FP64 JAX Jacobians & optimize_transmon_layout
  chained through pyEPR.solvers.jax_solver.epr_value_and_grad
- Lite import isolation (no eager h5py / jax)
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from qiskit_metal import designs
from qiskit_metal.analyses.simulation import (
    AnalyticTransmonBackend,
    EigenmodeSim,
    LumpedElementsSim,
    SolverBackend,
    SurrogateBackend,
)
from qiskit_metal.analyses.simulation.problem import EigenmodeStudy
from qiskit_metal.analyses.simulation.results import (
    EigenmodeResult,
    JunctionEPR,
    Modes,
    Provenance,
)
from qiskit_metal.analyses.sweep_and_optimize import (
    BatchSweeper,
    DifferentiableTransmonPocket,
    export_virtual_chip_hdf5,
    load_virtual_chip_hdf5,
    optimize_transmon_layout,
)
from qiskit_metal.qlibrary.qubits.transmon_pocket import TransmonPocket


def _has_spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


_HAS_PYEPR = _has_spec("pyEPR")
_HAS_PYEPR_JAX = _has_spec("pyEPR.solvers.jax_solver")
_HAS_H5PY = _has_spec("h5py")
_HAS_JAX = _has_spec("jax")


class TestSurrogateAndAnalyticTransmonBackend(unittest.TestCase):
    def test_custom_surrogate_callable(self):
        design = designs.DesignPlanar({}, overwrite_enabled=True)
        TransmonPocket(design, "Q1")

        def _fake_eig(problem, study, mats):
            return EigenmodeResult(
                modes=Modes(freq_ghz=np.array([5.432])),
                junction_epr=JunctionEPR(
                    p=np.array([[0.98]]),
                    junctions=["j0"],
                    L=np.array([10e-9]),
                ),
                provenance=Provenance(backend="surrogate", element_order=1),
            )

        backend = SurrogateBackend(eigenmode_fn=_fake_eig)
        self.assertIsInstance(backend, SolverBackend)
        design.renderers["surrogate"] = backend
        sim = EigenmodeSim(design, "surrogate")
        sim.run_sim()
        self.assertAlmostEqual(float(sim.modes.freq_ghz[0]), 5.432)

    def test_analytic_transmon_through_sim_classes_p1_guard_and_epr(self):
        design = designs.DesignPlanar({}, overwrite_enabled=True)
        TransmonPocket(
            design,
            "Q1",
            options=dict(pad_width="455um", pad_height="300um", pad_gap="30um"),
        )
        backend = AnalyticTransmonBackend()
        self.assertIsInstance(backend, SolverBackend)
        design.renderers["analytic_transmon"] = backend

        sim_e = EigenmodeSim(design, "analytic_transmon")
        sim_e.setup.vars.Lj = "10nH"
        sim_e.run_sim()
        self.assertGreater(float(sim_e.modes.freq_ghz[0]), 2.5)
        self.assertLess(float(sim_e.modes.freq_ghz[0]), 9.0)

        sim_c = LumpedElementsSim(design, "analytic_transmon")
        sim_c.run_sim()
        self.assertEqual(sim_c.units, "fF")
        self.assertLess(
            abs(float(sim_c.capacitance_matrix.values.sum(axis=1).max())), 1e-6
        )
        sim_c.capacitance.assert_compatible_with_mode(sim_e.modes)

        # Monotonicity check: larger gap -> lower capacitance -> higher f0
        design.components["Q1"].options["pad_gap"] = "80um"
        design.rebuild()
        sim_e_wide = EigenmodeSim(design, "analytic_transmon")
        sim_e_wide.setup.vars.Lj = "10nH"
        sim_e_wide.run_sim()
        self.assertGreater(
            float(sim_e_wide.modes.freq_ghz[0]), float(sim_e.modes.freq_ghz[0])
        )

        if _HAS_PYEPR:
            from qiskit_metal.analyses.quantization import EPRanalysis

            epr = EPRanalysis(design)
            epr.sim = sim_e
            res = epr.run_epr()
            self.assertIn("0", res)
            self.assertIn("chi_O1", res["0"])


class TestBatchSweeperAndHDF5(unittest.TestCase):
    def _factory(self):
        d = designs.DesignPlanar({}, overwrite_enabled=True)
        TransmonPocket(d, "Q1")
        return d

    def test_grid_doe_and_parallel_sweeps(self):
        sweeper = BatchSweeper(
            self._factory,
            lambda _d: AnalyticTransmonBackend(),
            component_name="Q1",
            epr_analyze=_HAS_PYEPR,
            max_workers=2,
        )
        df_grid, recs = sweeper.run_grid(
            {"pad_width": ["400um", "500um"], "pad_gap": ["25um", "45um"]},
            study=EigenmodeStudy(n_modes=1),
            run_capacitance=True,
        )
        self.assertEqual(len(df_grid), 4)
        self.assertEqual(len(recs), 4)
        self.assertIn("mode_0_GHz", df_grid.columns)
        self.assertIn("max_C_fF", df_grid.columns)
        if _HAS_PYEPR:
            self.assertIn("alpha_MHz", df_grid.columns)

        df_lhs, _ = sweeper.run_doe(
            {"pad_width": (350.0, 550.0), "pad_gap": (20.0, 50.0)},
            n_samples=4,
            method="lhs",
            unit="um",
        )
        self.assertEqual(len(df_lhs), 4)

        df_sobol, _ = sweeper.run_doe(
            {"pad_width": (350.0, 550.0)},
            n_samples=4,
            method="sobol",
            unit="um",
        )
        self.assertEqual(len(df_sobol), 4)

    @unittest.skipUnless(_HAS_H5PY, "h5py not installed (optional [hdf5] extra)")
    def test_hdf5_virtual_chip_roundtrip(self):
        sweeper = BatchSweeper(
            self._factory,
            lambda _d: AnalyticTransmonBackend(),
            component_name="Q1",
            epr_analyze=False,
        )
        _, recs = sweeper.run_grid(
            {"pad_width": ["400um", "480um"]},
            run_capacitance=True,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            h5_path = Path(tmpdir) / "virtual_chip.h5"
            export_virtual_chip_hdf5(
                h5_path,
                recs,
                design_metadata={"chip": "main", "substrate": "silicon"},
            )
            loaded = load_virtual_chip_hdf5(h5_path)
            self.assertEqual(loaded["num_records"], 2)
            self.assertEqual(loaded["design_metadata"]["substrate"], "silicon")
            self.assertEqual(len(loaded["metrics"]), 2)
            self.assertIn("capacitance", loaded["records"][0])
            np.testing.assert_allclose(
                loaded["records"][0]["eigenmode"]["freqs_ghz"],
                recs[0].eigenmode.modes.freq_ghz,
            )


@unittest.skipUnless(_HAS_JAX, "jax not installed (optional [diff] extra)")
class TestDifferentiableCodesign(unittest.TestCase):
    def test_fp64_jacobian_matches_finite_differences(self):
        model = DifferentiableTransmonPocket(eps_r=11.45)
        x0 = np.array([455.0, 300.0, 30.0, 10.0], dtype=np.float64)
        _, jacs = model.jacobian_and_value(x0)

        eps = 1e-4
        fd_f0 = np.zeros(4, dtype=np.float64)
        fd_pz = np.zeros(4, dtype=np.float64)
        for i in range(4):
            dx = np.zeros(4, dtype=np.float64)
            dx[i] = eps * max(abs(x0[i]), 1.0)
            vp = model.predict(x0 + dx)
            vm = model.predict(x0 - dx)
            fd_f0[i] = (vp["f_0_GHz"] - vm["f_0_GHz"]) / (2.0 * dx[i])
            fd_pz[i] = (vp["phi_zpf"] - vm["phi_zpf"]) / (2.0 * dx[i])

        np.testing.assert_allclose(jacs["f_0_GHz"], fd_f0, rtol=1e-6, atol=1e-9)
        np.testing.assert_allclose(jacs["phi_zpf"], fd_pz, rtol=1e-6, atol=1e-9)

    @unittest.skipUnless(_HAS_PYEPR_JAX, "pyEPR.solvers.jax_solver required")
    def test_closed_loop_inverse_design_via_pyepr_hellmann_feynman(self):
        design = designs.DesignPlanar({}, overwrite_enabled=True)
        q1 = TransmonPocket(design, "Q1")

        target_f_ghz = 5.15
        target_alpha_mhz = -210.0
        out = optimize_transmon_layout(
            target_f_ghz,
            target_alpha_mhz,
            use_pyepr_epr_grad=True,
            maxiter=35,
        )
        self.assertLess(abs(out["f_ND_GHz"] - target_f_ghz), 0.02)
        self.assertLess(abs(out["alpha_MHz"] - target_alpha_mhz), 2.5)
        out["apply_to_component"](q1)
        self.assertIn("um", q1.options["pad_width"])
        self.assertIn("nH", q1.options["hfss_inductance"])


class TestLiteImportIsolation(unittest.TestCase):
    def test_importing_pr_m6_modules_keeps_heavy_deps_lazy(self):
        code = (
            "import sys; "
            "from qiskit_metal.analyses.simulation import AnalyticTransmonBackend, SurrogateBackend; "
            "from qiskit_metal.analyses.sweep_and_optimize import BatchSweeper, DifferentiableTransmonPocket, export_virtual_chip_hdf5, optimize_transmon_layout; "
            "bad = [m for m in ('jax', 'h5py', 'gmsh', 'skfem', 'pyaedt') if m in sys.modules]; "
            "assert not bad, bad"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
