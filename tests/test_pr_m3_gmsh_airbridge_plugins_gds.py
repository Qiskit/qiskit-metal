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
"""Unit and integration tests for PR-M3:
- QGmshRenderer curved order-2 meshes, unit-aware export, topology checks, auto layers
- 3D vertical galvanic airbridge / via connectivity in toolbox_metal/nets.py
- Entry-point plugin discovery (toolbox_metal/plugins.py + QDesign._start_renderers)
- Per-element GDSII datatype preservation (#982) without mutating ELEMENT_COLUMNS
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from qiskit_metal import config, designs, draw
from qiskit_metal.qgeometries.qgeometries_handler import ELEMENT_COLUMNS
from qiskit_metal.qlibrary.core import QComponent
from qiskit_metal.qlibrary.qubits.transmon_pocket import TransmonPocket
from qiskit_metal.qlibrary.qubits.transmon_pocket_6 import TransmonPocket6
from qiskit_metal.renderers.renderer_base import QRenderer
from qiskit_metal.toolbox_metal.nets import nets_for_design
from qiskit_metal.toolbox_metal.plugins import (
    discover_qlibrary_plugins,
    discover_renderer_plugins,
    get_registered_qlibrary_roots,
    load_qlibrary_plugins,
    parse_entry_point_target,
    register_qlibrary_plugin_root,
    unregister_qlibrary_plugin_root,
)

_HAS_GMSH = importlib.util.find_spec("gmsh") is not None
_HAS_GDSTK = importlib.util.find_spec("gdstk") is not None


class _AirbridgeTestComponent(QComponent):
    """Minimal multi-layer component testing 3D vertical via/airbridge bridging."""

    default_options = dict(bridge=True)

    def make(self):
        pad_l = draw.rectangle(0.2, 0.2, -0.5, 0.0)
        pad_r = draw.rectangle(0.2, 0.2, +0.5, 0.0)
        self.add_qgeometry("poly", {"pad_l": pad_l, "pad_r": pad_r}, layer=1)
        if self.options.bridge:
            via_l = draw.rectangle(0.1, 0.1, -0.5, 0.0)
            via_r = draw.rectangle(0.1, 0.1, +0.5, 0.0)
            strap = draw.rectangle(1.15, 0.08, 0.0, 0.0)
            self.add_qgeometry("poly", {"via_l": via_l, "via_r": via_r}, layer=2)
            self.add_qgeometry("poly", {"strap": strap}, layer=4)


class _DummyPluginRenderer(QRenderer):
    """External plugin renderer test double with empty table extension."""

    name = "dummy_ext"
    element_table_data = {}

    def _initiate_renderer(self):
        return True

    def _close_renderer(self):
        return True

    def render_design(self, selection=None, open_pins=None, **kwargs):
        return None


@unittest.skipUnless(_HAS_GMSH, "gmsh not installed (optional [mesh] extra)")
class TestGmshCurvedUnitsAndLayers(unittest.TestCase):
    def _small_design(self):
        design = designs.MultiPlanar({}, overwrite_enabled=True)
        design.chips.main.size.size_x = "2.2mm"
        design.chips.main.size.size_y = "2.2mm"
        TransmonPocket6(
            design,
            "Q1",
            options=dict(connection_pads=dict(readout=dict(loc_W=0, loc_H=-1))),
        )
        design.rebuild()
        return design

    def test_order2_curved_mesh_and_topology_verification(self):
        from qiskit_metal.renderers.renderer_gmsh.gmsh_renderer import QGmshRenderer

        design = self._small_design()
        gmsh_r = QGmshRenderer(design)
        try:
            gmsh_r.options.mesh.max_size = "350um"
            gmsh_r.options.mesh.min_size = "80um"
            gmsh_r.options.mesh.element_order = 2
            gmsh_r.options.mesh.high_order_optimize = 1
            gmsh_r.render_design(open_pins=[("Q1", "readout")], mesh_geoms=True)
            report = gmsh_r.verify_mesh_topology(strict=True)
            self.assertTrue(report["valid"])
            self.assertIn(2, report["element_orders"])
            self.assertEqual(report["inverted_tets"], 0)
            self.assertGreater(report["num_tets"], 0)
            self.assertGreater(report["min_det_jac"], 0.0)
        finally:
            gmsh_r.close()

    def test_export_mesh_with_unit_and_return_unit(self):
        import gmsh
        from qiskit_metal.renderers.renderer_gmsh.gmsh_renderer import QGmshRenderer

        design = self._small_design()
        gmsh_r = QGmshRenderer(design)
        try:
            gmsh_r.options.mesh.max_size = "450um"
            gmsh_r.options.mesh.min_size = "120um"
            gmsh_r.render_design(open_pins=[("Q1", "readout")], mesh_geoms=True)
            with tempfile.TemporaryDirectory() as tmpdir:
                m_path = str(Path(tmpdir) / "mesh_m.msh")
                mm_path = str(Path(tmpdir) / "mesh_mm.msh")

                info_m = gmsh_r.export_mesh_with_unit(m_path, unit="m")
                info_mm = gmsh_r.export_mesh(
                    mm_path, scaling_factor=1.0, return_unit=True
                )
                self.assertEqual(info_m["unit"], "m")
                self.assertAlmostEqual(info_m["scaling_factor"], 1e-3, places=12)
                self.assertEqual(info_mm["unit"], "mm")
                self.assertAlmostEqual(info_mm["scaling_factor"], 1.0, places=12)
                self.assertAlmostEqual(
                    gmsh.option.getNumber("Mesh.ScalingFactor"), 1.0, places=12
                )

                gmsh.open(m_path)
                _, coords_m, _ = gmsh.model.mesh.getNodes()
                span_m = float(np.ptp(coords_m.reshape(-1, 3)[:, 0]))

                gmsh.open(mm_path)
                _, coords_mm, _ = gmsh.model.mesh.getNodes()
                span_mm = float(np.ptp(coords_mm.reshape(-1, 3)[:, 0]))
                self.assertAlmostEqual(span_m * 1000.0, span_mm, places=6)
        finally:
            gmsh_r.close()

    def test_layer_types_from_design_and_auto(self):
        from qiskit_metal.renderers.renderer_gmsh.gmsh_renderer import QGmshRenderer

        design = self._small_design()
        extra_rows = pd.DataFrame(
            [
                {
                    "chip_name": "main",
                    "layer": 2,
                    "datatype": 0,
                    "material": "niobium",
                    "thickness": "1um",
                    "z_coord": "2um",
                    "fill": "true",
                },
                {
                    "chip_name": "main",
                    "layer": 4,
                    "datatype": 0,
                    "material": "sapphire",
                    "thickness": "300um",
                    "z_coord": "-300um",
                    "fill": "true",
                },
            ]
        )
        design.ls.ls_df = pd.concat([design.ls.ls_df, extra_rows], ignore_index=True)

        inferred = QGmshRenderer.layer_types_from_design(design)
        self.assertIn(1, inferred["metal"])
        self.assertIn(2, inferred["metal"])
        self.assertIn(3, inferred["dielectric"])
        self.assertIn(4, inferred["dielectric"])

        gmsh_r = QGmshRenderer(design, layer_types="auto")
        try:
            self.assertEqual(gmsh_r.layer_types, inferred)
        finally:
            gmsh_r.close()


class TestVerticalAirbridgeGalvanicNets(unittest.TestCase):
    def _configure_layers(self, design, *, via_z: str, via_thick: str):
        base = design.ls.ls_df.copy()
        extra = pd.DataFrame(
            [
                {
                    "chip_name": "main",
                    "layer": 2,
                    "datatype": 0,
                    "material": "pec",
                    "thickness": via_thick,
                    "z_coord": via_z,
                    "fill": "false",
                },
                {
                    "chip_name": "main",
                    "layer": 4,
                    "datatype": 0,
                    "material": "pec",
                    "thickness": "2um",
                    "z_coord": "10um",
                    "fill": "false",
                },
            ]
        )
        design.ls.ls_df = pd.concat([base, extra], ignore_index=True)

    def test_overlapping_3d_via_bridges_pads_across_layers(self):
        design = designs.MultiPlanar({}, overwrite_enabled=True)
        # Layer 1 is [0, 2um], layer 4 is [10um, 12um], via layer 2 spans [1um, 11um]
        # (overlaps both without having equal z boundaries z_i + thick_i == z_j)
        self._configure_layers(design, via_z="1um", via_thick="10um")
        _AirbridgeTestComponent(design, "AB1", options=dict(bridge=True))
        design.rebuild()

        nets = nets_for_design(design, metal_layers=(1, 2, 4))
        elmer = nets.as_elmer_dict()
        merged = [
            names
            for key, names in elmer.items()
            if key != "gnd" and "AB1_pad_l" in names
        ]
        self.assertEqual(len(merged), 1)
        self.assertEqual(
            set(merged[0]),
            {"AB1_pad_l", "AB1_pad_r", "AB1_via_l", "AB1_via_r", "AB1_strap"},
        )

    def test_negative_thickness_and_disjoint_layers(self):
        design = designs.MultiPlanar({}, overwrite_enabled=True)
        # Negative thickness reaching z=0 from above ([10um + (-10um) = 0..10um])
        self._configure_layers(design, via_z="10um", via_thick="-10um")
        _AirbridgeTestComponent(design, "AB_neg", options=dict(bridge=True))
        design.rebuild()
        nets = nets_for_design(design, metal_layers=(1, 2, 4))
        merged = [
            names
            for key, names in nets.as_elmer_dict().items()
            if key != "gnd" and "AB_neg_pad_l" in names
        ]
        self.assertEqual(len(merged), 1)
        self.assertEqual(
            set(merged[0]),
            {
                "AB_neg_pad_l",
                "AB_neg_pad_r",
                "AB_neg_via_l",
                "AB_neg_via_r",
                "AB_neg_strap",
            },
        )

        # Without airbridge/via, the two layer-1 pads remain disconnected even across (1, 2, 4)
        design2 = designs.MultiPlanar({}, overwrite_enabled=True)
        self._configure_layers(design2, via_z="1um", via_thick="10um")
        _AirbridgeTestComponent(design2, "AB_sep", options=dict(bridge=False))
        design2.rebuild()
        nets2 = nets_for_design(design2, metal_layers=(1, 2, 4))
        for key, names in nets2.as_elmer_dict().items():
            if key != "gnd" and "AB_sep_pad_l" in names:
                self.assertNotIn("AB_sep_pad_r", names)


class TestPluginDiscoveryAndIsolation(unittest.TestCase):
    def test_parse_and_qlibrary_registry(self):
        self.assertEqual(
            parse_entry_point_target("pkg.sub:MyRenderer [gpu]"),
            ("pkg.sub", "MyRenderer"),
        )
        with self.assertRaises(ValueError):
            parse_entry_point_target("missing_colon")

        marker = object()
        register_qlibrary_plugin_root("_test_pack", marker)
        try:
            self.assertIn("_test_pack", get_registered_qlibrary_roots())
            self.assertIs(discover_qlibrary_plugins()["_test_pack"], marker)
            self.assertIs(load_qlibrary_plugins()["_test_pack"], marker)
        finally:
            unregister_qlibrary_plugin_root("_test_pack")
        self.assertNotIn("_test_pack", get_registered_qlibrary_roots())

    def test_design_discovers_entry_point_renderer_fault_tolerantly(self):
        mod_name = "_tmp_dummy_plugin_renderer_mod"
        dummy_mod = types.ModuleType(mod_name)
        dummy_mod.DummyExtRenderer = _DummyPluginRenderer
        dummy_mod.__spec__ = importlib.util.spec_from_loader(mod_name, loader=None)
        sys.modules[mod_name] = dummy_mod

        class _EP:
            def __init__(self, name, value):
                self.name = name
                self.value = value

            def load(self):
                raise AssertionError("discovery should stay lazy before instantiation")

        fake_eps = [
            _EP("dummy_ext", f"{mod_name}:DummyExtRenderer"),
            _EP("broken_missing_pkg", "nonexistent_plugin_pkg_12345.sub:Broken"),
            _EP("broken_malformed", "bad_entry_point_no_colon"),
        ]
        n_cfg_before = len(config.renderers_to_load)
        try:
            with patch(
                "qiskit_metal.toolbox_metal.plugins._iter_entry_points",
                side_effect=lambda group: (
                    fake_eps if group == "qiskit_metal.renderers" else []
                ),
            ):
                eps = discover_renderer_plugins()
                self.assertIn("dummy_ext", eps)
                self.assertNotIn("broken_malformed", eps)
                design = designs.DesignPlanar({}, overwrite_enabled=True)
                self.assertIn("dummy_ext", design.renderers)
                self.assertIsInstance(design.renderers.dummy_ext, _DummyPluginRenderer)
                self.assertEqual(len(config.renderers_to_load), n_cfg_before)
                self.assertNotIn("dummy_ext", config.renderers_to_load)
        finally:
            sys.modules.pop(mod_name, None)


class _CustomDatatypeComponent(QComponent):
    """Test component passing per-element GDS datatype overrides (#982)."""

    def make(self):
        self.add_qgeometry(
            "poly",
            {"dt_pad": draw.rectangle(0.15, 0.10, 0.9, 0.0)},
            layer=1,
            datatype=42,
        )
        self.add_qgeometry(
            "path",
            {"dt_trace": draw.LineString([[0.0, 0.7], [0.5, 0.7]])},
            layer=1,
            width=0.02,
            gds_datatype=55,
        )


@unittest.skipUnless(_HAS_GDSTK, "gdstk not installed")
class TestPerElementGDSDatatype(unittest.TestCase):
    def test_custom_datatype_preserved_and_schema_intact(self):
        import gdstk

        base_cols_before = len(ELEMENT_COLUMNS["base"])
        design = designs.DesignPlanar({}, overwrite_enabled=True)
        TransmonPocket(design, "Q1")
        _CustomDatatypeComponent(design, "CDT1")

        # Schema guard untouched
        self.assertEqual(len(ELEMENT_COLUMNS["base"]), base_cols_before)

        for bad in (-1, True, 1.5, 70000):
            with self.assertRaises(ValueError):
                design.qgeometry.add_qgeometry(
                    "poly", "bad_dt", {"p": draw.rectangle(0.1, 0.1)}, datatype=bad
                )

        gds = design.renderers.gds
        gds.options["path_filename"] = str(
            Path(__file__).parent.parent
            / "docs"
            / "tut"
            / "resources"
            / "Fake_Junctions.GDS"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            out_gds = str(Path(tmpdir) / "custom_datatypes.gds")
            gds.export_to_gds(out_gds)
            lib = gdstk.read_gds(out_gds)
            all_dts = set()
            for cell in lib.cells:
                for p in cell.polygons:
                    all_dts.add((int(p.layer), int(p.datatype)))
            self.assertIn((1, 42), all_dts)
            self.assertIn((1, 55), all_dts)
            self.assertIn((1, 10), all_dts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
