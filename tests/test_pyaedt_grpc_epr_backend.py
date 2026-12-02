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
"""Unit & integration tests for PR-M5:
- QHFSSEigenmodePyaedt: gRPC run_epr() via pyEPR.PyaedtDistributedAnalysis,
  add_mesh(), and Stage-1 EigenmodeResult SolverBackend
- QHFSSDrivenmodalPyaedt: add_mesh() and Stage-1 Network SolverBackend
- QQ3DPyaedt: get_capacitance_all_passes() multi-freq & non-contiguous pass fix,
  convert_to_dataframe() float/strip fix, get_capacitance_matrix(), Capacitance backend
- Governance checks preserved (BUILTIN['aedt_hfss'].simulation_classes == False)
"""

from __future__ import annotations

import importlib.util
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

from qiskit_metal import Dict, designs
from qiskit_metal.analyses.simulation import ScatteringImpedanceSim
from qiskit_metal.analyses.simulation.capabilities import (
    BUILTIN,
    BackendCapabilityError,
    check_study,
)
from qiskit_metal.analyses.simulation.problem import (
    DrivenStudy,
    EigenmodeStudy,
    ElectrostaticStudy,
    SimulationProblem,
    Sweep,
)
from qiskit_metal.analyses.simulation.results import (
    Capacitance,
    EigenmodeResult,
    Network,
    SolverBackend,
)
from qiskit_metal.qlibrary.qubits.transmon_pocket import TransmonPocket


def _has_spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ModuleNotFoundError, ValueError):
        return False


_HAS_PYEPR = _has_spec("pyEPR")
_HAS_PYAEDT = _has_spec("ansys.aedt.core")


class _FakeSolutionData:
    def __init__(
        self,
        *,
        real=None,
        imag=None,
        mag=None,
        phase=None,
        intrinsics=None,
        active_intrinsic=None,
        units_data=None,
    ):
        self.full_matrix_mag_phase = (mag, phase)
        self.full_matrix_real_imag = (real, imag)
        self.intrinsics = intrinsics or {}
        self.active_intrinsic = active_intrinsic or {}
        self.units_data = units_data or {}


class TestPyAEDTQ3DBugfixesAndBackend(unittest.TestCase):
    def test_convert_to_dataframe_strips_whitespace_and_is_float(self):
        from qiskit_metal.renderers.renderer_ansys_pyaedt.q3d_renderer_aedt import (
            QQ3DPyaedt,
        )

        q3d = object.__new__(QQ3DPyaedt)
        q3d._design = designs.DesignPlanar({}, overwrite_enabled=True)
        series = pd.Series(
            {
                "C(pad_a , pad_a)": 85.0,
                "C(pad_a , pad_b)": -14.2,
                "C(pad_b , pad_a)": -14.2,
                "C(pad_b , pad_b)": 79.5,
            }
        )
        df = q3d.convert_to_dataframe(series)
        self.assertIsNotNone(df)
        self.assertEqual(list(df.index), ["pad_a", "pad_b"])
        self.assertEqual(list(df.columns), ["pad_a", "pad_b"])
        self.assertTrue(np.issubdtype(df.to_numpy().dtype, np.floating))
        self.assertAlmostEqual(float(df.loc["pad_a", "pad_b"]), -14.2)

    def test_get_capacitance_all_passes_multi_freq_non_contiguous_and_matrix(self):
        from qiskit_metal.renderers.renderer_ansys_pyaedt.q3d_renderer_aedt import (
            QQ3DPyaedt,
        )

        q3d = object.__new__(QQ3DPyaedt)
        q3d._design = designs.DesignPlanar({}, overwrite_enabled=True)
        q3d.current_app = MagicMock()
        q3d.current_app.matrices = [MagicMock()]
        q3d.current_app.matrices[0].get_sources_for_plot.return_value = [
            "C(gnd,gnd)",
            "C(gnd,q1)",
            "C(q1,gnd)",
            "C(q1,q1)",
        ]
        # Note Pass indices [2, 5] (> len=2) would have raised IndexError with .iloc[item-1]
        mag_df = pd.DataFrame(
            [
                {
                    "C(gnd,gnd)": 80.0,
                    "C(gnd,q1)": -80.0,
                    "C(q1,gnd)": -80.0,
                    "C(q1,q1)": 80.0,
                },
                {
                    "C(gnd,gnd)": 85.0,
                    "C(gnd,q1)": -85.0,
                    "C(q1,gnd)": -85.0,
                    "C(q1,q1)": 85.0,
                },
            ]
        )
        fake_sol = _FakeSolutionData(
            mag=mag_df,
            intrinsics={"Pass": [2, 5]},
            active_intrinsic={"Freq": [4.0, 5.0]},
            units_data={"C": "fF"},
        )
        q3d.current_app.post.get_solution_data.return_value = fake_sol

        all_passes = q3d.get_capacitance_all_passes("Setup1")
        self.assertIsNotNone(all_passes)
        self.assertEqual(set(all_passes.keys()), {4.0, 5.0})
        # Previously all_cap_data_magnitude leaked across both frequencies!
        self.assertEqual(len(all_passes[4.0]), 3)
        self.assertEqual(len(all_passes[5.0]), 3)
        self.assertEqual(all_passes[4.0][0], 4.0)
        self.assertEqual(all_passes[5.0][0], 5.0)
        self.assertAlmostEqual(float(all_passes[4.0][-1].loc["q1", "q1"]), 85.0)

        mat, units = q3d.get_capacitance_matrix("Setup1")
        self.assertEqual(units, "fF")
        self.assertAlmostEqual(float(mat.loc["q1", "q1"]), 85.0)

        # SolverBackend compliance + solve()
        self.assertIsInstance(q3d, SolverBackend)
        q3d.add_q3d_setup = MagicMock()
        q3d.analyze_setup = MagicMock()
        q3d._resolved_materials = {}
        cap = q3d.solve(ElectrostaticStudy())
        self.assertIsInstance(cap, Capacitance)
        self.assertEqual(cap.units, "fF")
        self.assertEqual(len(cap.per_pass), 2)
        self.assertAlmostEqual(float(cap.matrix.loc["q1", "q1"]), 85.0)


class TestPyAEDTEigenmodeAndDrivenBackend(unittest.TestCase):
    def test_eigenmode_add_mesh_and_grpc_run_epr_and_solver_backend(self):
        if not _HAS_PYEPR:
            self.skipTest("pyEPR not installed")
        from qiskit_metal.renderers.renderer_ansys_pyaedt.hfss_renderer_eigenmode_aedt import (
            QHFSSEigenmodePyaedt,
        )

        design = designs.DesignPlanar({}, overwrite_enabled=True)
        TransmonPocket(design, "Q1")

        eig = object.__new__(QHFSSEigenmodePyaedt)
        eig._design = design
        eig._options = Dict(max_mesh_length_jj="5um", lj="10nH")
        eig.activate_user_project_design = MagicMock()
        eig.assign_mesh = ["JJ_rect_Lj_Q1_rect_jj"]
        eig.current_app = MagicMock()
        eig.current_app.project_path = ""
        eig.current_app.project_name = "test_proj"
        eig.current_app.design_name = "test_design"
        eig.current_app.aedt_version_id = "2026.1"
        eig.setup_jjs_for_epr = MagicMock()
        eig.setup_dielectric_for_epr = MagicMock()

        eig.add_mesh(mesh_name="jj_fine")
        eig.current_app.mesh.assign_length_mesh.assert_called_once_with(
            ["JJ_rect_Lj_Q1_rect_jj"], maximum_length="5um", name="jj_fine"
        )

        # Verify gRPC run_epr calls ProjectInfo(do_connect=False) + PyaedtDistributedAnalysis
        fake_da = MagicMock()
        fake_da.freqs_GHz = np.array([5.15])
        fake_da.Ljs = np.array([10e-9])
        fake_da.PJ = np.array([[0.94]])
        fake_da.SJ = np.array([[1]])
        fake_da.junction_names = ["j0"]

        with (
            patch("pyEPR.ProjectInfo") as mock_pinfo_cls,
            patch(
                "pyEPR.PyaedtDistributedAnalysis", return_value=fake_da, create=True
            ) as mock_da_cls,
        ):
            mock_pinfo_cls.return_value = SimpleNamespace(junctions={}, dissipative={})
            res = eig.run_epr(use_pyaedt=True, print_result=False)

        mock_pinfo_cls.assert_called_once_with(do_connect=False)
        mock_da_cls.assert_called_once()
        self.assertIn("results", res)
        self.assertIn("0", res["results"])
        self.assertIn("0", eig.epr_quantum_analysis.results)
        self.assertIn("chi_O1", eig.epr_quantum_analysis.results["0"])

        # Verify Stage-1 SolverBackend EigenmodeResult
        self.assertIsInstance(eig, SolverBackend)
        eig.add_hfss_em_setup = MagicMock(return_value=SimpleNamespace(name="EigSetup"))
        eig.analyze_setup = MagicMock(return_value=True)
        eig._resolved_materials = {}
        with (
            patch(
                "pyEPR.ProjectInfo",
                return_value=SimpleNamespace(junctions={}, dissipative={}),
            ),
            patch("pyEPR.PyaedtDistributedAnalysis", return_value=fake_da, create=True),
        ):
            eig_res = eig.solve(EigenmodeStudy(n_modes=1))
        self.assertIsInstance(eig_res, EigenmodeResult)
        self.assertEqual(len(eig_res.modes.freq_ghz), 1)
        self.assertAlmostEqual(float(eig_res.junction_epr.p[0, 0]), 0.94)

    def test_driven_modal_add_mesh_and_network_solver_backend(self):
        from qiskit_metal.renderers.renderer_ansys_pyaedt.hfss_renderer_drivenmodal_aedt import (
            QHFSSDrivenmodalPyaedt,
        )

        design = designs.DesignPlanar({}, overwrite_enabled=True)
        dm = object.__new__(QHFSSDrivenmodalPyaedt)
        dm._design = design
        dm._options = Dict(max_mesh_length_jj="8um")
        dm.port_list_dict = {("Q1", "a"): 50.0}
        dm.assign_mesh = []
        dm.current_app = MagicMock()
        dm._resolved_materials = {}

        dm.add_mesh(mesh_name="port_fine")
        dm.current_app.mesh.assign_length_mesh.assert_called_once_with(
            ["Port_Q1_a"], maximum_length="8um", name="port_fine"
        )

        self.assertIsInstance(dm, SolverBackend)
        dm.add_hfss_dm_setup = MagicMock(return_value=SimpleNamespace(name="DMSetup"))
        dm.add_sweep = MagicMock()
        dm.analyze_setup = MagicMock(return_value=True)
        freqs = np.array([4.0, 5.0, 6.0])
        real_df = pd.DataFrame(
            {"S(Port_Q1_a,Port_Q1_a)": [0.1, -0.2, 0.1]}, index=freqs
        )
        imag_df = pd.DataFrame(
            {"S(Port_Q1_a,Port_Q1_a)": [0.05, 0.0, -0.05]}, index=freqs
        )
        dm.get_ansys_solution_data = MagicMock(
            return_value={"real": real_df, "imag": imag_df}
        )

        net = dm.solve(DrivenStudy(sweep=Sweep(start_ghz=4.0, stop_ghz=6.0, count=3)))
        self.assertIsInstance(net, Network)
        self.assertEqual(net.ports, ["Port_Q1_a"])
        self.assertEqual(net.S.shape, (3, 1, 1))
        df_z, df_y, df_s = net.to_dataframes()
        self.assertEqual(len(df_z), 3)
        self.assertEqual(len(df_y), 3)
        self.assertEqual(len(df_s), 3)

    def test_governance_builtin_aedt_hfss_still_rejected(self):
        self.assertFalse(BUILTIN["aedt_hfss"].simulation_classes)
        with self.assertRaises(BackendCapabilityError):
            check_study("aedt_hfss", "driven", "ScatteringImpedanceSim")
        if _HAS_PYAEDT:
            design = designs.DesignPlanar({}, overwrite_enabled=True)
            with self.assertRaises(BackendCapabilityError):
                ScatteringImpedanceSim(design, "aedt_hfss").run_sim()


if __name__ == "__main__":
    unittest.main(verbosity=2)
