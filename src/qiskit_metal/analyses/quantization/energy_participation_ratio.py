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

from qiskit_metal.designs import QDesign
from qiskit_metal.analyses.core import QAnalysis
from qiskit_metal.analyses.simulation import EigenmodeSim

from qiskit_metal import Dict


# TODO: eliminate every reference to "renderer" in this file
#  then change inheritance from QSimulation to QAnalysis
def _build_quantum_analysis_from_arrays(
    epr,
    *,
    freqs_GHz,
    Ljs_H,
    p_signed,
    Qs=None,
    Cjs_F=None,
    p_cap=None,
    junction_names=None,
    mode_names=None,
    variables=None,
    variation: str = "0",
    do_print_info: bool = False,
):
    """Build ``pyEPR.QuantumAnalysis`` from arrays, with fallback for pyEPR 1.0.x."""
    if hasattr(epr.QuantumAnalysis, "from_arrays"):
        return epr.QuantumAnalysis.from_arrays(
            freqs_GHz=freqs_GHz,
            Ljs_H=Ljs_H,
            p_signed=p_signed,
            Qs=Qs,
            Cjs_F=Cjs_F,
            p_cap=p_cap,
            junction_names=junction_names,
            mode_names=mode_names,
            variables=variables,
            variation=variation,
            do_print_info=do_print_info,
        )

    from collections import OrderedDict
    import os
    import pickle
    import tempfile

    import numpy as np
    import pandas as pd

    freqs_arr = np.asarray(freqs_GHz, dtype=np.float64).ravel()
    l_arr = np.atleast_1d(np.asarray(Ljs_H, dtype=np.float64)).ravel()
    n_modes = int(freqs_arr.size)
    n_juncs = int(l_arr.size)
    jnames = (
        [str(x) for x in junction_names]
        if junction_names is not None and len(junction_names) == n_juncs
        else [f"jj_{j}" for j in range(n_juncs)]
    )
    p_arr = np.asarray(p_signed, dtype=np.float64)
    if p_arr.ndim == 1 and n_juncs == 1 and p_arr.size == n_modes:
        p_arr = p_arr.reshape(n_modes, 1)
    pm_abs = np.abs(p_arr)
    sm_arr = np.where(p_arr < 0.0, -1, 1).astype(np.int64)

    q_arr = (
        np.full(n_modes, np.inf, dtype=np.float64)
        if Qs is None
        else np.asarray(Qs, dtype=np.float64).ravel()
    )
    c_arr = (
        np.zeros(n_juncs, dtype=np.float64)
        if Cjs_F is None
        else np.broadcast_to(np.asarray(Cjs_F, dtype=np.float64), (n_juncs,)).copy()
    )
    pcap_abs = (
        np.zeros((n_modes, n_juncs), dtype=np.float64)
        if p_cap is None
        else np.abs(np.asarray(p_cap, dtype=np.float64).reshape(n_modes, n_juncs))
    )

    Om, Pm, Pm_cap, Sm, Qm_coup, SOL, I_peak, V_peak, energies = (
        OrderedDict(),
        OrderedDict(),
        OrderedDict(),
        OrderedDict(),
        OrderedDict(),
        OrderedDict(),
        OrderedDict(),
        OrderedDict(),
        OrderedDict(),
    )
    for m in range(n_modes):
        omega = 2.0 * np.pi * float(freqs_arr[m]) * 1e9
        Om[m] = pd.Series({"freq_GHz": float(freqs_arr[m])}, dtype="float64")
        Pm[m] = pd.Series(
            {jn: float(pm_abs[m, j]) for j, jn in enumerate(jnames)}, dtype="float64"
        )
        Pm_cap[m] = pd.Series(
            {jn: float(pcap_abs[m, j]) for j, jn in enumerate(jnames)}, dtype="float64"
        )
        Sm[m] = pd.Series(
            {f"s_{jn}": int(sm_arr[m, j]) for j, jn in enumerate(jnames)}, dtype="int64"
        )
        i_row, v_row, qc_row = OrderedDict(), OrderedDict(), OrderedDict()
        for j, jn in enumerate(jnames):
            sgn = float(sm_arr[m, j])
            i_mag = (
                float(np.sqrt(2.0 * pm_abs[m, j] / l_arr[j])) if l_arr[j] > 0 else 0.0
            )
            i_row[jn] = sgn * i_mag
            v_row[jn] = sgn * omega * l_arr[j] * i_mag
            qc_row[f"Q_coupling_{jn}"] = float(q_arr[m])
        I_peak[m] = pd.Series(i_row, dtype="float64")
        V_peak[m] = pd.Series(v_row, dtype="float64")
        Qm_coup[m] = pd.Series(qc_row, dtype="float64")
        u_h = float(max(1.0 - float(np.sum(pm_abs[m])), 0.0))
        u_e = float(max(1.0 - float(np.sum(pcap_abs[m])), 0.0))
        energies[m] = {
            "U_E": u_e,
            "U_H": u_h,
            "U_tot_cap": 1.0,
            "U_tot_ind": 1.0,
            "U_norm": 1.0,
        }
        SOL[m] = pd.Series({"U_H": u_h, "U_E": u_e}, dtype="float64")

    vars_spec = variables or {}
    hfss_vars = pd.Series(
        {
            (str(k) if str(k).startswith("_") else f"_{k}"): v
            for k, v in vars_spec.items()
        },
        dtype="object",
    )
    var_res = {
        "Pm": pd.DataFrame(Pm).transpose(),
        "Pm_cap": pd.DataFrame(Pm_cap).transpose(),
        "Sm": pd.DataFrame(Sm).transpose(),
        "Om": pd.DataFrame(Om),
        "sols": pd.DataFrame(SOL).transpose(),
        "Qm_coupling": pd.DataFrame(Qm_coup).transpose(),
        "Ljs": pd.Series(
            {jn: float(l_arr[j]) for j, jn in enumerate(jnames)}, dtype="float64"
        ),
        "Cjs": pd.Series(
            {jn: float(c_arr[j]) for j, jn in enumerate(jnames)}, dtype="float64"
        ),
        "Qs": pd.Series({m: float(q_arr[m]) for m in range(n_modes)}, dtype="float64"),
        "freqs_hfss_GHz": pd.Series(
            {m: float(freqs_arr[m]) for m in range(n_modes)}, dtype="float64"
        ),
        "hfss_variables": hfss_vars,
        "modes": list(range(n_modes)),
        "I_peak": pd.Series(I_peak),
        "V_peak": pd.Series(V_peak),
        "ansys_energies": energies,
        "mesh": None,
        "convergence": None,
        "convergence_f_pass": None,
    }
    pinfo = {
        "project_name": "pyepr_arrays",
        "design_name": "pyepr_design",
        "junctions": {
            jn: {"Lj_henries": float(l_arr[j]), "Cj_farads": float(c_arr[j])}
            for j, jn in enumerate(jnames)
        },
        "ports": {},
        "mode_names": list(mode_names) if mode_names is not None else None,
        "options": {"method_calc_P_mj": "from_arrays"},
    }
    payload = {"project_info": pinfo, "results": {str(variation): var_res}}
    fd, tmp_path = tempfile.mkstemp(prefix="qm_epr_arrays_", suffix=".npz")
    try:
        with os.fdopen(fd, "wb") as handle:
            pickle.dump(payload, handle)
        qa = epr.QuantumAnalysis(tmp_path, do_print_info=do_print_info)
        if hasattr(qa, "results"):
            qa.results.data_dir = None
        return qa
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


class EPRanalysis(QAnalysis):
    """From an input eigenmode dataset, apply the Energy Participation Ratio analysis method.

    Default Setup:
        * junctions (Dict):
            * keys (str): Name of each Non-linear (Josephson) junction to consider in EPR
            * values (Dict):
                * Lj_variable (str): Name of renderer variable that specifies junction inductance.
                * Cj_variable (str): Name of renderer variable that specifies junction capacitance.
                * rect (str): Name of renderer rectangle on which the lumped boundary condition
                    is defined.
                * line (str): Name of renderer line spanning the length of rect
                    (voltage, orientation, ZPF).
        * dissipatives (Dict):
            * keys (str): Categories of dissipattives that can appear in the system. Possible keys
                are: 'dielectrics_bulk', 'dielectric_surfaces', 'resistive_surfaces', 'seams'.
            * values (list of str): Names of the shapes composing that dissipative.
        * cos_trunc (int): truncation of the cosine function
        * fock_trunc (int): truncation of the fock
        * sweep_variable (str): Variable to sweep during EPR

    Data Labels:
        * energy_elec (float): Name given to the current sweep.
        * energy_mag (float): Impedance matrix.
        * energy_elec_sub (float): Admittance matrix.

    """

    default_setup = Dict(
        junctions=Dict(jj=Dict(Lj_variable="Lj", Cj_variable="Cj", rect="", line="")),
        dissipatives=Dict(dielectrics_bulk=["main"]),
        cos_trunc=8,
        fock_trunc=7,
        sweep_variable="Lj",
    )

    default_solver_options = Dict(
        solver="auto",
        assignment="hungarian",
        use_full_cos=False,
        potential="cos",
    )
    """Default setup."""

    # supported labels for data generated from the simulation
    data_labels = ["energy_elec", "energy_mag", "energy_elec_sub"]
    """Default data labels."""

    # TODO: renderer_name should default to None. Need to create a set renderer method
    def __init__(self, design: "QDesign" = None, renderer_name: str = None):
        """Performs Energy Participation Ratio (EPR) analysis on a simulated or
        user-provided eigenmode matrix.

        Args:
            design (QDesign): Pointer to the main qiskit-metal design.
                Used to access the QRenderer. Defaults to None.
            renderer_name (str, optional): Which renderer to use. Valid entries: 'hfss'.
                Defaults to None.
        """
        # QAnalysis are expected to either run simulation or use pre-saved sim outputs
        # we use a Dict() to store the sim outputs previously saved. Its key names need
        # to match those found in the correspondent simulation class.
        self.sim = (
            Dict() if renderer_name is None else EigenmodeSim(design, renderer_name)
        )
        super().__init__()

    @property
    def energy_elec(self) -> float:
        """Getter

        Returns:
            float: Electric field energy stored in the system based on the eigenmode results.
        """
        return self.get_data("energy_elec")

    @energy_elec.setter
    def energy_elec(self, data: float):
        """Setter

        Args:
            data (float): Electric field energy stored in the system based on the eigenmode results.
        """
        if not isinstance(data, float):
            self.logger.warning(
                "Unsupported type %s. Only accepts float. Please try again.",
                {type(data)},
            )
            return
        self.set_data("energy_elec", data)

    @property
    def energy_mag(self) -> float:
        """Getter

        Returns:
            float: Magnetic field energy stored in the system based on the eigenmode results.
        """
        return self.get_data("energy_mag")

    @energy_mag.setter
    def energy_mag(self, data: float):
        """Setter

        Args:
            data (float): Magnetic field energy stored in the system based on the eigenmode results.
        """
        if not isinstance(data, float):
            self.logger.warning(
                "Unsupported type %s. Only accepts float. Please try again.",
                {type(data)},
            )
            return
        self.set_data("energy_mag", data)

    @property
    def energy_elec_sub(self) -> float:
        """Getter

        Returns:
            float: Electric field energy stored in the substrate based on the eigenmode results.
        """
        return self.get_data("energy_elec_sub")

    @energy_elec_sub.setter
    def energy_elec_sub(self, data: float):
        """Setter

        Args:
            data (float): Electric field energy stored in the substrate based
                on the eigenmode results.
        """
        if not isinstance(data, float):
            self.logger.warning(
                "Unsupported type %s. Only accepts float. Please try again.",
                {type(data)},
            )
            return
        self.set_data("energy_elec_sub", data)

    def run(self, *args, **kwargs):
        """Executes sequentially the system capacitance simulation and lom extraction executing
        the methods EigenmodeSim.run_sim(`*args`, `**kwargs`) and EPRanalysis.run_epr().
        For input parameter, see documentation for EigenmodeSim.run_sim().

        Returns:
            (dict): Pass numbers (keys) and respective energy participation ratio (values).
        """
        if isinstance(self.sim, EigenmodeSim):
            self.sim.run(*args, **kwargs)
        return self.run_epr()

    def run_epr(self, no_junctions=False, **kwargs):
        """Executes the epr analysis from the extracted eigenmode,
        and based on the setup values.
        """
        # wipe data from the previous run (if any)
        self.clear_data()

        if getattr(self.sim, "modes", None) is not None and (
            no_junctions or getattr(self.sim, "junction_epr", None) is not None
        ):
            import numpy as np

            modes = self.sim.modes
            jepr = getattr(self.sim, "junction_epr", None)
            n_modes = len(modes.freq_ghz)
            if jepr is not None:
                ljs_h = jepr.L
                p_signed = jepr.p
                cjs_f = jepr.C
                p_cap = jepr.p_cap
                j_names = jepr.junctions
            else:
                ljs_h = np.zeros(0, dtype=float)
                p_signed = np.zeros((n_modes, 0), dtype=float)
                cjs_f = None
                p_cap = None
                j_names = []
            return self.run_from_arrays(
                freqs_GHz=modes.freq_ghz,
                Ljs_H=ljs_h,
                p_signed=p_signed,
                Qs=modes.q,
                Cjs_F=cjs_f,
                p_cap=p_cap,
                junction_names=j_names,
                mode_names=list(range(n_modes)),
                no_junctions=no_junctions,
                **kwargs,
            )

        self.get_stored_energy(no_junctions)
        if not no_junctions:
            self.run_analysis()
            self.spectrum_analysis(self.setup.cos_trunc, self.setup.fock_trunc)
            try:
                self.report_hamiltonian(self.setup.sweep_variable)
            except AttributeError:
                self.logger.error(
                    "Please install a more recent version of pyEPR (>=0.8.5.3)"
                )

    def run_from_arrays(
        self,
        *,
        freqs_GHz,
        Ljs_H,
        p_signed,
        Qs=None,
        Cjs_F=None,
        p_cap=None,
        junction_names=None,
        mode_names=None,
        variables=None,
        cos_trunc=None,
        fock_trunc=None,
        solver=None,
        assignment=None,
        use_full_cos=None,
        potential=None,
        non_linear_potential=None,
        variation: str = "0",
        print_result: bool = False,
        no_junctions: bool = False,
        **kwargs,
    ):
        """Run solver-neutral EPR quantization via ``pyEPR.QuantumAnalysis.from_arrays``.

        Supports any eigenmode + junction participation arrays (for example from
        :class:`~qiskit_metal.analyses.simulation.results.Modes` and
        :class:`~qiskit_metal.analyses.simulation.results.JunctionEPR`) without
        requiring Ansys COM or HDF5 project files on disk.
        """
        import inspect
        import numpy as np

        try:
            import pyEPR as epr
        except ImportError as exc:
            raise ImportError(
                "EPRanalysis.run_from_arrays requires pyEPR-quantum. "
                "Install with: pip install 'quantum-metal[epr]'"
            ) from exc

        cos_trunc = self.setup.cos_trunc if cos_trunc is None else cos_trunc
        fock_trunc = self.setup.fock_trunc if fock_trunc is None else fock_trunc
        solver_name = self.setup.get("solver", "auto") if solver is None else solver
        if solver_name == "nd":
            solver_name = "auto"
        use_full = (
            bool(self.setup.get("use_full_cos", False))
            if use_full_cos is None
            else bool(use_full_cos)
        )
        pot = (
            non_linear_potential
            if non_linear_potential is not None
            else (potential if potential is not None else self.setup.get("potential"))
        )
        if isinstance(pot, str) and pot.lower() == "cos":
            pot = None

        freqs_arr = np.asarray(freqs_GHz, dtype=float)
        if fock_trunc is not None:
            self._warn_large_hilbert_space(
                fock_trunc, solver=solver_name, n_modes=len(freqs_arr)
            )

        qa = _build_quantum_analysis_from_arrays(
            epr,
            freqs_GHz=freqs_arr,
            Ljs_H=Ljs_H,
            p_signed=p_signed,
            Qs=Qs,
            Cjs_F=Cjs_F,
            p_cap=p_cap,
            junction_names=junction_names,
            mode_names=mode_names,
            variables=variables,
            variation=variation,
            do_print_info=bool(print_result),
        )
        self.quantum_analysis = qa
        if no_junctions:
            self.results = qa.results
            return qa.results

        supported = set(inspect.signature(qa.analyze_variation).parameters)
        eff_fock = fock_trunc
        if (
            eff_fock is not None
            and "solver" not in supported
            and isinstance(eff_fock, (tuple, list))
        ):
            eff_fock = int(max(eff_fock))

        raw_kwargs = {
            "cos_trunc": cos_trunc,
            "fock_trunc": eff_fock,
            "use_full_cos": use_full,
            "solver": solver_name,
            "non_linear_potential": pot,
            "print_result": bool(print_result),
        }
        if assignment is not None:
            raw_kwargs["assignment"] = assignment
        raw_kwargs.update(kwargs)
        call_kwargs = {k: v for k, v in raw_kwargs.items() if k in supported}

        res = qa.analyze_all_variations(**call_kwargs)
        self.results = res
        return res

    def save_hdf5(self, path, *, metadata: dict | None = None):
        """Export current EPR results to a versioned pyEPR HDF5 archive."""
        try:
            from pyEPR.io_hdf5 import save_epr_hdf5
        except ImportError as exc:
            raise ImportError(
                "EPRanalysis.save_hdf5 requires pyEPR[hdf5] / h5py."
            ) from exc

        res = getattr(self, "results", None)
        if res is None and getattr(self, "quantum_analysis", None) is not None:
            res = self.quantum_analysis.results
        if res is None:
            raise ValueError("No EPR results available to save. Run run_epr() first.")
        payload = {"project_info": metadata or {}, "results": res}
        return save_epr_hdf5(path, payload)

    def to_open_system(
        self,
        *,
        variation: str = "0",
        T_bath_mK: float = 20.0,
        fock_trunc: int | tuple[int, ...] = 5,
        cos_trunc: int = 8,
        use_full_cos: bool = True,
        as_qobj: bool = True,
        **kwargs,
    ):
        """Construct an open quantum system (Lindblad jump operators / rates) via pyEPR."""
        try:
            from pyEPR.calcs.open_system import build_open_system
        except ImportError as exc:
            raise ImportError(
                "EPRanalysis.to_open_system requires pyEPR. "
                "Install with: pip install 'quantum-metal[epr]'"
            ) from exc

        qa = getattr(self, "quantum_analysis", None)
        res = getattr(self, "results", None)
        if qa is None or res is None or variation not in res:
            raise ValueError(
                "No analyzed variation results found. Run run_from_arrays() or run_epr() first."
            )
        freqs_ghz = qa.freqs_hfss[variation].values
        ljs_h = qa.Ljs[variation].values
        phi_zpf = res[variation]["ZPF"]
        q_modes = (
            getattr(self.sim.modes, "q", None)
            if getattr(self, "sim", None) is not None and hasattr(self.sim, "modes")
            else None
        )
        if q_modes is not None and len(q_modes) != len(freqs_ghz):
            q_modes = None
        return build_open_system(
            freqs_ghz,
            ljs_h,
            phi_zpf,
            Q_modes=q_modes,
            T_bath_mK=T_bath_mK,
            fock_trunc=fock_trunc,
            use_full_cos=use_full_cos,
            cos_trunc=cos_trunc,
            as_qobj=as_qobj,
            **kwargs,
        )

    # TODO: all the epr methods should not use the renderer. Now they are forced to because of the
    #  pyEPR dependency from pinfo. pinfo however is Ansys specific and cannot be generalized as-is
    #  Therefore we need to eliminate pyEPR dependency on pinfo, or re-implement in qiskit-metal

    def epr_start(self, no_junctions=False):
        """
        Initialize epr package.
        """
        # pandas cannot handle Dict so need to convert Dict to dict
        system = dict()
        s = self.setup
        system["junctions"] = (
            {} if no_junctions else {k: dict(v) for (k, v) in s.junctions.items()}
        )
        system["dissipatives"] = dict(s.dissipatives)
        self.sim.renderer.epr_start(**system)
        return system

    def get_stored_energy(self, no_junctions=False):
        """Calculate the energy stored in the system based on the eigenmode results."""
        # execute EPR and energy extraction
        self.energy_elec, self.energy_elec_sub, self.energy_mag = (
            self.sim.renderer.epr_get_stored_energy(**self.epr_start(no_junctions))
        )

        # present a human-friendly output
        print(f"""
        energy_elec_all       = {self.energy_elec}
        energy_elec_substrate = {self.energy_elec_sub}
        EPR of substrate = {self.energy_elec_sub / self.energy_elec * 100:.1f}%

        energy_mag    = {self.energy_mag}
        energy_mag % of energy_elec_all  = {self.energy_mag / self.energy_elec * 100:.1f}%
        """)

    def run_analysis(self):
        """Short-cut to the same-name method found in renderers.ansys_renderer.py.
        Eventually, the analysis code needs to be only here, and the renderer method deprecated.
        """
        self.sim.renderer.epr_run_analysis()

    def spectrum_analysis(self, cos_trunc: int = 8, fock_trunc: int = 7):
        """Short-cut to the same-name method found in renderers.ansys_renderer.py.
        Eventually, the analysis code needs to be only here, and the renderer method deprecated.
        """
        self._warn_large_hilbert_space(
            fock_trunc, solver=self.setup.get("solver", "auto")
        )
        self.sim.renderer.epr_spectrum_analysis(cos_trunc, fock_trunc)

    # Dense Hilbert spaces above this size need several GB for the full
    # diagonalisation in pyEPR (16 bytes per complex entry).
    _LARGE_HILBERT_SPACE = 20_000
    _MATRIX_FREE_SOLVERS = frozenset(
        {
            "mpo",
            "dmrg",
            "lanczos",
            "lobpcg",
            "matrix_free",
            "schrieffer_wolff",
            "sw",
            "o1",
        }
    )

    def _warn_large_hilbert_space(
        self,
        fock_trunc,
        *,
        solver: str = "auto",
        n_modes: int | None = None,
    ):
        """Warn before a dense numerical diagonalisation that will need a lot of
        memory. Matrix-free / DMRG / perturbation solvers skip this check (#1018).
        """
        import math

        if str(solver).lower() in self._MATRIX_FREE_SOLVERS:
            return
        if n_modes is None:
            n_modes = getattr(getattr(self.sim, "setup", None), "n_modes", None)
        if isinstance(fock_trunc, (tuple, list)):
            states = math.prod(int(x) for x in fock_trunc)
            desc = " * ".join(str(x) for x in fock_trunc)
        elif hasattr(fock_trunc, "__iter__") and not isinstance(
            fock_trunc, (str, bytes)
        ):
            seq = [int(x) for x in fock_trunc]
            states = math.prod(seq)
            desc = " * ".join(str(x) for x in seq)
        elif isinstance(n_modes, int) and isinstance(fock_trunc, int):
            states = fock_trunc**n_modes
            desc = f"{fock_trunc}**{n_modes}"
        else:
            return
        if states > self._LARGE_HILBERT_SPACE:
            gb = states**2 * 16 / 1e9
            self.logger.warning(
                "Spectrum analysis: Hilbert space size %s = %d states; a "
                "dense matrix of that size needs about %.0f GB. If you run out of "
                "memory, lower setup.fock_trunc, use a matrix-free/MPO solver, "
                "or analyse a subset of modes.",
                desc,
                states,
                gb,
            )

    def report_hamiltonian(self, sweep_variable, numeric=True):
        """Short-cut to the same-name method found in renderers.ansys_renderer.py.
        Eventually, the analysis code needs to be only here, and the renderer method deprecated.
        """
        self.sim.renderer.epr_report_hamiltonian(sweep_variable, numeric)

    def get_frequencies(self):
        """Short-cut to the same-name method found in renderers.ansys_renderer.py.
        Eventually, the analysis code needs to be only here, and the renderer method deprecated.
        """
        system = self.epr_start(no_junctions=True)
        return self.sim.renderer.epr_get_frequencies(**system)

    def del_junction(self, name_junction="jj"):
        """Remove a junction from the dictionary setup.junctions

        Args:
            name_junction (str, optional): name of the junction to remove. Defaults to 'jj'.
        """
        if name_junction in self.setup.junctions:
            del self.setup.junctions[name_junction]

    def add_junction(
        self, name_junction="jj", lj_var="Lj", cj_var="Cj", rect="", line=""
    ):
        """Add a new junction for the EPR analysis

        Args:
            name_junction (str, optional): name of the junction. Defaults to "jj".
            Lj_var (str, optional): Name of the simulator variable referring to
                the inductance. Defaults to "Lj".
            Cj_var (str, optional): Name of the simulator variable referring to
                the capacitance. Defaults to 'Cj'.
            rect (str, optional): Name of the rectangle representing the junction
                in the simulation, as defined during rendering. Defaults to ''.
            line (str, optional): Name of the line representing the junction
                current flow in the simulation, as defined during rendering. Defaults to ''.
        """
        j_dic = self.setup.junctions
        if name_junction in j_dic:
            self.logger.warning(
                f"junction already defined. Overwriting {name_junction}"
            )

        j_dic[name_junction] = Dict(
            {"Lj_variable": lj_var, "Cj_variable": cj_var, "rect": rect, "line": line}
        )

    def load_simulation_data(self, data_name: str, data):
        """Load simulation data for the following analysis. This will override any data found

        Args:
            data_name (str): name of the variable
            data (Any): simulation output
        """
        self.sim[data_name] = data
