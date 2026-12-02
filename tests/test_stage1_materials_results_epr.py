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
"""Stage-1 materials, results/provenance, neutral SolverBackend, and pyEPR bridge tests."""

from __future__ import annotations

import importlib.util
import math
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from qiskit_metal import Dict, designs
from qiskit_metal.analyses.quantization import EPRanalysis, LOManalysis
from qiskit_metal.analyses.simulation import (
    Capacitance,
    Convergence,
    EigenmodeResult,
    EigenmodeSim,
    JunctionEPR,
    LumpedElementsSim,
    MeshStats,
    Modes,
    Network,
    Provenance,
    ScatteringImpedanceSim,
    SolverBackend,
    UnresolvedMaterialError,
    default_materials,
    materials_provenance,
    resolve_design_materials,
    resolve_material,
)
from qiskit_metal.analyses.simulation.capabilities import (
    BUILTIN,
    BackendCapabilityError,
    Capabilities,
)
from qiskit_metal.analyses.simulation.problem import (
    DrivenStudy,
    EigenmodeStudy,
    ElectrostaticStudy,
    SimulationProblem,
)
from qiskit_metal.qlibrary.qubits.transmon_pocket import TransmonPocket


def _has_spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


_HAS_PYEPR = _has_spec("pyEPR")
_HAS_PYEPR_HDF5 = _has_spec("pyEPR.io_hdf5")
_HAS_PYEPR_OPEN_SYSTEM = _has_spec("pyEPR.calcs.open_system")
_HAS_PYEPR_IMMITTANCE = _has_spec("pyEPR.calcs.immittance")
_HAS_QUTIP = _has_spec("qutip")
_HAS_H5PY = _has_spec("h5py")
_HAS_GMSH = _has_spec("gmsh")


class _FakeLCBackend:
    """Analytic LC / resonator SolverBackend for testing the neutral simulation path."""

    name = "fake_lc"
    capabilities = Capabilities(
        label="Analytic LC fake backend",
        studies=frozenset({"eigenmode", "electrostatic", "driven"}),
        simulation_classes=True,
        ports=frozenset({"lumped_sheet", "lumped_line", "lumped_cpw"}),
        junctions=frozenset({"inductor", "port", "open"}),
        boundaries=frozenset({"pec", "open_electrostatic"}),
        outputs=frozenset(
            {"frequencies", "q", "junction_epr", "capacitance", "network"}
        ),
        geometry=frozenset({"ground_cutouts", "sheet_metal"}),
        materials=frozenset(
            {"options", "from_layer_stack", "loss_tangent", "anisotropic"}
        ),
        element_orders=(1, 2),
        adaptive_refinement=False,
        parallel="none",
    )

    def __init__(self, design, *, lj_h: float = 10e-9, cs_f: float = 80e-15):
        self.design = design
        self.lj_h = float(lj_h)
        self.cs_f = float(cs_f)
        self.prepared_problems: list[SimulationProblem] = []
        self.mats: dict = {}

    def prepare(self, problem: SimulationProblem) -> None:
        self.prepared_problems.append(problem)
        self.mats = resolve_design_materials(
            problem.design,
            overrides=getattr(problem, "materials", None),
        )

    def solve(self, study):
        prov = Provenance(
            backend="fake_lc",
            backend_version="1.0",
            element_order=study.order or 1,
            mesh=MeshStats(
                elements=100,
                unknowns=300,
                mesh_id="lc_m0",
                element_order=study.order or 1,
            ),
            converged=None,
            materials=materials_provenance(self.mats),
        )
        if isinstance(study, EigenmodeStudy):
            omega_0 = 1.0 / math.sqrt(self.lj_h * self.cs_f)
            f0_ghz = omega_0 / (2.0 * math.pi * 1e9)
            return EigenmodeResult(
                modes=Modes(
                    freq_ghz=np.array([f0_ghz], dtype=float),
                    q=np.array([1e6], dtype=float),
                    provenance=prov,
                ),
                junction_epr=JunctionEPR(
                    p=np.array([[1.0]], dtype=float),
                    junctions=["jj"],
                    L=np.array([self.lj_h], dtype=float),
                ),
                convergence=Convergence(
                    table=pd.DataFrame({"pass": [1], "freq_0_GHz": [f0_ghz]})
                ),
                provenance=prov,
            )

        if isinstance(study, ElectrostaticStudy):
            sample_path = Path(__file__).parent / "test_data" / "q3d_example.txt"
            from qiskit_metal.analyses.quantization.lumped_capacitive import (
                load_q3d_capacitance_matrix,
            )

            df_ff, units, _, _ = load_q3d_capacitance_matrix(
                str(sample_path), _disp=False
            )
            return Capacitance(
                matrix=df_ff,
                units=units or "fF",
                per_pass=[df_ff],
                ground_row="solved",
                method=f"fake-P{study.order or 1}",
                provenance=prov,
                convergence=Convergence(
                    table=pd.DataFrame(
                        {"pass": [1], "max_C_fF": [float(df_ff.values.max())]}
                    )
                ),
            )

        if isinstance(study, DrivenStudy):
            freqs_ghz = np.linspace(4.0, 7.0, 31)
            omega = 2.0 * math.pi * freqs_ghz * 1e9
            # Parallel tank impedance Z(w) = 1 / (j*w*C + 1/(j*w*L)) with tiny damping for numerical stability
            y = 1j * omega * self.cs_f + 1.0 / (1j * omega * self.lj_h) + 1e-7
            z = (1.0 / y)[:, None, None]
            return Network(
                freq_ghz=freqs_ghz,
                ports=["p1"],
                z0=np.array([50.0]),
                Z=z,
                provenance=prov,
            )

        raise TypeError(f"Unsupported study {type(study).__name__}")


class TestMaterials(unittest.TestCase):
    def test_defaults_have_no_loss_and_expected_permittivities(self):
        mats = default_materials()
        self.assertEqual(mats.vacuum.eps_r, 1.0)
        self.assertAlmostEqual(mats.silicon.eps_r, 11.45)
        self.assertEqual(mats.sapphire.eps_r, (9.3, 9.3, 11.5))
        for name, cfg in mats.items():
            self.assertNotIn(
                "tan_delta", cfg, f"Default material {name} must not set tan_delta"
            )

    def test_precedence_and_anisotropy_and_unresolved_error(self):
        row = {"eps_r": 12.1, "tan_delta": 1e-5}
        mat_row = resolve_material("silicon", layer_row=row)
        self.assertAlmostEqual(mat_row.eps_r_scalar(), 12.1)
        self.assertAlmostEqual(mat_row.tan_delta, 1e-5)

        mat_ovr = resolve_material(
            "silicon",
            overrides={"silicon": {"eps_r": 11.9}},
            layer_row=row,
        )
        self.assertAlmostEqual(mat_ovr.eps_r_scalar(), 11.9)
        self.assertAlmostEqual(mat_ovr.tan_delta, 1e-5)

        sapphire = resolve_material("sapphire")
        self.assertTrue(sapphire.is_anisotropic)
        self.assertEqual(sapphire.eps_r_tensor(), (9.3, 9.3, 11.5))
        with self.assertRaises(ValueError):
            sapphire.eps_r_scalar()

        with self.assertRaises(UnresolvedMaterialError):
            resolve_material("unobtanium")

    def test_resolve_design_materials_reads_chips_and_layer_stack(self):
        design = designs.DesignPlanar()
        mats = resolve_design_materials(design, overrides={"silicon": {"eps_r": 11.7}})
        self.assertIn("vacuum", mats)
        self.assertIn("silicon", mats)
        self.assertAlmostEqual(mats["silicon"].eps_r_scalar(), 11.7)
        prov = materials_provenance(mats)
        self.assertEqual(prov["silicon"], (11.7, "not set"))


@unittest.skipUnless(_HAS_GMSH, "gmsh not installed")
class TestElmerMaterialsSIF(unittest.TestCase):
    def _build_elmer_with_fake_groups(self, design):
        from qiskit_metal.renderers.renderer_elmer.elmer_renderer import QElmerRenderer

        er = QElmerRenderer(design, initiate=False)
        er._initiate_renderer()
        er.gmsh.physical_groups = {
            "global": {"vacuum_box": 100, "vacuum_box_sfs": 101},
            3: {"dielectric_substrate": 200, "metal_pad_sfs": 300},
        }
        er.nets = {"gnd": ["metal_pad"], 1: ["metal_pad"]}
        return er

    def test_default_sif_preserves_legacy_vacuum_and_silicon(self):
        design = designs.MultiPlanar({}, overwrite_enabled=True)
        er = self._build_elmer_with_fake_groups(design)
        with tempfile.TemporaryDirectory() as tmp:
            er._options["simulation_dir"] = tmp
            er.add_solution_setup("capacitance")
            mat_sif = er._elmer_runner._write_sif_material()
            body_sif = er._elmer_runner._write_sif_body()
        self.assertIn("! vacuum\nMaterial 1\n", mat_sif)
        self.assertIn(
            "  Electric Conductivity = 0.0\n  Relative Permittivity = 1\n", mat_sif
        )
        self.assertIn(
            "! silicon\nMaterial 2\n  Relative Permittivity = 11.45\n", mat_sif
        )
        self.assertIn("dielectric_substrate", body_sif)

    def test_material_override_sapphire_and_unknown_raise(self):
        design = designs.MultiPlanar({}, overwrite_enabled=True)
        er = self._build_elmer_with_fake_groups(design)
        er.options["material_properties"] = Dict(silicon=Dict(eps_r=11.9))
        er.add_solution_setup("capacitance")
        self.assertIn(
            "  Relative Permittivity = 11.9\n", er._elmer_runner._write_sif_material()
        )

        er2 = self._build_elmer_with_fake_groups(design)
        er2.options["materials"] = ["vacuum", "sapphire"]
        er2.add_solution_setup("capacitance")
        sap_sif = er2._elmer_runner._write_sif_material()
        self.assertIn("  Relative Permittivity(3) = 9.3 9.3 11.5\n", sap_sif)
        self.assertIn("Material = 2 ! sapphire", er2._elmer_runner._write_sif_body())

        er3 = self._build_elmer_with_fake_groups(design)
        er3.options["materials"] = ["vacuum", "nonexistent_dielectric"]
        with self.assertRaises(UnresolvedMaterialError):
            er3.add_solution_setup("capacitance")


class TestResultsAndP1Trap(unittest.TestCase):
    def test_p1_trap_guard_checks_order_and_mesh_id(self):
        df = pd.DataFrame([[100.0]], index=["q"], columns=["q"])
        prov_p1 = Provenance(
            backend="skfem",
            element_order=1,
            mesh=MeshStats(elements=10, unknowns=20, mesh_id="mA", element_order=1),
        )
        prov_p2 = Provenance(
            backend="skfem",
            element_order=2,
            mesh=MeshStats(elements=10, unknowns=40, mesh_id="mA", element_order=2),
        )
        prov_m1_other = Provenance(
            backend="skfem",
            element_order=1,
            mesh=MeshStats(elements=12, unknowns=24, mesh_id="mB", element_order=1),
        )
        modes_n0 = Modes(freq_ghz=np.array([5.0]), provenance=prov_p1)
        cap_p1 = Capacitance(matrix=df, method="skfem-P1", provenance=prov_p1)
        cap_p2 = Capacitance(matrix=df, method="skfem-P2", provenance=prov_p2)
        cap_other = Capacitance(matrix=df, method="skfem-P1", provenance=prov_m1_other)

        cap_p1.assert_compatible_with_mode(modes_n0)
        with self.assertRaisesRegex(ValueError, "P1 trap"):
            cap_p2.assert_compatible_with_mode(modes_n0)
        with self.assertRaisesRegex(ValueError, "mesh_id"):
            cap_other.assert_compatible_with_mode(modes_n0)


class TestNeutralSimulationAndEPR(unittest.TestCase):
    def setUp(self):
        self.design = designs.DesignPlanar({}, overwrite_enabled=True)
        TransmonPocket(self.design, "Q1", options={"connection_pads": {"a": {}}})
        self.backend = _FakeLCBackend(self.design, lj_h=10e-9, cs_f=80e-15)
        self.design._renderers["fake_lc"] = self.backend

    def test_protocol_and_capability_checks(self):
        self.assertIsInstance(self.backend, SolverBackend)
        sim = EigenmodeSim(self.design, "fake_lc")
        sim.setup.max_passes = (
            99  # changed from default -> triggers warning on adaptive_refinement=False
        )
        with self.assertLogs("metal", level="WARNING") as logs:
            _, setup_name = sim.run_sim()
        self.assertTrue(any("max_passes" in line for line in logs.output))
        self.assertEqual(setup_name, sim.sim_setup_name)
        self.assertEqual(sim.provenance.materials["silicon"], (11.45, "not set"))

        # Unsupported boundary fails before prepare()
        sim.model.materials = Dict(vacuum=Dict(eps_r=1.0), silicon=Dict(eps_r=11.45))
        before_calls = len(self.backend.prepared_problems)
        self.backend.capabilities = Capabilities(
            label="Restricted",
            studies=frozenset({"eigenmode"}),
            simulation_classes=True,
        )
        with self.assertRaises(BackendCapabilityError):
            sim.run_sim()
        self.assertEqual(len(self.backend.prepared_problems), before_calls)

    def test_lumped_elements_neutral_and_lom_parity(self):
        sim = LumpedElementsSim(self.design, "fake_lc")
        sim.run_sim()
        self.assertEqual(sim.units, "fF")
        self.assertFalse(sim.is_converged)
        self.assertIsNone(sim.provenance.converged)

        lom = LOManalysis(self.design)
        lom.sim = sim
        res_df = lom.run_lom()
        self.assertIn(1, res_df.index)
        self.assertAlmostEqual(float(res_df.loc[1, "fQ"]), 4.925, delta=0.5)

    def test_driven_neutral_and_network_dataframes(self):
        sim = ScatteringImpedanceSim(self.design, "fake_lc")
        sim.run_sim()
        self.assertIsInstance(sim.network, Network)
        self.assertFalse(sim.param_z.empty)
        self.assertFalse(sim.param_y.empty)

    @unittest.skipUnless(_HAS_PYEPR, "pyEPR not installed")
    def test_eigenmode_neutral_through_pyepr_from_arrays(self):
        sim = EigenmodeSim(self.design, "fake_lc")
        sim.run_sim()
        epr = EPRanalysis(self.design)
        epr.sim = sim
        results = epr.run_epr()
        var = results["0"]

        # Known transmon anharmonicity: |alpha| ~= E_C = e^2 / (2 h C_s)
        e_charge = 1.602176634e-19
        h_planck = 6.62607015e-34
        ec_mhz = (e_charge**2 / (2.0 * self.backend.cs_f)) / h_planck / 1e6
        chi_o1 = float(np.asarray(var["chi_O1"])[0, 0])
        self.assertAlmostEqual(abs(chi_o1), ec_mhz, delta=1e-3)
        chi_nd = float(np.asarray(var["chi_ND"])[0, 0])
        self.assertAlmostEqual(abs(chi_nd), ec_mhz, delta=25.0)

        # Heterogeneous truncation + matrix-free warning suppression
        with self.assertLogs("metal", level="WARNING"):
            epr._warn_large_hilbert_space((200, 200), solver="auto")
        # Matrix-free should not emit warning
        epr._warn_large_hilbert_space((200, 200), solver="mpo")

        res2 = epr.run_from_arrays(
            freqs_GHz=[5.5, 7.2],
            Ljs_H=[10e-9],
            p_signed=[[0.95], [0.05]],
            cos_trunc=6,
            fock_trunc=(6, 4),
        )
        self.assertIn("0", res2)
        self.assertIsNotNone(res2["0"]["f_ND"])

        if _HAS_H5PY and _HAS_PYEPR_HDF5:
            with tempfile.TemporaryDirectory() as tmp:
                h5_path = os.path.join(tmp, "epr_out.h5")
                out_path = epr.save_hdf5(h5_path)
                self.assertTrue(os.path.exists(out_path))

        if _HAS_QUTIP and _HAS_PYEPR_OPEN_SYSTEM:
            osys = epr.to_open_system(variation="0", fock_trunc=4)
            self.assertIn("H_hz", osys)
            self.assertIn("c_ops", osys)

    @unittest.skipUnless(_HAS_PYEPR_IMMITTANCE, "pyEPR.calcs.immittance not installed")
    def test_driven_to_bbq_quantization(self):
        sim = ScatteringImpedanceSim(self.design, "fake_lc")
        sim.run_sim()
        bbq = sim.network.to_bbq([10e-9], cos_trunc=6, fock_trunc=6)
        self.assertIsNotNone(bbq)


class TestDocsCapabilityHook(unittest.TestCase):
    def test_source_read_renders_rst_table(self):
        import importlib.util

        conf_path = Path(__file__).resolve().parents[1] / "docs" / "conf.py"
        text = conf_path.read_text(encoding="utf-8")
        self.assertIn("def _fill_capability_table", text)
        rst_path = (
            Path(__file__).resolve().parents[1] / "docs" / "simulation-pathways.rst"
        )
        rst_text = rst_path.read_text(encoding="utf-8")
        self.assertIn("{{ QM_CAPABILITY_TABLE }}", rst_text)

        from qiskit_metal.analyses.simulation.capabilities import capability_table

        rendered = rst_text.replace(
            "{{ QM_CAPABILITY_TABLE }}", capability_table("rst")
        )
        self.assertIn(".. list-table::", rendered)
        for name in BUILTIN:
            self.assertIn(name, rendered)


if __name__ == "__main__":
    unittest.main()
