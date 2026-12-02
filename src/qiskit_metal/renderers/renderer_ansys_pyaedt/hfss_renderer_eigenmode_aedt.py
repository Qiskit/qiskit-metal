from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Tuple, Union

import numpy as np
import pandas as pd

# pyEPR is an opt-in dep; the friendly error propagates via
# QAnsysRenderer.__init__ (inherited through QHFSSPyaedt). Module-level
# try/except keeps this file importable on the lite install.
try:
    import pyEPR as epr
except ImportError:  # pragma: no cover — exercised on lite installs
    epr = None

from qiskit_metal import Dict
from qiskit_metal.analyses.simulation.capabilities import Capabilities
from qiskit_metal.renderers.renderer_ansys_pyaedt.hfss_renderer_aedt import QHFSSPyaedt

if TYPE_CHECKING:
    from qiskit_metal.analyses.simulation.problem import (
        EigenmodeStudy,
        SimulationProblem,
    )


class QHFSSEigenmodePyaedt(QHFSSPyaedt):
    """Subclass of pyaedt HFSS renderer for eigenmode simulations via gRPC.
    QPyaedt Default Options:

    """

    name = "aedt_hfss_eigenmode"

    capabilities = Capabilities(
        label="Ansys HFSS Eigenmode (pyaedt)",
        studies=frozenset({"eigenmode"}),
        simulation_classes=True,
        ports=frozenset(),
        junctions=frozenset({"inductor", "open"}),
        boundaries=frozenset({"pec"}),
        outputs=frozenset({"frequencies", "q", "junction_epr"}),
        geometry=frozenset({"ground_cutouts", "thick_metal", "multi_layer"}),
        materials=frozenset({"from_layer_stack"}),
        adaptive_refinement=True,
        parallel="threads",
        requires=("quantum-metal[ansys] (pyaedt)", "Ansys AEDT"),
        notes="Pure gRPC eigenmode + pyEPR.PyaedtDistributedAnalysis backend.",
    )

    default_setup = Dict(
        name="QHFSSEigenmodePyaedt_setup",
        MinimumFrequency="5.0",  # GHz
        NumModes="1",
        MaxDeltaFreq="0.5",
        MaximumPasses="10",
        MinimumPasses="1",
        MinimumConvergedPasses="1",
        PercentRefinement="30",
        BasisOrder="1",
    )
    """aedt HFSS Options"""

    default_pyepr_options = Dict(
        ansys=Dict(
            dielectric_layers=[3],
        ),
        hamiltonian=Dict(cos_trunc=7, fock_trunc=8, numeric=True),
        print_result=True,
    )
    """pyEPR options"""

    def __init__(
        self,
        multilayer_design: "MultiPlanar",
        project_name: Union[str, None] = None,
        design_name: Union[str, None] = None,
        initiate=False,
        options: Dict = None,
    ):
        """Create a QRenderer for HFSS simulations using pyaedt and multiplanar design.
        QHFSSPyaedt is subclassed from QPyaedt, subclassed from QRendererAnalysis and
        subclassed from QRenderer.  The default_setup options are expected to be defined by
        child class of QHFSSPyaedt for driven-modal and eigenmode solution types.


        Args:

            multilayer_design (MultiPlanar): Use QGeometry within MultiPlanar to obtain elements for Ansys.
            project_name (Union[str, None], optional): Give a name, or one will be made based on class name of renderer.
                                            Defaults to None.
            design_name (Union[str, None], optional): Give a name, or one will be made based on class name of renderer.
                                            Defaults to None.
            initiate (bool, optional): True to initiate the renderer. Defaults to False.
            options (Dict, optional):  Used to override all options. Defaults to None.
        """

        super().__init__(
            multilayer_design,
            renderer_type="HFSS_EM",
            project_name=project_name,
            design_name=design_name,
            initiate=initiate,
            options=options,
        )

        # make a class to read in pandas table.
        self.tables = None

    def add_hfss_em_setup(
        self,
        name: str = None,
        MinimumFrequency: float = None,  # GHz
        NumModes: int = None,
        MaxDeltaFreq: float = None,
        MaximumPasses: int = None,
        MinimumPasses: int = None,
        MinimumConvergedPasses: int = None,
        PercentRefinement: int = None,
        BasisOrder: int = None,
    ):
        """Create a solution setup in Ansys HFSS Driven-Modal solution type. If user does not provide
        arguments, they will be obtained from QHFSSDrivenmodalPyaedt.default_setup dict.

        Args:
            name (str, optional): _description_. Defaults to None.
            MinimumFrequency (float, optional):  Minimum frequency in GHz. Defaults to self.default_setup.
            NumModes (int, optional): Number of modes.  Defaults to self.default_setup.
            MaxDeltaFreq (float, optional):   Maximum difference in freq between consecutive passes.
                                        Defaults to self.default_setup.
            MaximumPasses (int, optional):  Maximum number of passes. Defaults to self.default_setup.
            MinimumPasses (int, optional): Minimum number of passes.Defaults to self.default_setup.
            MinimumConvergedPasses (int, optional): Minimum number of converged passes.
                                        Defaults to self.default_setup.
            PercentRefinement (int, optional): Percent refinement. Defaults to self.default_setup.
            BasisOrder (int, optional): Basis order. Defaults to self.default_setup.

        Returns:
            new_setup (pyaedt.modules.SolveSetup.SetupHFSS): pyAEDT simulation setup object.

        """

        self.activate_user_project_design()

        esu = self.default_setup

        if not name:
            name = self.parse_value(esu["name"])

        if name in self.current_app.setup_names:
            self.logger.warning(
                f"The setup name already exists within "
                f"project:{self.project_name} design: {self.design_name}. "
                f"So a new setup with name={name} was NOT added to design."
            )
            return None

        if MinimumFrequency is None:
            MinimumFrequency = float(self.parse_value(esu["MinimumFrequency"]))
        if NumModes is None:
            NumModes = int(self.parse_value(esu["NumModes"]))
        if MaxDeltaFreq is None:
            MaxDeltaFreq = float(self.parse_value(esu["MaxDeltaFreq"]))
        if MaximumPasses is None:
            MaximumPasses = int(self.parse_value(esu["MaximumPasses"]))
        if MinimumPasses is None:
            MinimumPasses = int(self.parse_value(esu["MinimumPasses"]))
        if MinimumConvergedPasses is None:
            MinimumConvergedPasses = int(
                self.parse_value(esu["MinimumConvergedPasses"])
            )
        if PercentRefinement is None:
            PercentRefinement = int(self.parse_value(esu["PercentRefinement"]))
        if BasisOrder is None:
            BasisOrder = int(self.parse_value(esu["BasisOrder"]))

        new_setup = self.current_app.create_setup(name)

        new_setup.props["MinimumFrequency"] = f"{MinimumFrequency}GHz"
        new_setup.props["NumModes"] = NumModes
        new_setup.props["MaxDeltaFreq"] = MaxDeltaFreq
        new_setup.props["MaximumPasses"] = MaximumPasses
        new_setup.props["MinimumPasses"] = MinimumPasses
        new_setup.props["MinimumConvergedPasses"] = MinimumConvergedPasses
        new_setup.props["PercentRefinement"] = PercentRefinement
        new_setup.props["BasisOrder"] = BasisOrder

        new_setup.update()

        return new_setup

    def analyze_setup(self, setup_name: str) -> bool:
        """Run a specific solution setup in Ansys HFSS Eigenmode.

        Args:
            setup_name (str): Name of setup.

        Returns:
            bool: Value returned from pyaedt.analyze_setup().

        """
        # Activate project_name and design_name before anything else
        self.activate_user_project_design()

        if setup_name not in self.current_app.setup_names:
            self.logger.warning(
                "Since the setup_name is not in the project/design which was used to start HFSS Eigenmode, "
                "a new setup will be added to design with default settings for HFSS Eigenmode."
            )
            self.add_hfss_em_setup(setup_name)

        return self.current_app.analyze_setup(setup_name)

    def render_design(
        self,
        selection: Union[list, None] = None,
        open_pins: Union[list, None] = None,
        port_list: Union[list, None] = None,
        jj_to_port: Union[list, None] = None,
        ignored_jjs: Union[list, None] = None,
        box_plus_buffer: bool = True,
    ):
        """
        This render_design will add additional logic for just eigenmode design within project.

        Initiate rendering of components in design contained in selection,
        assuming they're valid. Components are rendered before the chips they
        reside on, and subtraction of negative shapes is performed at the very
        end.

        First obtain a list of IDs of components to render and a corresponding case, denoted by self.qcomp_ids
        and self.case, respectively. If self.case == 1, all components in QDesign are to be rendered.
        If self.case == 0, a strict subset of components in QDesign are to be rendered. Otherwise, if
        self.case == 2, one or more component names in selection cannot be found in QDesign.

        Chip_subtract_dict consists of component names (keys) and a set of all elements within each component that
        will eventually be subtracted from the ground plane. Add objects that are perfect conductors and/or have
        meshing to self.assign_perfE and self.assign_mesh, respectively; both are initialized as empty lists. Note
        that these objects are "refreshed" each time render_design is called (as opposed to in the init function)
        to clear QAnsysRenderer of any leftover items from the last call to render_design.

        Among the components selected for export, there may or may not be unused (unconnected) pins.
        The second parameter, open_pins, contains tuples of the form (component_name, pin_name) that
        specify exactly which pins should be open rather than shorted during the simulation. Both the
        component and pin name must be specified because the latter could be shared by multiple
        components. All pins in this list are rendered with an additional endcap in the form of a
        rectangular cutout, to be subtracted from its respective plane.

        The final parameter, box_plus_buffer, determines how the chip is drawn. When set to True, it takes the
        minimum rectangular bounding box of all rendered components and adds a buffer of x_buffer_width_mm and
        y_buffer_width_mm horizontally and vertically, respectively, to the chip size. The center of the chip
        lies at the midpoint x/y coordinates of the minimum rectangular bounding box and may change depending
        on which components are rendered and how they're positioned. If box generated with box_plus_buffer
        passes the chip size, the box will be cropped to chip size. If box_plus_buffer is False, however, the
        chip position and dimensions are taken from the chip info dictionary found in self.design, irrespective
        of what's being rendered. While this latter option is faster because it doesn't require calculating a
        bounding box, it runs the risk of rendered components being too close to the edge of the chip or even
        falling outside its boundaries.

        Args:
            selection (Union[list, None], optional): List of components to render. Defaults to None.
            open_pins (Union[list, None], optional): List of tuples of pins that are open. Defaults to None.
            box_plus_buffer (bool, optional): Either calculate a bounding box based on the location of rendered geometries
                                     or use chip size from design class.
        """
        # self.fill_info will hold the name of newly generated box,
        # along with information from layer stack
        self.fill_info = self.design.ls.get_layer_datatype_when_fill_is_true()

        # Draw in fill = True pieces. based on either full chip or box_plus

        # They are reset for each time render_design happens.

        # jj_to_port SHOULD not bew in eigenmode solution type. So will give error
        if jj_to_port or port_list:
            self.design.logger.error(
                "In eigenmode solution, there should NOT be any values for jj_to_port or port_list."
            )
            return

        super().render_design(
            selection, open_pins, port_list, jj_to_port, ignored_jjs, box_plus_buffer
        )

        if self.case == 2:
            self.logger.warning(
                "Unable to proceed with rendering. Please check selection."
            )
            return

        self.activate_user_project_design()

        # Ansys default units is 'mm'?????, but metal using 'meter'.
        # pyaedt.generic.constants.SI_UNITS.Length is meter.

        # self.add_mesh()
        # self.assign_thin_conductor()
        # self.assign_nets()

        self.add_mesh()

        return

    def add_mesh(
        self,
        mesh_name: str = "mesh_jj",
        max_length: str | float | None = None,
        objects: list[str] | None = None,
    ):
        """Assign local maximum element length mesh refinement in AEDT via pyaedt."""
        app = getattr(self, "current_app", None)
        mesh_api = getattr(app, "mesh", None) if app is not None else None
        if mesh_api is None or not hasattr(mesh_api, "assign_length_mesh"):
            return None

        targets = list(objects) if objects is not None else []
        if not targets and getattr(self, "assign_mesh", None):
            targets = list(self.assign_mesh)
        if not targets:
            geom_table = getattr(self, "path_poly_and_junction_with_valid_comps", None)
            if geom_table is not None and not geom_table.empty:
                jrows = geom_table[
                    geom_table["name"].astype(str).str.contains("rect_jj")
                ]
                targets = [
                    f"JJ_rect_Lj_{row['component']}_{row['name']}"
                    for _, row in jrows.iterrows()
                ]
        if not targets:
            return None

        length_val = (
            max_length
            if max_length is not None
            else self._options.get("max_mesh_length_jj", "7um")
        )
        return mesh_api.assign_length_mesh(
            targets, maximum_length=length_val, name=mesh_name
        )

    def should_render_junction(
        self,
        qgeom: pd.Series,
        port_list: Union[list, None],
        jj_to_port: Union[list, None],
        ignored_jjs: Union[list, None],
    ) -> bool:
        """Logic Just for eigenmode

        Args:
            qgeom (pd.Series): One row of the junction table.
            port_list (Union[list, None]): Use definition from render_design.
            jj_to_port (Union[list, None]): Use definition from render_design.
            ignored_jjs (Union[list, None]): Use definition from render_design.

        Returns:
            bool: If the junction should be rendered based on row from junction
                table and ignored_jjs.
        """

        if ignored_jjs:
            search_junction = (
                self.design._components[qgeom["component"]].name,
                qgeom["name"],
            )
            if search_junction in ignored_jjs:
                return False

        return True

    def run_epr(
        self,
        dielectric_layers=None,
        cos_trunc: int = None,
        fock_trunc: int = None,
        numeric: bool = None,
        print_result: bool = None,
        *,
        use_pyaedt: bool = True,
        aedt_version: str | None = None,
        setup_name: str | None = None,
        variations: list[str] | None = None,
        data_filename: str | None = None,
    ):
        """Run EPR analysis and return the results dict.

        Defaults to pyEPR's pure-gRPC :class:`pyEPR.PyaedtDistributedAnalysis`
        when available (avoiding Windows COM dependencies); pass
        ``use_pyaedt=False`` to force the legacy COM ``ProjectInfo`` path.
        """
        if epr is None:
            raise ImportError(
                "run_epr requires pyEPR-quantum. Install with: "
                "pip install 'quantum-metal[epr]'"
            )
        if cos_trunc is None:
            cos_trunc = self.default_pyepr_options.hamiltonian.cos_trunc
        if fock_trunc is None:
            fock_trunc = self.default_pyepr_options.hamiltonian.fock_trunc
        if numeric is None:
            numeric = self.default_pyepr_options.hamiltonian.numeric
        if print_result is None:
            print_result = self.default_pyepr_options.print_result

        self.activate_user_project_design()

        if use_pyaedt and hasattr(epr, "PyaedtDistributedAnalysis"):
            self.pinfo = epr.ProjectInfo(do_connect=False)
            app = getattr(self, "current_app", None)
            self.pinfo.project_path = str(
                getattr(app, "project_path", "")
                or self._options.get("project_path")
                or ""
            )
            self.pinfo.project_name = str(
                getattr(app, "project_name", "")
                or self._options.get("project_name")
                or ""
            )
            self.pinfo.design_name = str(
                getattr(app, "design_name", "")
                or self._options.get("design_name")
                or ""
            )
            self.pinfo.setup_name = str(
                setup_name
                or getattr(self, "_last_setup_name", None)
                or self.default_setup.name
            )
            self.setup_jjs_for_epr()
            self.setup_dielectric_for_epr(dielectric_layers)

            ver = str(aedt_version or getattr(app, "aedt_version_id", None) or "2026.1")
            da = epr.PyaedtDistributedAnalysis(
                self.pinfo,
                aedt_version=ver,
                data_filename=data_filename,
            )
            da._hfss = app
            self.epr_distributed_analysis = da
            da.do_EPR_analysis(variations=variations)

            if data_filename is not None and hasattr(da, "to_quantum_analysis"):
                qa = da.to_quantum_analysis(do_print_info=print_result)
            else:
                from qiskit_metal.analyses.quantization.energy_participation_ratio import (
                    _build_quantum_analysis_from_arrays,
                )

                p_signed = np.asarray(da.PJ, dtype=float) * np.asarray(
                    da.SJ, dtype=float
                )
                qa = _build_quantum_analysis_from_arrays(
                    epr,
                    freqs_GHz=np.asarray(da.freqs_GHz, dtype=float),
                    Ljs_H=np.asarray(da.Ljs, dtype=float),
                    p_signed=p_signed,
                    junction_names=list(getattr(da, "junction_names", []) or []),
                    do_print_info=print_result,
                )
            self.epr_quantum_analysis = qa
            qa.analyze_all_variations(
                cos_trunc=cos_trunc,
                fock_trunc=fock_trunc,
                print_result=print_result,
            )
            if print_result:
                qa.report_results(numeric=numeric)
            return qa.data

        # Legacy COM path (use_pyaedt=False or older pyEPR without gRPC support)
        self.pinfo = epr.ProjectInfo()
        self.setup_jjs_for_epr()
        self.setup_dielectric_for_epr(dielectric_layers)
        self.epr_distributed_analysis = epr.DistributedAnalysis(self.pinfo)
        self.epr_distributed_analysis.do_EPR_analysis()
        self.epr_spectrum_analysis(
            cos_trunc=cos_trunc, fock_trunc=fock_trunc, print_result=print_result
        )
        if print_result:
            self.epr_quantum_analysis.report_results(numeric=numeric)
        self.pinfo.disconnect()
        return self.epr_quantum_analysis.data

    def prepare(self, problem: "SimulationProblem") -> None:
        """Render ``problem`` into HFSS eigenmode via pyaedt gRPC."""
        from qiskit_metal.analyses.simulation.materials import resolve_design_materials

        self._problem = problem
        self._resolved_materials = resolve_design_materials(
            problem.design,
            overrides=getattr(problem, "materials", None),
        )
        open_pins = [
            (o.pin.component, o.pin.pin) for o in (problem.open_terminations or ())
        ]
        ignored_jjs = [
            (jref.component, jref.element)
            for jref, jspec in (problem.junctions or {}).items()
            if jspec.mode == "open"
        ]
        self.render_design(
            selection=list(problem.components or []) or None,
            open_pins=open_pins or None,
            ignored_jjs=ignored_jjs or None,
            box_plus_buffer=bool(getattr(problem, "box_plus_buffer", True)),
        )

    def solve(self, study: "EigenmodeStudy") -> Any:
        """Run eigenmode solve and return Stage-1 ``EigenmodeResult``."""
        from qiskit_metal.analyses.simulation.materials import materials_provenance
        from qiskit_metal.analyses.simulation.problem import EigenmodeStudy
        from qiskit_metal.analyses.simulation.results import (
            EigenmodeResult,
            JunctionEPR,
            Modes,
            Provenance,
        )

        if not isinstance(study, EigenmodeStudy):
            raise TypeError(
                f"QHFSSEigenmodePyaedt expects EigenmodeStudy, got {type(study).__name__}."
            )
        setup_name = str(getattr(study, "name", None) or self.default_setup.name)
        self._last_setup_name = setup_name
        setup_obj = self.add_hfss_em_setup(
            name=setup_name,
            MinimumFrequency=float(getattr(study, "min_freq_ghz", 5.0) or 5.0),
            NumModes=int(getattr(study, "n_modes", 1)),
            MaxDeltaFreq=float(getattr(study, "max_delta_f", 0.5) or 0.5),
            MaximumPasses=int(getattr(study, "max_passes", 10) or 10),
        )
        actual_name = getattr(setup_obj, "name", None) or setup_name
        self.analyze_setup(actual_name)
        self.run_epr(
            use_pyaedt=True,
            setup_name=actual_name,
            print_result=False,
        )

        da = getattr(self, "epr_distributed_analysis", None)
        freqs = np.asarray(getattr(da, "freqs_GHz", []), dtype=float)
        pj = getattr(da, "PJ", None)
        sj = getattr(da, "SJ", None)
        ljs = getattr(da, "Ljs", None)
        jnames = list(getattr(da, "junction_names", []) or [])
        jepr = None
        if pj is not None and ljs is not None and len(jnames):
            p_arr = np.asarray(pj, dtype=float)
            s_arr = (
                np.asarray(sj, dtype=float) if sj is not None else np.ones_like(p_arr)
            )
            jepr = JunctionEPR(
                p=p_arr * s_arr,
                junctions=jnames,
                L=np.asarray(ljs, dtype=float),
            )
        prov = Provenance(
            backend=self.name,
            element_order=getattr(study, "order", None) or 1,
            converged=True,
            materials=materials_provenance(
                getattr(self, "_resolved_materials", {}) or {}
            ),
        )
        modes = Modes(freq_ghz=freqs, q=None, fields=da, provenance=prov)
        return EigenmodeResult(modes=modes, junction_epr=jepr, provenance=prov)

    def setup_jjs_for_epr(self):
        """
        Finds all names, inductances, and capacitances of Josephson Junctions rendered into ANSYS.
        """
        # Get all josephson junctions from rendered components table
        geom_table = self.path_poly_and_junction_with_valid_comps
        all_jjs = geom_table.loc[geom_table["name"].str.contains("rect_jj")]
        all_jjs = all_jjs.reset_index(drop=True)

        for i, row in all_jjs.iterrows():
            ### Parsing Data ###
            component = str(row["component"])
            name = str(row["name"])
            inductance = row["aedt_hfss_inductance"]  # Lj in Henries
            capacitance = row["aedt_hfss_capacitance"]  # Cj in Farads

            # Get ANSYS > Model > Sheet corresponding to JJs
            rect_name = "JJ_rect_Lj_" + component + "_" + name

            # Get ANSYS > Model > Lines corresponding to JJs
            line_name = "JJ_Lj_" + component + "_" + name + "_"

            ### Appending data ###
            # Add global Lj and Cj variables to ANSYS (for EPR analysis)
            ansys_Lj_name = f"Lj_{i}"
            ansys_Cj_name = f"Cj_{i}"

            self.set_variable(ansys_Lj_name, str(inductance * 1e9) + "nH")
            self.set_variable(ansys_Cj_name, str(capacitance * 1e15) + "fF")

            # Append data in pyEPR.ProjectInfo.junctions data format
            junction_dict = {
                "Lj_variable": ansys_Lj_name,
                "rect": rect_name,
                "line": line_name,
                "length": epr.parse_units("100um"),
                "Cj_variable": ansys_Cj_name,
            }

            self.pinfo.junctions[f"j{i}"] = junction_dict

        self.pinfo.validate_junction_info()

    def setup_dielectric_for_epr(self, dielectric_layers=None):
        """
        Find name of dielectric layer rendered in ANSYS, then
        define it as a dissipative dielectric surface for pyEPR.

        Args:
            dielectric_layers (list, optional): Specify which layers are dielectrics.
                Layer specified in `LayerStackHandler.ls_df['layer']`.
                Defaults to self.default_pyepr_options, which is the default silicon layer.

        """
        # Check for default values
        if dielectric_layers is None:
            dielectric_layers = self.default_pyepr_options.ansys.dielectric_layers

        # Check if layerstack (self.design.ls) is uniquely specified
        ls_unique = self.design.ls.is_layer_data_unique()
        if not ls_unique:
            raise ValueError("Layer data in `MultiPlanar` design is not unique")

        dielectric_names = []
        ls_df = self.design.ls.ls_df
        for layer in dielectric_layers:
            # Find layer names
            selected_ls_df = ls_df[ls_df["layer"] == layer]
            datatype = selected_ls_df["datatype"].values[0]
            dielectric_name = f"layer_{layer}_datatype_{datatype}_plane"

            dielectric_names.append(dielectric_name)

        # Define them as dielectrics in pyEPR.ProjectInfo object
        self.pinfo.dissipative["dielectric_surfaces"] = dielectric_names

    def epr_spectrum_analysis(
        self, cos_trunc: int = None, fock_trunc: int = None, print_result: bool = None
    ):
        """Core EPR analysis method.

        Args:
            cos_trunc (int, optional): Truncation of the cosine. Defaults to self.default_pyepr_options.
            fock_trunc (int, optional): Truncation of the fock. Defaults to self.default_pyepr_options.
            print (boo, optional): Print results of EPR analysis. Defaults to self.default_pyepr_options.
        """
        if cos_trunc is None:
            cos_trunc = self.default_pyepr_options.hamiltonian.cos_trunc
        if fock_trunc is None:
            fock_trunc = self.default_pyepr_options.hamiltonian.fock_trunc
        if print_result is None:
            print_result = self.default_pyepr_options.print_result

        self.epr_quantum_analysis = epr.QuantumAnalysis(
            self.epr_distributed_analysis.data_filename
        )
        self.epr_quantum_analysis.analyze_all_variations(
            cos_trunc=cos_trunc, fock_trunc=fock_trunc, print_result=print_result
        )

    def epr_report_hamiltonian(self, numeric=None):
        """Reports in a markdown friendly table the hamiltonian results.

        Args:
            numeric (bool, optional): Use numerical diagonalization. Defaults to self.default_pyepr_options.
        """
        if numeric is None:
            numeric = self.default_pyepr_options.hamiltonian.numeric

        self.epr_quantum_analysis.plot_hamiltonian_results()
        self.epr_quantum_analysis.report_results(numeric=numeric)
