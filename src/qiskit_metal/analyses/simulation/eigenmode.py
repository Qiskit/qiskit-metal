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

from typing import Tuple, Optional
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from qiskit_metal.designs import QDesign

from qiskit_metal import Dict
from qiskit_metal.analyses.core import QSimulation


class EigenmodeSim(QSimulation):
    """Compute eigenmode, then derive from it using the epr method.

    Default Setup:
        * name (str): Name of eigenmode setup. Defaults to "Setup".
        * min_freq_ghz (int): Minimum frequency in GHz. Defaults to 1.
        * max_delta_f (float): Absolute value of maximum difference in
            frequency. Defaults to 0.5.
        * max_passes (int): Maximum number of passes. Defaults to 10.
        * min_passes (int): Minimum number of passes. Defaults to 1.
        * min_converged (int): Minimum number of converged passes. Defaults to 1.
        * pct_refinement (int): Percent refinement. Defaults to 30.
        * basis_order (int): Basis order. Defaults to 1.
        * vars (Dict): Variables (key) and values (value) to define in the renderer.

    Data Labels:
        * convergence_f (pd.DataFrame): Convergence of the eigenmode frequency.
        * convergence_t (pd.DataFrame): Convergence of the eigenmode frequency.

    """

    default_setup = Dict(
        min_freq_ghz=1,
        n_modes=1,
        max_delta_f=0.5,
        max_passes=10,
        min_passes=1,
        min_converged=1,
        pct_refinement=30,
        basis_order=1,
        vars=Dict(Lj="10 nH", Cj="0 fF"),
    )
    """Default setup."""

    # supported labels for data generated from the simulation
    data_labels = ["convergence_t", "convergence_f"]
    """Default data labels."""

    study_kind = "eigenmode"

    def __init__(self, design: Optional["QDesign"] = None, renderer_name: str = "hfss"):
        """Compute eigenmode, then derive from it using the epr method.

        Args:
            design (QDesign): Pointer to the main qiskit-metal design.
                Used to access the QRenderer. Defaults to None.
            renderer_name (str, optional): Which renderer to use. Defaults to 'hfss'.
        """
        # set design and renderer
        super().__init__(design, renderer_name)

    def _analyze(self):
        """Executes the analysis step of the Run. First it initializes the renderer setup
        to prepare for eignemode analysis, then it executes it. Finally it recovers the
        output of the analysis and stores it in self.convergence_t and self.convergence_f.
        """
        self.sim_setup_name = self.renderer.initialize_eigenmode(**self.setup)

        self.renderer.analyze_setup(self.sim_setup_name)
        self.compute_convergences()

    def run_sim(
        self,
        name: str | None = None,
        components: list | None = None,
        open_terminations: list | None = None,
        port_list: list | None = None,
        jj_to_port: list | None = None,
        ignored_jjs: list | None = None,
        box_plus_buffer: bool = True,
    ) -> tuple[str, str]:
        """Executes the entire eigenmode analysis and convergence result export.
        First it makes sure the tool is running. Then it does what's necessary to render the design.
        Finally it runs the setup defined in this class. So you need to modify the setup ahead.
        You can modify the setup by using the methods defined in the QAnalysis super-class.
        After this method concludes you can inspect the output using this class properties.

        Args:
            name (str): reference name for the components selection. If None,
                it will use the design.name. Defaults to None.
            components (Union[list, None], optional): List of components to render.
                Defaults to None.
            open_terminations (Union[list, None], optional):
                List of tuples of pins that are open. Defaults to None.
            port_list (Union[list, None], optional): List of tuples of pins to be rendered as ports.
                Defaults to None.
            jj_to_port (Union[list, None], optional): List of tuples of jj's to be rendered as
                ports. Defaults to None.
            ignored_jjs (Union[list, None], optional): List of tuples of jj's that shouldn't be
                rendered. Defaults to None.
            box_plus_buffer (bool, optional): Either calculate a bounding box based on the location
                of rendered geometries or use chip size from design class. Defaults to True.

        Returns:
            (str, str): Name of the design and name of the setup.
        """
        # save input variables to run(). This line must be the first in the method
        if components is not None:
            argm = locals()
            del argm["self"]
            self.save_run_args(**argm)
        self._check_backend()

        # wipe data from the previous run (if any)
        self.clear_data()

        if self._is_solver_backend():
            from qiskit_metal.analyses.simulation.problem import (
                SimulationProblem,
                study_from_setup,
            )
            from qiskit_metal.analyses.simulation.results import EigenmodeResult

            problem = SimulationProblem.from_run_args(
                self.design,
                components=components,
                open_terminations=open_terminations,
                port_list=port_list,
                jj_to_port=jj_to_port,
                ignored_jjs=ignored_jjs,
                box_plus_buffer=box_plus_buffer,
            )
            study = study_from_setup("eigenmode", self.setup, self.default_setup)
            result, _ = self._run_neutral(
                problem=problem,
                study=study,
                outputs=("frequencies",),
            )
            if isinstance(result, EigenmodeResult):
                modes = result.modes
                self.junction_epr = result.junction_epr
                conv = result.convergence
            else:
                modes = result
                self.junction_epr = None
                conv = getattr(result, "convergence", None)
            self.modes = modes
            base_name = (
                name
                if name is not None
                else (self.design.name if self.design is not None else "design")
            )
            renderer_design_name = f"{base_name}_{self.renderer_name}"
            setup_name = str(self.setup.get("name") or "eigenmode")
            self.sim_setup_name = setup_name
            mode_freqs = list(modes.freq_ghz)
            self.convergence_f = pd.DataFrame(
                [mode_freqs],
                index=[1],
                columns=[f"Mode {i + 1} (GHz)" for i in range(len(mode_freqs))],
            )
            if conv is not None:
                self.convergence_t = conv.table
            return renderer_design_name, self.sim_setup_name

        if not self.renderer_initialized:
            self._initialize_renderer()

        self._warn_unlinked_junction_inductance(components)
        vars_to_initialize = self.setup.vars
        renderer_design_name = self._render(
            name=name,
            solution_type="eigenmode",
            selection=components,
            open_pins=open_terminations,
            port_list=port_list,
            jj_to_port=jj_to_port,
            ignored_jjs=ignored_jjs,
            box_plus_buffer=box_plus_buffer,
            vars_to_initialize=vars_to_initialize,
        )

        self._analyze()
        return renderer_design_name, self.sim_setup_name

    def _warn_unlinked_junction_inductance(self, components: list | None = None):
        """Warn when ``setup.vars.Lj`` disagrees with the junctions that will
        actually be rendered.

        ``setup.vars`` only defines renderer design variables. A junction's
        lumped boundary takes its inductance from the component option
        ``<renderer>_inductance`` (e.g. ``hfss_inductance``, default
        ``"10nH"``). If that option is a literal value that differs from
        ``setup.vars.Lj``, the field simulation ignores ``Lj`` while the EPR
        step reads it (#1019). Junctions set to a variable name are left
        alone, as are literal values equal to ``Lj``.
        """
        lj = self.setup.vars.get("Lj") if self.setup.vars else None
        if lj is None or self.design is None or not self.renderer_name:
            return
        col = f"{self.renderer_name}_inductance"
        table = self.design.qgeometry.tables.get("junction")
        if table is None or table.empty or col not in table.columns:
            return
        if components:
            ids = {
                self.design.components[name].id
                for name in components
                if name in self.design.components
            }
            table = table[table["component"].isin(ids)]

        try:
            from pint import UnitRegistry

            ureg = UnitRegistry()
            lj_h = ureg(str(lj)).to("henry").magnitude
        except Exception:  # unparseable Lj: nothing reliable to compare
            return

        mismatched = []
        for _, row in table.iterrows():
            value = row[col]
            if isinstance(value, str) and value.strip() in self.setup.vars:
                continue  # linked to a design variable
            try:
                val_h = ureg(str(value)).to("henry").magnitude
            except Exception:
                continue
            if abs(val_h - lj_h) > 1e-6 * max(abs(lj_h), 1e-30):
                comp = self.design._components[row["component"]].name
                mismatched.append(f"{comp}.{row['name']} ({col}={value!r})")

        if mismatched:
            self.logger.warning(
                "setup.vars.Lj = %r, but these junctions are rendered with a "
                "fixed inductance, so the simulation will not use Lj: %s. "
                "To link them, set e.g. "
                "design.components['<name>'].options.%s = 'Lj' (and %s = 'Cj') "
                "and rebuild. See tutorial 4.02.",
                lj,
                ", ".join(mismatched),
                col,
                col.replace("_inductance", "_capacitance"),
            )

    @property
    def convergence_f(self) -> pd.DataFrame:
        """Getter

        Returns:
            pd.DataFrame: Convergence of the eigenmode frequency.
        """
        return self.get_data("convergence_f")

    @convergence_f.setter
    def convergence_f(self, data: pd.DataFrame):
        """Setter

        Args:
            data (pd.DataFrame): Convergence of the eigenmode frequency.
        """
        if not isinstance(data, pd.DataFrame):
            self.logger.warning(
                "Unsupported type %s. Only accepts pandas dataframes. Please try again.",
                {type(data)},
            )
            return
        self.set_data("convergence_f", data)

    @property
    def convergence_t(self) -> pd.DataFrame:
        """Getter

        Returns:
            pd.DataFrame: Convergence of the eigenmode frequency.
        """
        return self.get_data("convergence_t")

    @convergence_t.setter
    def convergence_t(self, data: pd.DataFrame):
        """Setter

        Args:
            data (pd.DataFrame): Convergence of the eigenmode frequency.
        """
        if not isinstance(data, pd.DataFrame):
            self.logger.warning(
                "Unsupported type %s. Only accepts pandas dataframes. Please try again.",
                {type(data)},
            )
            return
        self.set_data("convergence_t", data)

    def compute_convergences(self, variation: str | None = None):
        """Convergence plots are computed as part of run(). However, in special cases
        you might need to recalculate them using a different variation.

        Args:
            variation (str, optional):  Information from pyEPR; variation should be in the form
              variation = "scale_factor='1.2001'". Defaults to None.
        """
        self.convergence_t, self.convergence_f, _ = self.renderer.get_convergences(
            variation
        )

    def plot_convergences(
        self,
        convergence_t: pd.DataFrame | None = None,
        convergence_f: pd.DataFrame | None = None,
        fig: mpl.figure.Figure = None,
        _display: bool = True,
    ):
        """Creates 3 plots, useful to determin the convergence achieved by the renderer:
        * convergence frequency vs. pass number if fig is None.
        * delta frequency and solved elements vs. pass number.
        * delta frequency vs. solved elements.

        Args:
            convergence_t (pd.DataFrame): Convergence vs pass number of the eigenemode freqs.
            convergence_f (pd.DataFrame): Convergence vs pass number of the eigenemode freqs.
            fig (matplotlib.figure.Figure, optional): A mpl figure. Defaults to None.
            _display (bool, optional): Display the plot? Defaults to True.
        """

        # Imported lazily (at the use-site) so ``import qiskit_metal`` and the
        # Qt-free path stay pyEPR-free; see the lite-flip in commit 9b8f502.
        # These four helpers were dropped from the module-level imports there
        # on the mistaken assumption they had no in-file uses -- they are
        # called below, so a non-lazy removal turned this method into a
        # ``NameError``. Keep the import here, not at module top.
        from pyEPR.reports import (
            plot_convergence_f_vspass,
            plot_convergence_max_df,
            plot_convergence_maxdf_vs_sol,
            plot_convergence_solved_elem,
        )

        if convergence_t is None:
            convergence_t = self.convergence_t
        if convergence_f is None:
            convergence_f = self.convergence_f

        if fig is None:
            fig = plt.figure(figsize=(11, 3.0))

            # Grid spec and axes;    height_ratios=[4, 1], wspace=0.5
            gspec = mpl.gridspec.GridSpec(1, 3, width_ratios=[1.2, 1.5, 1])
            axs = [fig.add_subplot(gspec[i]) for i in range(3)]

            ax0t = axs[1].twinx()
            plot_convergence_f_vspass(axs[0], convergence_f)
            plot_convergence_max_df(axs[1], convergence_t.iloc[:, 1])
            plot_convergence_solved_elem(ax0t, convergence_t.iloc[:, 0])
            plot_convergence_maxdf_vs_sol(
                axs[2], convergence_t.iloc[:, 1], convergence_t.iloc[:, 0]
            )

            fig.tight_layout(w_pad=0.1)  # pad=0.0, w_pad=0.1, h_pad=1.0)

            # if _display:
            #     from IPython.display import display
            #     display(fig)

    ##### Below methods are related to EPR

    def plot_fields(self, object_name, eigenmode: int = 1, *args, **kwargs):
        """Plots electro(magnetic) fields in the renderer.
        Accepts as args everything parameter accepted by the homonymous renderer method.

        Args:
            object_name (str): Used to plot on faces of.
            eigenmode (int, optional): ID of the mode you intend to plot. Defaults to 1.

        Returns:
            None
        """
        self.renderer.set_mode(eigenmode, self.sim_setup_name)
        return self.renderer.plot_fields(*args, **kwargs, object_name=object_name)

    def clear_fields(self, names: list | None = None):
        """
        Delete field plots from renderer.

        Args:
            names (list, optional): Names of field plots to delete. Defaults to None.
        """
        return self.renderer.clear_fields(names)
