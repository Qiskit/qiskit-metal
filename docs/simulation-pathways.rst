.. _simulation-pathways:

===================
Simulation pathways
===================

A Quantum Metal design reaches an electromagnetic solver along one of several
paths. Which one to take depends on what you need to compute and what you can
install. The tutorials use all of them, often on the same kind of device, so a
result from one path can be checked against another.

.. grid:: 1 2 4 4
    :gutter: 3
    :class-container: qm-cards-img

    .. grid-item-card:: Ansys HFSS / Q3D
        :img-top: _static/workflow/eigenmode-field.png
        :link: p4-ansys
        :link-type: ref
        :class-card: sd-shadow-sm

        Eigenmodes, EPR, S-parameters and LOM. Needs a license.

    .. grid-item-card:: gmsh + ElmerFEM
        :img-top: _static/gallery/eigenfield_qubit_mode.png
        :link: tut/4-Analysis/4.19-Analyze-a-transmon-using-ElmerFEM
        :link-type: doc
        :class-card: sd-shadow-sm

        Open-source capacitance matrices for the LOM.

    .. grid-item-card:: gmsh + scikit-fem
        :img-top: _static/gallery/eigenfield_resonator_mode.png
        :link: tut/4-Analysis/4.43-Mesh-and-solve-the-10x10-processor
        :link-type: doc
        :class-card: sd-shadow-sm

        Pure-Python eigenmodes and couplings. Only ``pip``.

    .. grid-item-card:: Palace
        :img-top: _static/home/methods.webp
        :link: https://github.com/sqdlab/SQDMetal
        :class-card: sd-shadow-sm

        Large full-wave models on clusters, through SQDMetal. Not built in yet.


What each computes and needs
============================

.. list-table::
   :header-rows: 1
   :widths: 22 46 32

   * - Pathway
     - Computes
     - Install
   * - **Ansys HFSS / Q3D** (commercial)
     - eigenmodes and energy participation (EPR); driven S/Z/Y parameters;
       capacitance matrices for the lumped-oscillator model (LOM)
     - Ansys Electronics Desktop with a license; ``pip install
       "quantum-metal[ansys]"``
   * - **gmsh + ElmerFEM** (open source)
     - capacitance matrices (electrostatics) for LOM
     - ``pip install "quantum-metal[mesh]"`` plus the ElmerFEM binaries
       (``ElmerGrid``, ``ElmerSolver`` on ``PATH``; see
       ``README_Open_FEM_Stack.md`` in the repository)
   * - **gmsh + scikit-fem** (open source, pure Python)
     - eigenmodes with lumped junction inductors; EPR, avoided-crossing,
       induced-EMF and impedance-matrix couplings; port impedance matrices;
       capacitance matrices
     - ``pip install "quantum-metal[skfem]" pymetis``
       (``pymetis`` is required only for 4.46)
   * - **AWS Palace via SQDMetal** (open source)
     - eigenmodes, capacitance, driven and inductance studies on MPI;
       lumped and wave ports, EPR
     - `SQDMetal <https://github.com/sqdlab/SQDMetal>`_ (from GitHub) and
       the Palace solver (MPI binary: build from source or a container).
       `pypalace <https://pypalace.readthedocs.io/>`_ is another Palace
       toolkit with a Quantum Metal gmsh export.

Backend capability matrix
=========================

Generated automatically at docs build time from the active backend
capability registry (``qiskit_metal.analyses.simulation.capabilities``):

.. {{ QM_CAPABILITY_TABLE_ANCHOR }}

{{ QM_CAPABILITY_TABLE }}

Where each lives in Quantum Metal
=================================

.. list-table::
   :header-rows: 1
   :widths: 22 46 32

   * - Pathway
     - API
     - Tutorials
   * - **Ansys HFSS / Q3D**
     - Renderers :doc:`QHFSSRenderer <apidocs/qiskit_metal.renderers.QHFSSRenderer>`,
       :doc:`QQ3DRenderer <apidocs/qiskit_metal.renderers.QQ3DRenderer>` and the
       pyaedt versions :doc:`QHFSSEigenmodePyaedt <apidocs/qiskit_metal.renderers.QHFSSEigenmodePyaedt>`,
       :doc:`QQ3DPyaedt <apidocs/qiskit_metal.renderers.QQ3DPyaedt>`.
       Simulations :doc:`EigenmodeSim <apidocs/qiskit_metal.analyses.EigenmodeSim>`,
       :doc:`LumpedElementsSim <apidocs/qiskit_metal.analyses.LumpedElementsSim>`,
       :doc:`ScatteringImpedanceSim <apidocs/qiskit_metal.analyses.ScatteringImpedanceSim>`.
       Quantization :doc:`LOManalysis <apidocs/qiskit_metal.analyses.LOManalysis>`,
       :doc:`EPRanalysis <apidocs/qiskit_metal.analyses.EPRanalysis>`.
     - :doc:`3.3 <tut/3-Renderers/3.3-Render-your-design-to-Ansys>`;
       :ref:`Part 4, Ansys <p4-ansys>`;
       :doc:`A.4 <circuit-examples/full-design-flow-examples/A.4-Full-chip-design>`
   * - **gmsh + ElmerFEM**
     - :doc:`QGmshRenderer <apidocs/qiskit_metal.renderers.QGmshRenderer>`,
       :ref:`QElmerRenderer <api-open-source-solvers>`
     - :doc:`3.5 <tut/3-Renderers/3.5-Render-your-design-to-Gmsh>`;
       :doc:`4.19 <tut/4-Analysis/4.19-Analyze-a-transmon-using-ElmerFEM>`;
       :doc:`A.4 <circuit-examples/full-design-flow-examples/A.4-Full-chip-design>`;
       :doc:`the two-qubit cell of the 17-qubit chip <circuit-examples/F.Small-quantum-chips/54-Wallraff_TwoQubit_Cell_Mesh>`
   * - **gmsh + scikit-fem**
     - :doc:`qiskit_metal.analyses.fem <apidocs/open-source-solvers>` (the
       solver; not yet a renderer) and ``qiskit_metal.analyses.em.package_modes``
       (the analytic models)
     - :doc:`4.41 <tut/4-Analysis/4.41-The-package-mode-on-paper>` to
       :doc:`4.46 <tut/4-Analysis/4.46-Beyond-the-dipole-multipoles-and-magnetic-coupling>`;
       :ref:`Part 4, open source <p4-open-source>`
   * - **AWS Palace via SQDMetal**
     - none yet: SQDMetal takes a ``QDesign`` directly. A native
       ``renderer_name="palace"`` path is being designed; see the RFC in
       `sqdlab/SQDMetal#67 <https://github.com/sqdlab/SQDMetal/issues/67>`_
     - none yet

Choosing a path
===============

- **Eigenmodes, EPR, S-parameters, and an Ansys license**: HFSS, the most
  complete path in Quantum Metal today.
- **Capacitance and LOM without a license**: ElmerFEM for larger models (it
  runs in parallel and supports higher-order elements); the scikit-fem solver
  for small ones or where installing binaries is not possible.
- **Eigenmodes and couplings without a license**: the scikit-fem solver, for
  cells and arrays of simple qubits. Tutorials :doc:`4.43 <tut/4-Analysis/4.43-Mesh-and-solve-the-10x10-processor>` to :doc:`4.46 <tut/4-Analysis/4.46-Beyond-the-dipole-multipoles-and-magnetic-coupling>` reproduce a published
  HFSS study of a 10 × 10 transmon array to within a few percent.
- **Large full-wave models, wave ports, losses, clusters**: Palace, through
  SQDMetal today; natively once the integration above lands.
- **Teaching, Colab, continuous integration**: the scikit-fem solver needs
  only ``pip``.

What the open-source paths do not do yet
========================================

- ElmerFEM is connected for electrostatics only; its eigenmode and
  electromagnetic-wave solvers are not wired into Quantum Metal yet.
- The scikit-fem solver uses lowest-order elements and zero-thickness metal,
  handles metal islands and junction lines but not ground planes with
  cutouts or CPWs, and runs in one process (up to about a million unknowns).
- Neither has wave ports or losses (Palace does).

Plans
=====

The roadmap sections "Open FEM stack" and "Solver backends" describe how these
paths are meant to meet in Quantum Metal: shared, solver-neutral abstractions
in core (ports, mesh-size control, named physical groups, boundary
conditions, net naming, and a declared list of what each backend supports)
that ElmerFEM, the scikit-fem solver, Palace and — in principle — Ansys all
read, reached from the same simulation classes by renderer name; and how
solver results are tested. The
Palace design is discussed in
`sqdlab/SQDMetal#67 <https://github.com/sqdlab/SQDMetal/issues/67>`_. Design
notes for the scikit-fem solver: ``docs/architecture/open_fem_scikit_fem.md``
in the repository.
