# This code is part of Qiskit.
#
# (C) Copyright IBM 2017, 2021.
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at http://www.apache.org/licenses/LICENSE-2.0.
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.


"""Qiskit Metal unit tests analyses functionality."""

import unittest
from unittest.mock import MagicMock, patch
import matplotlib.pyplot as _plt

from qiskit_metal import designs
from qiskit_metal.renderers import setup_default
from qiskit_metal.renderers.renderer_ansys.ansys_renderer import QAnsysRenderer
from qiskit_metal.renderers.renderer_ansys.q3d_renderer import QQ3DRenderer
from qiskit_metal.renderers.renderer_ansys.hfss_renderer import QHFSSRenderer
from qiskit_metal.renderers.renderer_base.renderer_base import QRenderer
from qiskit_metal.renderers.renderer_base.renderer_gui_base import QRendererGui
from qiskit_metal.renderers.renderer_gds.gds_renderer import QGDSRenderer
from qiskit_metal.renderers.renderer_mpl.mpl_interaction import MplInteraction
from qiskit_metal.renderers.renderer_gmsh.gmsh_renderer import QGmshRenderer
from qiskit_metal.renderers.renderer_elmer.elmer_renderer import QElmerRenderer
from qiskit_metal.renderers.renderer_ansys_pyaedt.hfss_renderer_eigenmode_aedt import (
    QHFSSEigenmodePyaedt,
)
from qiskit_metal.renderers.renderer_ansys_pyaedt.hfss_renderer_drivenmodal_aedt import (
    QHFSSDrivenmodalPyaedt,
)
from qiskit_metal.renderers.renderer_ansys_pyaedt.q3d_renderer_aedt import QQ3DPyaedt

from qiskit_metal.renderers.renderer_ansys import ansys_renderer

from qiskit_metal.qgeometries.qgeometries_handler import QGeometryTables
from qiskit_metal.qlibrary.qubits.transmon_pocket import TransmonPocket
from qiskit_metal import draw


class TestRenderers(unittest.TestCase):
    """Unit test class."""

    def setUp(self):
        """Setup unit test."""

    def tearDown(self):
        """Tie any loose ends."""

    def test_renderer_instanitate_qansys_renderer(self):
        """Test instantiation of QAnsysRenderer in ansys_renderer.py"""
        design = designs.DesignPlanar()
        try:
            QAnsysRenderer(design, initiate=False)
        except Exception:
            self.fail("QAnsysRenderer() failed")

    def test_renderer_instantiate_gdsrender(self):
        """Test instantiation of QGDSRenderer in gds_renderer.py."""
        design = designs.DesignPlanar()
        try:
            QGDSRenderer(design)
        except Exception:
            self.fail("QGDSRenderer(design) failed")

        try:
            QGDSRenderer(design, initiate=False)
        except Exception:
            self.fail("QGDSRenderer(design, initiate=False) failed")

        try:
            QGDSRenderer(design, initiate=False, render_template={})
        except Exception:
            self.fail("QGDSRenderer(design, initiate=False, render_template={}) failed")

        try:
            QGDSRenderer(design, initiate=False, render_options={})
        except Exception:
            self.fail("QGDSRenderer(design, initiate=False, render_options={}) failed")

    def test_renderer_instantiate_mplinteraction(self):
        """Test instantiation of MplInteraction in mpl_interaction.py."""
        try:
            MplInteraction(_plt)
        except Exception:
            self.fail("MplInteraction(None) failed")

    def test_renderer_instantiate_qq3d_renderer(self):
        """Test instantiation of QQ3DRenderer in q3d_renderer.py."""
        design = designs.DesignPlanar()
        try:
            QQ3DRenderer(design, initiate=False)
        except Exception:
            self.fail("QQ3DRenderer failed")

    def test_renderer_instantiate_qhfss_renderer(self):
        """Test instantiation of QHFSSRenderer in hfss_renderer.py."""
        design = designs.DesignPlanar()
        try:
            QHFSSRenderer(design, initiate=False)
        except Exception:
            self.fail("QHFSSRenderer failed")

    def test_renderer_instantiate_qgmsh_renderer(self):
        """Test instantiation of QGmshRenderer in gmsh_renderer.py."""
        design = designs.DesignPlanar()
        try:
            QGmshRenderer(design)
        except Exception:
            self.fail("QGmshRenderer(design) failed")

        try:
            QGmshRenderer(design, initiate=False)
        except Exception:
            self.fail("QGmshRenderer(design, initiate=False) failed in DesignPLanar")

        try:
            QGmshRenderer(design, initiate=False, options={})
        except Exception:
            self.fail(
                "QGmshRenderer(design, initiate=False, options={}) failed in DesignPLanar"
            )

    def test_renderer_instantiate_qelmer_renderer(self):
        """Test instantiation of QElmerRenderer in elmer_renderer.py."""
        design = designs.MultiPlanar()
        try:
            QElmerRenderer(design)
        except Exception:
            self.fail("QElmerRenderer(design) failed")

        try:
            QElmerRenderer(design, initiate=False)
        except Exception:
            self.fail("QElmerRenderer(design, initiate=False) failed in MultiPlanar")

        try:
            QElmerRenderer(design, initiate=False, options={})
        except Exception:
            self.fail(
                "QElmerRenderer(design, initiate=False, options={}) failed in MultiPlanar"
            )

    def test_renderer_qansys_renderer_options(self):
        """Test that defaults in QAnsysRenderer were not accidentally changed."""
        design = designs.DesignPlanar()
        renderer = QAnsysRenderer(design, initiate=False)
        options = renderer.default_options

        self.assertEqual(len(options), 14)
        self.assertEqual(options["Lj"], "10nH")
        self.assertEqual(options["Cj"], 0)
        self.assertEqual(options["_Rj"], 0)
        self.assertEqual(options["max_mesh_length_jj"], "7um")
        self.assertEqual(options["max_mesh_length_port"], "7um")
        self.assertEqual(options["project_path"], None)
        self.assertEqual(options["project_name"], None)
        self.assertEqual(options["design_name"], None)
        self.assertEqual(options["x_buffer_width_mm"], 0.2)
        self.assertEqual(options["y_buffer_width_mm"], 0.2)
        self.assertEqual(options["wb_threshold"], "400um")
        self.assertEqual(options["wb_offset"], "0um")
        self.assertEqual(options["wb_size"], 5)

        self.assertEqual(len(options["plot_ansys_fields_options"]), 13)
        self.assertEqual(options["plot_ansys_fields_options"]["name"], "NAME:Mag_E1")
        self.assertEqual(options["plot_ansys_fields_options"]["UserSpecifyName"], "0")
        self.assertEqual(options["plot_ansys_fields_options"]["UserSpecifyFolder"], "0")
        self.assertEqual(options["plot_ansys_fields_options"]["QuantityName"], "Mag_E")
        self.assertEqual(options["plot_ansys_fields_options"]["PlotFolder"], "E Field")
        self.assertEqual(
            options["plot_ansys_fields_options"]["StreamlinePlot"], "False"
        )
        self.assertEqual(
            options["plot_ansys_fields_options"]["AdjacentSidePlot"], "False"
        )
        self.assertEqual(options["plot_ansys_fields_options"]["FullModelPlot"], "False")
        self.assertEqual(
            options["plot_ansys_fields_options"]["IntrinsicVar"], "Phase='0deg'"
        )
        self.assertEqual(options["plot_ansys_fields_options"]["PlotGeomInfo_0"], "1")
        self.assertEqual(
            options["plot_ansys_fields_options"]["PlotGeomInfo_1"], "Surface"
        )
        self.assertEqual(
            options["plot_ansys_fields_options"]["PlotGeomInfo_2"], "FacesList"
        )
        self.assertEqual(options["plot_ansys_fields_options"]["PlotGeomInfo_3"], "1")

    def test_renderer_qansysrenderer_default_setup(self):
        """Test that default_setup in QAnsysRenderer have not been accidentally changed."""
        default_setup = QAnsysRenderer.default_setup

        self.assertEqual(len(default_setup), 4)
        self.assertEqual(len(default_setup["drivenmodal"]), 8)
        self.assertEqual(len(default_setup["eigenmode"]), 9)
        self.assertEqual(len(default_setup["q3d"]), 12)
        self.assertEqual(default_setup["port_inductor_gap"], "10um")

        self.assertEqual(default_setup["drivenmodal"]["name"], "Setup")
        self.assertEqual(default_setup["drivenmodal"]["freq_ghz"], "5.0")
        self.assertEqual(default_setup["drivenmodal"]["max_delta_s"], "0.1")
        self.assertEqual(default_setup["drivenmodal"]["max_passes"], "10")
        self.assertEqual(default_setup["drivenmodal"]["min_passes"], "1")
        self.assertEqual(default_setup["drivenmodal"]["min_converged"], "1")
        self.assertEqual(default_setup["drivenmodal"]["pct_refinement"], "30")
        self.assertEqual(default_setup["drivenmodal"]["basis_order"], "1")

        self.assertEqual(default_setup["eigenmode"]["name"], "Setup")
        self.assertEqual(default_setup["eigenmode"]["min_freq_ghz"], "1")
        self.assertEqual(default_setup["eigenmode"]["n_modes"], "1")
        self.assertEqual(default_setup["eigenmode"]["max_delta_f"], "0.5")
        self.assertEqual(default_setup["eigenmode"]["max_passes"], "10")
        self.assertEqual(default_setup["eigenmode"]["min_passes"], "1")
        self.assertEqual(default_setup["eigenmode"]["min_converged"], "1")
        self.assertEqual(default_setup["eigenmode"]["pct_refinement"], "30")
        self.assertEqual(default_setup["eigenmode"]["basis_order"], "-1")

        self.assertEqual(default_setup["q3d"]["name"], "Setup")
        self.assertEqual(default_setup["q3d"]["freq_ghz"], "5.0")
        self.assertEqual(default_setup["q3d"]["save_fields"], "False")
        self.assertEqual(default_setup["q3d"]["enabled"], "True")
        self.assertEqual(default_setup["q3d"]["max_passes"], "15")
        self.assertEqual(default_setup["q3d"]["min_passes"], "2")
        self.assertEqual(default_setup["q3d"]["min_converged_passes"], "2")
        self.assertEqual(default_setup["q3d"]["percent_error"], "0.5")
        self.assertEqual(default_setup["q3d"]["percent_refinement"], "30")
        self.assertEqual(default_setup["q3d"]["auto_increase_solution_order"], "True")
        self.assertEqual(default_setup["q3d"]["solution_order"], "High")
        self.assertEqual(default_setup["q3d"]["solver_type"], "Iterative")

    def test_renderer_qelmer_renderer_default_setup(self):
        """Test that default_setup in QElmerRenderer have not been accidentally changed."""
        default_setup = QElmerRenderer.default_setup

        self.assertEqual(len(default_setup), 4)
        self.assertEqual(len(default_setup["capacitance"]), 12)
        self.assertEqual(len(default_setup["eigenmode"]), 0)
        self.assertEqual(len(default_setup["materials"]), 2)
        self.assertEqual(len(default_setup["constants"]), 2)

        self.assertEqual(default_setup["capacitance"]["Calculate_Electric_Field"], True)
        self.assertEqual(
            default_setup["capacitance"]["Calculate_Electric_Energy"], True
        )
        self.assertEqual(
            default_setup["capacitance"]["Calculate_Capacitance_Matrix"], True
        )
        self.assertEqual(
            default_setup["capacitance"]["Capacitance_Matrix_Filename"],
            "cap_matrix.txt",
        )
        self.assertEqual(
            default_setup["capacitance"]["Linear_System_Solver"], "Iterative"
        )
        self.assertEqual(
            default_setup["capacitance"]["Steady_State_Convergence_Tolerance"], 1e-05
        )
        self.assertEqual(
            default_setup["capacitance"]["Nonlinear_System_Convergence_Tolerance"],
            1e-07,
        )
        self.assertEqual(
            default_setup["capacitance"]["Nonlinear_System_Max_Iterations"], 20
        )
        self.assertEqual(
            default_setup["capacitance"]["Linear_System_Convergence_Tolerance"], 1e-10
        )
        self.assertEqual(
            default_setup["capacitance"]["Linear_System_Max_Iterations"], 500
        )
        self.assertEqual(
            default_setup["capacitance"]["Linear_System_Iterative_Method"], "BiCGStab"
        )
        self.assertEqual(default_setup["capacitance"]["BiCGstabl_polynomial_degree"], 2)

        self.assertEqual(default_setup["materials"], ["vacuum", "silicon"])

        self.assertEqual(
            default_setup["constants"]["Permittivity_of_Vacuum"], 8.8542e-12
        )
        self.assertEqual(default_setup["constants"]["Unit_Charge"], 1.602e-19)

    def test_renderer_qq3d_render_options(self):
        """Test that defaults in QQ3DRenderer were not accidentally changed."""
        design = designs.DesignPlanar()
        renderer = QQ3DRenderer(design, initiate=False)
        options = renderer.q3d_options

        self.assertEqual(renderer.name, "q3d")

        self.assertEqual(len(options), 2)
        self.assertEqual(options["material_type"], "pec")
        self.assertEqual(options["material_thickness"], "200nm")

    def test_renderer_hfss_render_options(self):
        """Test that defaults in QHFSSRender were not accidentally changed."""
        design = designs.DesignPlanar()
        renderer = QHFSSRenderer(design, initiate=False)
        options = renderer.hfss_options

        self.assertEqual(renderer.name, "hfss")
        self.assertEqual(len(options), 1)
        self.assertEqual(options["port_inductor_gap"], "10um")

    def test_renderer_gdsrenderer_options(self):
        """Test that default_options in QGDSRenderer were not accidentally
        changed."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)
        options = renderer.default_options

        self.assertEqual(len(options), 17)
        self.assertEqual(options["short_segments_to_not_fillet"], "True")
        self.assertEqual(options["check_short_segments_by_scaling_fillet"], "2.0")
        self.assertEqual(options["gds_unit"], "1")
        self.assertEqual(options["ground_plane"], "True")
        self.assertEqual(options["negative_mask"]["main"], [])
        self.assertEqual(options["corners"], "natural")
        self.assertEqual(options["tolerance"], "0.00001")
        self.assertEqual(options["precision"], "0.000000001")
        self.assertEqual(options["width_LineString"], "10um")
        self.assertIsNone(options["path_filename"])
        self.assertEqual(options["junction_pad_overlap"], "5um")
        self.assertEqual(options["max_points"], "199")
        self.assertEqual(options["bounding_box_scale_x"], "1.2")
        self.assertEqual(options["bounding_box_scale_y"], "1.2")

        self.assertEqual(options["fabricate"], "False")

        self.assertEqual(len(options["cheese"]), 9)
        self.assertEqual(len(options["no_cheese"]), 5)

        self.assertEqual(options["cheese"]["datatype"], "100")
        self.assertEqual(options["cheese"]["shape"], "0")
        self.assertEqual(options["cheese"]["cheese_0_x"], "25um")
        self.assertEqual(options["cheese"]["cheese_0_y"], "25um")
        self.assertEqual(options["cheese"]["cheese_1_radius"], "100um")
        self.assertEqual(options["cheese"]["delta_x"], "100um")
        self.assertEqual(options["cheese"]["delta_y"], "100um")
        self.assertEqual(options["cheese"]["edge_nocheese"], "200um")

        self.assertEqual(options["no_cheese"]["datatype"], "99")
        self.assertEqual(options["no_cheese"]["buffer"], "25um")
        self.assertEqual(options["no_cheese"]["cap_style"], "2")
        self.assertEqual(options["no_cheese"]["join_style"], "2")

        self.assertEqual(len(options["cheese"]["view_in_file"]), 1)
        self.assertEqual(len(options["cheese"]["view_in_file"]["main"]), 1)
        self.assertEqual(options["cheese"]["view_in_file"]["main"][1], True)

        self.assertEqual(len(options["no_cheese"]["view_in_file"]), 1)
        self.assertEqual(len(options["no_cheese"]["view_in_file"]["main"]), 1)
        self.assertEqual(options["no_cheese"]["view_in_file"]["main"][1], True)

    def test_renderer_qgmsh_renderer_options(self):
        """Test that default_options in QGmshRenderer were not accidentally
        changed."""
        design = designs.DesignPlanar()
        renderer = QGmshRenderer(design)
        options = renderer.default_options

        self.assertEqual(len(options), 6)
        self.assertIs(options["outer_face_groups"], False)
        self.assertIs(options["junction_lines"], False)
        self.assertEqual(len(options["mesh"]), 8)
        self.assertEqual(len(options["mesh"]["mesh_size_fields"]), 4)
        self.assertEqual(len(options["colors"]), 3)
        self.assertEqual(options["x_buffer_width_mm"], 0.2)
        self.assertEqual(options["y_buffer_width_mm"], 0.2)
        self.assertEqual(options["mesh"]["max_size"], "70um")
        self.assertEqual(options["mesh"]["min_size"], "5um")
        self.assertEqual(options["mesh"]["max_size_jj"], "5um")
        self.assertEqual(options["mesh"]["smoothing"], 10)
        self.assertEqual(options["mesh"]["nodes_per_2pi_curve"], 90)
        self.assertEqual(options["mesh"]["algorithm_3d"], 10)
        self.assertEqual(options["mesh"]["num_threads"], 8)
        self.assertEqual(
            options["mesh"]["mesh_size_fields"]["min_distance_from_edges"], "10um"
        )
        self.assertEqual(
            options["mesh"]["mesh_size_fields"]["max_distance_from_edges"], "130um"
        )
        self.assertEqual(options["mesh"]["mesh_size_fields"]["distance_delta"], "30um")
        self.assertEqual(options["mesh"]["mesh_size_fields"]["gradient_delta"], "3um")
        self.assertEqual(options["colors"]["metal"], (84, 140, 168, 255))
        self.assertEqual(options["colors"]["jj"], (84, 140, 168, 150))
        self.assertEqual(options["colors"]["dielectric"], (180, 180, 180, 255))

    def test_renderer_qelmer_renderer_options(self):
        """Test that default_options in QElmerRenderer were not accidentally
        changed."""
        design = designs.MultiPlanar()
        renderer = QElmerRenderer(design)
        options = renderer.default_options

        self.assertEqual(len(options), 6)
        self.assertEqual(options["simulation_type"], "steady_3D")
        self.assertEqual(options["simulation_dir"], "./simdata")
        self.assertEqual(options["mesh_file"], "out.msh")
        self.assertEqual(options["simulation_input_file"], "case.sif")
        self.assertEqual(options["postprocessing_file"], "case.msh")
        self.assertEqual(options["output_file"], "case.result")

    def test_renderer_ansys_renderer_get_clean_name(self):
        """Test get_clean_name in ansys_renderer.py"""
        self.assertEqual(ansys_renderer.get_clean_name("name12"), "name12")
        self.assertEqual(ansys_renderer.get_clean_name("12name12"), "name12")
        self.assertEqual(ansys_renderer.get_clean_name("name!"), "name")
        # Digits-only names keep their digits instead of becoming empty.
        self.assertEqual(ansys_renderer.get_clean_name("0"), "_0")
        self.assertEqual(ansys_renderer.get_clean_name("12"), "_12")
        self.assertEqual(ansys_renderer.get_clean_name("!"), "")

    def test_renderer_ansys_renderer_name_delim(self):
        """Test NAME_DELIM in QAnsysRenderer."""
        design = designs.DesignPlanar()
        renderer = QAnsysRenderer(design, initiate=False)
        self.assertEqual(renderer.NAME_DELIM, "_")

    def test_renderer_ansys_renderer_name(self):
        """Test name in QAnsysRenderer."""
        design = designs.DesignPlanar()
        renderer = QAnsysRenderer(design, initiate=False)
        self.assertEqual(renderer.name, "ansys")

    def test_renderer_renderer_base_name(self):
        """Test name in QRenderer."""
        renderer = QRenderer
        self.assertEqual(renderer.name, "base")

    def test_renderer_renderer_gui_base_name(self):
        """Test name in QRenderer."""
        renderer = QRendererGui
        self.assertEqual(renderer.name, "guibase")

    def test_renderer_qgmsh_renderer_name(self):
        """Test name in QGmshRenderer."""
        design = designs.DesignPlanar()
        renderer = QGmshRenderer(design, initiate=False)
        self.assertEqual(renderer.name, "gmsh")

    def test_renderer_qelmer_renderer_name(self):
        """Test name in QElmerRenderer."""
        design = designs.MultiPlanar()
        renderer = QElmerRenderer(design, initiate=False)
        self.assertEqual(renderer.name, "elmer")

    def test_renderer_gdsrenderer_inclusive_bound(self):
        """Test functionality of inclusive_bound in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        my_list = []
        my_list.append([1, 1, 2, 2])
        my_list.append([3, 3, 5, 5])
        my_list.append([2.2, 2.3, 4.4, 4.9])
        self.assertEqual(renderer._inclusive_bound(my_list), (1, 1, 5, 5))

    def test_renderer_scale_max_bounds(self):
        """Test functionality of scale_max_bounds in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        actual = renderer._scale_max_bounds("main", [(1, 1, 3, 3)])
        self.assertEqual(len(actual), 2)
        self.assertEqual(actual[0], (0.8, 0.8, 3.2, 3.2))
        self.assertEqual(actual[1], (1, 1, 3, 3))

    def test_renderer_get_chip_names(self):
        """Test functionality of get_chip_names in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        qgt = QGeometryTables(design)
        qgt.clear_all_tables()

        transmon_pocket_1 = TransmonPocket(design, "my_id")
        transmon_pocket_1.make()
        transmon_pocket_1.get_template_options(design)

        a_linestring = draw.LineString([[0, 0], [0, 1]])
        a_poly = draw.rectangle(2, 2, 0, 0)
        qgt.add_qgeometry("path", "my_id", {"n_sprial": a_linestring}, width=4000)
        qgt.add_qgeometry("poly", "my_id", {"n_spira_etch": a_poly}, subtract=True)

        result = renderer._get_chip_names()
        self.assertEqual(result, {"main": {}})

    def test_renderer_setup_renderers(self):
        """Test setup_renderers in setup_defauts.py."""
        actual = setup_default.setup_renderers()
        self.assertEqual(actual, {})

    def test_renderer_renderer_base_element_table_data(self):
        """Test element_table_data in QRenderer."""
        renderer = QRenderer
        etd = renderer.element_table_data

        self.assertEqual(len(etd), 0)

    def test_renderer_ansys_renderer_element_table_data(self):
        """Test element_table_data in QAnsysRenderer."""
        design = designs.DesignPlanar()
        renderer = QAnsysRenderer(design, initiate=False)
        etd = renderer.element_table_data

        self.assertEqual(len(etd), 2)
        self.assertEqual(len(etd["path"]), 1)
        self.assertEqual(len(etd["junction"]), 4)

        self.assertEqual(etd["path"]["wire_bonds"], False)
        self.assertEqual(etd["junction"]["inductance"], "10nH")
        self.assertEqual(etd["junction"]["capacitance"], 0)
        self.assertEqual(etd["junction"]["resistance"], 0)
        self.assertEqual(etd["junction"]["mesh_kw_jj"], 7e-06)

    def test_renderer_gdsrenderer_high_level(self):
        """Test that high level defaults were not accidentally changed in
        gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        self.assertEqual(renderer.name, "gds")
        element_table_data = renderer.element_table_data
        self.assertEqual(len(element_table_data), 1)
        self.assertEqual(len(element_table_data["junction"]), 1)
        self.assertEqual(
            element_table_data["junction"]["cell_name"], "my_other_junction"
        )

    def test_renderer_gdsrenderer_update_units(self):
        """Test update_units in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        renderer.options["gds_unit"] = 12345
        self.assertEqual(renderer.options["gds_unit"], 12345)

        renderer._update_units()
        self.assertEqual(renderer.options["gds_unit"], 0.001)

    def test_renderer_gdsrenderer_midpoint_xy(self):
        """Test midpoint_xy in gds_renderer.py."""
        actual = QGDSRenderer._midpoint_xy(10, 15, 20, 30)
        self.assertEqual(len(actual), 2)
        self.assertEqual(actual[0], 15.0)
        self.assertEqual(actual[1], 22.5)

    def test_renderer_gdsrenderer_check_qcomps(self):
        """Test check_qcomps in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        actual = []
        actual.append(renderer._check_qcomps([]))
        actual.append(renderer._check_qcomps(["Q1", "Q2", "Q3"]))
        actual.append(renderer._check_qcomps(["Q1", "Q2", "Q3", "Q1"]))

        expected = []
        expected.append(([], 0))
        expected.append((["Q2", "Q3", "Q1"], 1))
        expected.append((["Q2", "Q3", "Q1"], 1))

        for x in range(3):
            my_length = len(actual[x][0])
            self.assertEqual(my_length, len(expected[x][0]))
            self.assertEqual(actual[x][1], expected[x][1])

            for y, _ in enumerate(expected[x][0]):
                self.assertTrue(_ in actual[x][0])

    def test_renderer_mpl_interaction_disconnect(self):
        """Test disconnect in MplInteraction in mpl_interaction.py."""
        mpl = MplInteraction(_plt)
        mpl.disconnect()
        self.assertEqual(mpl.figure, None)

    def test_renderer_gds_check_cheese(self):
        """Test check_cheese in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        self.assertEqual(renderer._check_cheese("main", 0), 4)
        self.assertEqual(renderer._check_cheese("main", 1), 1)
        self.assertEqual(renderer._check_cheese("fake", 0), 3)

    def test_renderer_gds_check_no_cheese(self):
        """Test check_no_cheese in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        self.assertEqual(renderer._check_no_cheese("main", 0), 4)
        self.assertEqual(renderer._check_no_cheese("main", 1), 1)
        self.assertEqual(renderer._check_no_cheese("fake", 0), 3)

    def test_renderer_gds_check_either_cheese(self):
        """Test check_either_cheese in gds_renderer.py."""
        design = designs.DesignPlanar()
        renderer = QGDSRenderer(design)

        self.assertEqual(renderer._check_either_cheese("main", 0), 6)
        self.assertEqual(renderer._check_either_cheese("main", 1), 1)
        self.assertEqual(renderer._check_either_cheese("fake", 0), 5)

    def test_successful_get_convergence(self):
        """Test get_convergence returns the correct Boolean when converged"""

        convergence_txt = """Setup : Setup
        \nProblem Type : CG\n
        \n==================\n
        Number of Passes\n
        Completed : 15\n
        Maximum   : 20\n
        Minimum   : 2\n
        ==================\n
        Criterion : Delta %\n
        Target    : 0.1\n
        Current   : 0.042998\n
        ==================\n
        Pass|# Triangle| Delta %|\n
        1|       108|     N/A|\n
        2|       326|   1.739|\n
        3|       966|  1.3044|\n
        4|      2358|  1.2871|\n
        5|      3040|  1.0324|\n
        6|      4038| 0.53456|\n
        7|      5470| 0.50188|\n
        8|      7440| 0.28342|\n
        9|     10122| 0.33775|\n
        10|     13768| 0.10967|\n
        11|     18498| 0.11437|\n
        12|     25044| 0.13151|\n
        13|     33562| 0.13472|\n
        14|     44028| 0.07696|\n
        15|     57390|0.042998|\n\n"""
        design = designs.DesignPlanar()
        renderer = QQ3DRenderer(design, initiate=False)
        renderer._pinfo = MagicMock()
        renderer._pinfo.setup = MagicMock()
        renderer._pinfo.setup.get_convergence = MagicMock()
        renderer._pinfo.setup.get_convergence.return_value = (None, convergence_txt)
        self.assertTrue(renderer.get_convergence())

    def test_unsuccessful_get_convergence(self):
        """Test get_convergence returns the correct Boolean when not converged"""

        convergence_txt = """'Setup : Setup\n
            Problem Type : CG\n\n
            ==================\n
            Number of Passes\n
            Completed : 2\n
            Maximum   : 2\n
            Minimum   : 2\n
            ==================\n
            Criterion : Delta %\n
            Target    : 0.1\n
            Current   : 1.739\n
            ==================\n
            Pass|# Triangle|Delta %|\n
            1|       108|    N/A|\n
            2|       326|  1.739|\n\n"""
        design = designs.DesignPlanar()
        renderer = QQ3DRenderer(design, initiate=False)
        renderer._pinfo = MagicMock()
        renderer._pinfo.setup = MagicMock()
        renderer._pinfo.setup.get_convergence = MagicMock()
        renderer._pinfo.setup.get_convergence.return_value = (None, convergence_txt)
        self.assertFalse(renderer.get_convergence())

    def test_save_screenshot_survives_ansys_com_error(self):
        """Issues #1046 / #1130 -- QAnsysRenderer.save_screenshot() must not
        propagate an Ansys COM RPC failure. Before this fix, only
        AttributeError was caught; any other exception from pyEPR's
        ``ExportModelImageToFile`` (e.g. a native ``com_error``) crashed
        the caller's script/kernel with a cryptic traceback instead of a
        clear, attributable message."""
        design = designs.DesignPlanar()
        renderer = QAnsysRenderer(design, initiate=False)
        renderer._pinfo = MagicMock()
        renderer._pinfo.design.save_screenshot = MagicMock(
            side_effect=RuntimeError(
                "(-2147023170, 'The remote procedure call failed.', None, None)"
            )
        )
        # ``modeler`` is a read-only property derived from ``pinfo.design.modeler``;
        # since ``_pinfo`` is already a MagicMock, ``self.modeler._modeler.ShowWindow()``
        # resolves automatically without needing an explicit assignment.

        try:
            result = renderer.save_screenshot()
        except Exception as e:  # noqa: BLE001 -- this is exactly what must NOT happen
            self.fail(
                "save_screenshot() propagated the Ansys COM error instead "
                f"of catching it: {e!r}"
            )
        self.assertIsNone(
            result, "save_screenshot() should return None after a caught COM failure"
        )

    def test_save_screenshot_still_handles_old_pyepr_attributeerror(self):
        """Regression guard: the pre-existing AttributeError branch (old
        pyEPR versions missing save_screenshot) must still work after
        adding the broader Exception handler alongside it."""
        design = designs.DesignPlanar()
        renderer = QAnsysRenderer(design, initiate=False)
        renderer._pinfo = MagicMock()
        renderer._pinfo.design.save_screenshot = MagicMock(
            side_effect=AttributeError("no save_screenshot on this pyEPR version")
        )

        try:
            result = renderer.save_screenshot()
        except Exception as e:  # noqa: BLE001
            self.fail(f"save_screenshot() should catch AttributeError too: {e!r}")
        self.assertIsNone(result)

    def test_plot_convergence_main_survives_pyepr_distributedanalysis_bug(self):
        """Issue #1127 -- QQ3DRenderer.plot_convergence_main() must not
        propagate the TypeError that pyEPR's ``DistributedAnalysis``
        construction can raise from its own internal variation-key
        handling (``core_distributed_analysis.py`` indexing
        ``self._list_variations`` with a ``ureg()``-parsed Quantity
        instead of a plain index). This is a pyEPR-internal bug Metal's
        call site cannot work around, but it must degrade gracefully
        instead of crashing with a confusing traceback."""
        design = designs.DesignPlanar()
        renderer = QQ3DRenderer(design, initiate=False)
        renderer._pinfo = MagicMock()

        with patch(
            "qiskit_metal.renderers.renderer_ansys.q3d_renderer.epr.DistributedAnalysis",
            side_effect=TypeError(
                "tuple indices must be integers or slices, not Quantity"
            ),
        ):
            try:
                result = renderer.plot_convergence_main(RES=MagicMock())
            except Exception as e:  # noqa: BLE001
                self.fail(
                    "plot_convergence_main() propagated pyEPR's "
                    f"DistributedAnalysis TypeError instead of catching it: {e!r}"
                )
        self.assertIsNone(result)

    def test_pyaedt_renderers_use_no_removed_pyaedt_keywords(self):
        """The pyaedt renderers must not pass keyword names that pyaedt 1.x
        removed. pyaedt 0.2x still accepted these old names as deprecated
        aliases, so they worked under the <0.24 pin but raise TypeError on
        pyaedt 1.x (Python 3.14): ``create_polyline(matname=...)`` stopped
        ``render_design()`` before any geometry was drawn. Each replacement
        is the parameter name in both pyaedt 0.21 and 1.x. Reads the source,
        so neither pyaedt nor AEDT is needed."""
        import ast
        import pathlib

        import qiskit_metal.renderers.renderer_ansys_pyaedt as pkg

        # Old pyaedt 0.2x keyword names. Some are generic (sheet_name,
        # axisdir, Lvalue), so this flags them on any call in the package,
        # not only pyaedt calls; rename a local helper's parameter if it trips.
        removed = {
            "matname",
            "bBothSides",
            "keepOriginals",
            "setupname",
            "freqstart",
            "freqstop",
            "sweepname",
            "sheet_name",
            "sourcename",
            "axisdir",
            "Lvalue",
            "Cvalue",
            "high_frquency",
        }
        found = []
        for path in sorted(pathlib.Path(pkg.__file__).parent.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if kw.arg in removed:
                            found.append(f"{path.name}:{node.lineno} {kw.arg}=")
        self.assertEqual(found, [], "keywords removed in pyaedt 1.x")

    def test_pyaedt_hfss_valid_input_arguments_accepts_omitted_lists(self):
        """QHFSSPyaedt.valid_input_arguments must accept None or empty
        port_list / jj_to_port. Commit cc3165fb8 turned the assignments
        ``x_is_valid == True`` in those branches into bare expressions, so
        the flags stayed None and ``not None`` rejected every call that
        omitted them: render_design() then drew nothing. Called on a stub,
        so neither pyaedt nor AEDT is needed."""
        from types import SimpleNamespace

        from qiskit_metal.renderers.renderer_ansys_pyaedt.hfss_renderer_aedt import (
            QHFSSPyaedt,
        )

        def stub(names_valid=True):
            # Flags start as None, as after reset_hfss_arguments().
            return SimpleNamespace(
                open_pins_is_valid=None,
                port_list_is_valid=None,
                jj_to_port_is_valid=None,
                ignored_jjs_is_valid=None,
                logger=MagicMock(),
                confirm_open_pins_are_valid_names=lambda *a: names_valid,
                confirm_port_list_have_valid_request=lambda *a: names_valid,
                confirm_jj_to_port_has_valid_request=lambda *a: names_valid,
                confirm_ignored_jjs_has_valid_request=lambda *a: names_valid,
            )

        validate = QHFSSPyaedt.valid_input_arguments
        self.assertTrue(validate(stub(), None, None, None, None))
        self.assertTrue(validate(stub(), [], [], [], []))
        self.assertTrue(validate(stub(), [("Q1", "a")], None, None, None))
        self.assertTrue(validate(stub(), None, [("Q1", "a", 50)], None, None))
        self.assertFalse(validate(stub(False), None, [("Q1", "a", 50)], None, None))
        self.assertFalse(validate(stub(False), None, None, [("Q1", "jj", 50)], None))

    def test_hfss_render_design_ports_without_open_pins(self):
        """QHFSSRenderer.render_design(port_list=...) with open_pins=None
        (ScatteringImpedanceSim.run_sim without open_terminations) raised
        TypeError on ``None + list``; the port pins alone get endcaps."""
        from unittest.mock import DEFAULT

        design = designs.DesignPlanar()
        renderer = QHFSSRenderer(design, initiate=False)
        steps = dict.fromkeys(
            [
                "render_tables",
                "add_endcaps",
                "render_chips",
                "subtract_from_ground",
                "create_ports",
                "add_mesh",
                "metallize",
            ],
            DEFAULT,
        )
        with (
            patch.object(renderer, "get_unique_component_ids", return_value=([], 1)),
            patch.multiple(renderer, **steps) as mocks,
        ):
            renderer.render_design(port_list=[("Q1", "a", 50)])
        mocks["add_endcaps"].assert_called_once_with([("Q1", "a")])

    def test_pyaedt_q3d_render_design_without_open_pins(self):
        """QQ3DPyaedt.render_design() with the default open_pins=None raised
        TypeError while validating the pin names. Built without __init__, so
        neither pyaedt nor AEDT is needed."""
        from qiskit_metal.renderers.renderer_ansys_pyaedt.pyaedt_base import QPyaedt

        renderer = object.__new__(QQ3DPyaedt)
        renderer._design = MagicMock()
        renderer.case = 1
        renderer.activate_user_project_design = MagicMock()
        renderer.aedt_render_by_layer_then_tables = MagicMock()
        with patch.object(QPyaedt, "render_design"):
            renderer.render_design()
        renderer.aedt_render_by_layer_then_tables.assert_called_once_with(
            open_pins=None
        )

    def test_pyaedt_q3d_capacitance_all_passes_reads_solution_data(self):
        """QQ3DPyaedt.get_capacitance_all_passes() called .iloc on
        SolutionData.full_matrix_mag_phase[0], which pyaedt returns as
        {expression: ndarray} (0.21 and 1.x alike), so it raised
        AttributeError. Uses pyaedt's own SolutionData on a fake AEDT data
        object, so AEDT is not needed."""
        try:
            from ansys.aedt.core.visualization.post.solution_data import (
                SolutionData,
            )
        except ImportError:
            self.skipTest("pyaedt is not installed")
        from qiskit_metal.renderers.renderer_ansys_pyaedt import q3d_renderer_aedt

        passes = [1.0, 2.0, 3.0]
        caps = {  # expression -> magnitude per pass, in fF
            "C(a,a)": [100.0, 101.0, 102.0],
            "C(a,b)": [-5.0, -5.5, -6.0],
            "C(b,a)": [-5.0, -5.5, -6.0],
            "C(b,b)": [90.0, 91.0, 92.0],
        }

        class FakeAedtData:
            """The calls SolutionData makes on AEDT's solution-data object,
            for one frequency (5 GHz) and three adaptive passes."""

            def GetDataExpressions(self):
                return list(caps)

            def GetSweepNames(self):
                return ["Freq", "Pass"]

            def GetDesignVariableNames(self):
                return []

            def GetSweepValues(self, name, _si):
                return passes if name == "Pass" else [5.0] * len(passes)

            def GetSweepUnits(self, name):
                return "GHz" if name == "Freq" else ""

            def GetRealDataValues(self, expression, _si):
                return caps[expression]

            def IsDataComplex(self, expression):
                return False

            def GetDataUnits(self, expression):
                return "fF"

        renderer = object.__new__(QQ3DPyaedt)
        renderer._design = MagicMock()
        renderer.current_app = MagicMock()
        renderer.current_app.matrices[0].get_sources_for_plot.return_value = list(caps)
        renderer.current_app.post.get_solution_data.return_value = SolutionData(
            [FakeAedtData()]
        )
        with patch.object(q3d_renderer_aedt, "settings", MagicMock()):
            result = renderer.get_capacitance_all_passes("Setup1")

        self.assertEqual(list(result), [5.0])
        freq, *matrices = result[5.0]
        self.assertEqual(freq, 5.0)
        self.assertEqual(len(matrices), 3)
        self.assertEqual(list(matrices[0].index), ["a", "b"])
        self.assertEqual(matrices[0].loc["a", "a"], 100.0)
        self.assertEqual(matrices[1].loc["a", "b"], 5.5)  # magnitude of -5.5
        self.assertEqual(matrices[2].loc["b", "b"], 92.0)

    def test_pyaedt_q3d_analyze_setup_returns_result(self):
        """QQ3DPyaedt.analyze_setup() dropped pyaedt's result and returned
        None; like the HFSS renderers it now returns it, and False when the
        nets can't be identified."""
        renderer = object.__new__(QQ3DPyaedt)
        renderer._design = MagicMock()
        renderer.activate_user_project_design = MagicMock()
        renderer.current_app = MagicMock(setup_names=["Setup"])
        renderer.current_app.analyze_setup.return_value = True
        self.assertIs(renderer.analyze_setup("Setup"), True)
        renderer.current_app.auto_identify_nets.return_value = False
        self.assertIs(renderer.analyze_setup("Setup"), False)

    def test_pyaedt_eigenmode_analyze_setup_adds_missing_setup(self):
        """QHFSSEigenmodePyaedt.analyze_setup() added a missing setup with
        add_hfss_dm_setup, which only the driven-modal class has
        (AttributeError); it now adds an eigenmode setup."""
        renderer = object.__new__(QHFSSEigenmodePyaedt)
        renderer._design = MagicMock()
        renderer.activate_user_project_design = MagicMock()
        renderer.current_app = MagicMock(setup_names=[])
        renderer.add_hfss_em_setup = MagicMock()
        renderer.analyze_setup("Setup")
        renderer.add_hfss_em_setup.assert_called_once_with("Setup")
        renderer.current_app.analyze_setup.assert_called_once_with("Setup")

    def test_q3d_capacitance_all_passes_units_are_farads(self):
        """get_capacitance_all_passes converts every pass to farads; the units
        it returns must say so (it used to return the matrix's own "fF")."""
        import pandas as pd

        design = designs.DesignPlanar()
        renderer = QQ3DRenderer(design, initiate=False)
        cmat = pd.DataFrame([[2.0, -1.0], [-1.0, 3.0]])
        with patch.object(
            renderer,
            "get_capacitance_matrix",
            side_effect=[(cmat, "fF"), pd.errors.EmptyDataError()],
        ):
            passes, units = renderer.get_capacitance_all_passes()
        self.assertEqual(units, "farad")
        self.assertAlmostEqual(passes[1][0, 0], 2.0e-15)

    def test_hfss_ports_drawn_on_their_chip(self):
        """create_ports drew the port sheet and its voltage line at z = 0; on a
        chip whose center_z is not 0 (flip-chip) they missed the metal. They
        now sit at the chip's z, like the component's endcaps."""
        from qiskit_metal.qlibrary.terminations.open_to_ground import OpenToGround

        design = designs.DesignPlanar()
        design.chips.main.size.center_z = "0.1mm"
        OpenToGround(design, "open1", options=dict(pos_x="1mm", orientation="0"))
        design.rebuild()
        renderer = QHFSSRenderer(design, initiate=False)
        renderer._pinfo = MagicMock()
        renderer._pinfo.design.solution_type = "DrivenModal"
        renderer.create_ports([("open1", "open", 50)])

        modeler = renderer._pinfo.design.modeler
        corner = modeler.draw_rect_corner.call_args.args[0]
        line = modeler.draw_polyline.call_args.args[0]
        self.assertAlmostEqual(corner[2], 1e-4)  # 0.1 mm, in meters
        self.assertAlmostEqual(line[0][2], 1e-4)
        self.assertAlmostEqual(line[1][2], 1e-4)

    def test_pyaedt_autosave_restored_as_found(self):
        """Autosave is an AEDT user setting that persists. The renderer read a
        misspelled option (begin_enable_autosave), so it never turned autosave
        off, and on close it turned autosave on even for users who had it off.
        It now records the setting, turns it off, and restores it on close."""
        from qiskit_metal import Dict
        from qiskit_metal.renderers.renderer_ansys_pyaedt import pyaedt_base

        def run(autosave_on, begin_disable=True):
            renderer = object.__new__(pyaedt_base.QPyaedt)
            renderer._options = Dict(
                begin_disable_autosave=begin_disable, close_enable_autosave=True
            )
            desktop = MagicMock()
            desktop.odesktop.GetAutoSaveEnabled.return_value = int(autosave_on)
            with patch.object(pyaedt_base, "Desktop", return_value=desktop):
                renderer._initiate_renderer()
                renderer._close_renderer()
            return desktop

        desktop = run(autosave_on=True)
        desktop.disable_autosave.assert_called_once()
        desktop.enable_autosave.assert_called_once()

        desktop = run(autosave_on=False)
        desktop.disable_autosave.assert_called_once()
        desktop.enable_autosave.assert_not_called()

        desktop = run(autosave_on=False, begin_disable=False)
        desktop.disable_autosave.assert_not_called()
        desktop.enable_autosave.assert_not_called()

    def test_setup_functions_keep_explicit_false_and_zero(self):
        """The setup functions filled defaults with ``if not x``, so an explicit
        False or 0 became the default: LumpedElementsSim could not turn off
        auto_increase_solution_order or enabled, nor pass basis_order=0. Only
        None now means "use the default"."""
        from qiskit_metal import Dict

        design = designs.DesignPlanar()

        q3d = QQ3DRenderer(design, initiate=False)
        q3d._pinfo = MagicMock()
        q3d.add_q3d_setup(auto_increase_solution_order=False, enabled=False)
        kwargs = q3d._pinfo.design.create_q3d_setup.call_args.kwargs
        self.assertIs(kwargs["auto_increase_solution_order"], False)
        self.assertIs(kwargs["enabled"], False)
        self.assertEqual(kwargs["max_passes"], 15)  # None -> default

        hfss = QHFSSRenderer(design, initiate=False)
        hfss._pinfo = MagicMock()
        hfss.add_eigenmode_setup(basis_order=0)
        kwargs = hfss._pinfo.design.create_em_setup.call_args.kwargs
        self.assertEqual(kwargs["basis_order"], 0)
        self.assertEqual(kwargs["n_modes"], 1)

        aedt_q3d = object.__new__(QQ3DPyaedt)
        aedt_q3d._design = MagicMock()
        aedt_q3d.activate_user_project_design = MagicMock()
        aedt_q3d.current_app = MagicMock()
        aedt_q3d.default_setup = Dict(
            name="Setup",
            AdaptiveFreq=5.0,
            SaveFields=False,
            Enabled=True,
            MaxPass=15,
            MinPass=2,
            MinConvPass=2,
            PerError=0.5,
            PerRefine=30,
            AutoIncreaseSolutionOrder=True,
            SolutionOrder="High",
            Solver_Type="Iterative",
        )
        aedt_q3d.parse_value = lambda v: v
        aedt_q3d.add_q3d_setup(Enabled=False, AutoIncreaseSolutionOrder=False)
        props = aedt_q3d.current_app.create_setup.return_value.props
        set_on_props = [c.args for c in props.__setitem__.call_args_list]
        set_on_cap = [
            c.args for c in props.__getitem__.return_value.__setitem__.call_args_list
        ]
        self.assertIn(("Enabled", False), set_on_props)
        self.assertIn(("AutoIncreaseSolutionOrder", False), set_on_cap)
        self.assertIn(("MaxPass", 15), set_on_cap)  # None -> default

    def test_pyaedt_hfss_default_setup_is_a_dict(self):
        """A trailing comma made QHFSSPyaedt.default_setup a 1-tuple."""
        from qiskit_metal.renderers.renderer_ansys_pyaedt.hfss_renderer_aedt import (
            QHFSSPyaedt,
        )

        self.assertIn("eigenmode", QHFSSPyaedt.default_setup)
        self.assertIn("drivenmodal", QHFSSPyaedt.default_setup)


if __name__ == "__main__":
    unittest.main(verbosity=2)
