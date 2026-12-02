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

# Configuration file for the Sphinx documentation builder.
#
# This file does only contain a selection of the most common options. For a
# full list see the documentation:
# http://www.sphinx-doc.org/en/master/config

# -- Path setup --------------------------------------------------------------

# If extensions (or modules to document with autodoc) are in another directory,
# add these directories to sys.path here. If the directory is relative to the
# documentation root, use os.path.abspath to make it absolute, like shown here.
#
import os
from html import escape as html_escape

# Let Metal know we are building the docs.
# Environment variables are per-process, not global
os.environ["QISKIT_METAL_DOCS_BUILD"] = "1"

# In docs-build mode, ``renderers/__init__.py`` imports the Qt-coupled
# ``mpl_canvas`` module, which transitively  pulls
# ``matplotlib.backends.backend_qt5agg``. Without a hint, matplotlib's
# qt_compat probes for PyQt5 / PySide2 and fails on environments
# (RTD, Colab) that only have PySide6 — the project's actual Qt
# binding. Telling matplotlib to use PySide6 makes the legacy
# qt5agg alias resolve to the modern Qt-agnostic backend_qtagg.
os.environ.setdefault("QT_API", "pyside6")


# Pre-mock heavy / native-extension dependencies BEFORE importing
# qiskit_metal. As of v0.7.0 the docs tox env installs only the
# lite package — PySide6, pyaedt, pyEPR, gmsh, qdarkstyle, IPython
# are not on disk. ``autodoc_mock_imports`` (set further down) only
# kicks in for autodoc's cross-reference walk; it does not protect
# THIS file's own ``import qiskit_metal`` below, which transitively
# touches ``mpl_canvas`` → ``matplotlib.backends.backend_qt5agg`` →
# ``from PySide6 import ...`` and various ``_gui/`` widgets that
# subclass ``QTableView`` etc.
#
# Use sphinx's own ``_MockObject`` (rather than ``unittest.mock.
# MagicMock``) because the former handles being used as a class
# base — Python's ``MagicMock`` triggers ``TypeError: metaclass
# conflict`` when two mocked classes are listed as bases.
import sys
from sphinx.ext.autodoc.mock import _MockModule

_MOCKED_MODULES = [
    "PySide6",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "qdarkstyle",
    "gmsh",
    "pyEPR",
    "pyaedt",
    "ansys",
    "ansys.aedt",
    "ansys.aedt.core",
    "IPython",
    "IPython.core",
    "IPython.core.magic",
    "IPython.display",
    "matplotlib.backends.backend_qt5agg",
    "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.qt_compat",
]
for _mod in _MOCKED_MODULES:
    sys.modules.setdefault(_mod, _MockModule(_mod))


import qiskit_metal
import qiskit_sphinx_theme

# Learning paths (data module next to this file).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qm_paths
import qm_showcase

"""
Sphinx documentation builder
"""

# The short X.Y version
version = qiskit_metal.__version__
# The full version, including alpha/beta/rc tags
release = qiskit_metal.__version__

rst_prolog = f"""
.. |version| replace:: {release}

.. role:: rc
.. role:: mpltype

"""

# Archived notebooks: docname -> (reason, replacement as RST). They keep their
# URLs and are listed on ``archive.rst``; ``nbsphinx_prolog`` shows a banner.
qm_archived = {
    "tut/quick-topics/Testing-QComponents-for-overlap-and-collisions": (
        "It is deprecated in favor of ``qiskit_metal.validation``.",
        ":doc:`2.24 Design rule checking </tut/2-From-components-to-chip/2.24-Design-rule-checking>`",
    ),
    "tut/4-Analysis/4.33-Transmon-analytics": (
        "It plots the same eigenvalue figure as 4.32.",
        ":doc:`4.32 </tut/4-Analysis/4.32-Transmon-analytics-HCPB>`",
    ),
    "circuit-examples/full-design-flow-examples/A.5-Launch-video-example": (
        "It follows the same Ansys LOM/EPR pattern as A.7.",
        ":doc:`A.7 </circuit-examples/full-design-flow-examples/A.7-IMS-2022-workshop>`",
    ),
    "circuit-examples/full-design-flow-examples/A.6-Hackathon-exercise-South-Korea-2020": (
        "It follows the same pattern as A.7.",
        ":doc:`A.7 </circuit-examples/full-design-flow-examples/A.7-IMS-2022-workshop>`",
    ),
    "circuit-examples/F.Small-quantum-chips/51-Four_qubit_chip": (
        "It covers the same four-qubit layout as A.3 and 2.21.",
        ":doc:`A.3 </tut/full-design-examples/A.3-Four-qubit-multiplexed-readout>`",
    ),
    "circuit-examples/A.Qubits/07-Transmon_floating_cl": (
        "It demonstrates the same class as the Charge Line example.",
        ":doc:`Charge Line </circuit-examples/E.Input-output-coupling/43-TransmonPocketCL>`",
    ),
    "tut/quick-topics/Opening-documentation": (
        "Its content is in the FAQ.",
        ":ref:`FAQ <docs>`",
    ),
}

# docname -> RST lines for the "Learning path" box, from ``qm_paths.py``.
qm_paths_by_doc = qm_paths.by_doc()

nbsphinx_prolog = """
{% set docname = env.doc2path(env.docname, base=None) %}

{% if env.docname in env.config.qm_archived %}
{% set archived = env.config.qm_archived[env.docname] %}
.. admonition:: Archived notebook

    {{ archived[0] }} Use {{ archived[1] }} instead.
    This page is kept at its URL and is not part of the
    :doc:`learning path </tut/index>`; see :doc:`/archive`.
{% endif %}

{% set path_lines = env.config.qm_paths_by_doc.get(env.docname, []) %}
{% if path_lines %}
.. admonition:: Learning path

{% for line in path_lines %}
    - {{ line }}
{% endfor %}
{% endif %}

.. only:: html

    .. role:: raw-html(raw)
        :format: html

    .. note::
        This page was generated from `{{ docname }}`__.

    __ https://github.com/Qiskit/qiskit-metal/blob/main/docs/{{ docname }}
"""

# This is added to the end of each rendered notebook html
nbsphinx_epilog = """
{% set docname = env.doc2path(env.docname, base=None) %}
.. only:: html

    .. role:: raw-html(raw)
        :format: html

    .. raw:: html

        <!--qm-nb-nav-->

    .. raw:: html

        <br><br>
        <h3>For more information, review the <b>Introduction to Quantum Computing and Quantum Hardware</b> lectures below</h3>
        <div style="border:solid 1 px #990000;">
        <table>
        <tr><td><ul><li>Superconducting Qubits I: Quantizing a Harmonic Oscillator, Josephson Junctions Part 1</ul></td>
        <td width="15%"><a href="https://www.youtube.com/watch?v=eZJjQGu85Ps&list=PLOFEBzvs-VvrXTMy5Y2IqmSaUjfnhvBHR">Lecture Video</a></td>
        <td width="15%"><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/lectures/introqcqh-lecture-notes-6.pdf?raw=true">Lecture Notes</a></td>
        <td width="5%"><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/labs/introqcqh-lab-6.zip?raw=true">Lab</a></td></tr>
        <tr><td><ul><li>Superconducting Qubits I: Quantizing a Harmonic Oscillator, Josephson Junctions Part 2</ul></td>
        <td><a href="https://www.youtube.com/watch?v=SDiiFOham6Y&list=PLOFEBzvs-VvrXTMy5Y2IqmSaUjfnhvBHR">Lecture Video</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/lectures/introqcqh-lecture-notes-6.pdf?raw=true">Lecture Notes</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/labs/introqcqh-lab-6.zip?raw=true">Lab</a></td></tr>
        <tr><td><ul><li>Superconducting Qubits I: Quantizing a Harmonic Oscillator, Josephson Junctions Part 3</ul></td>
        <td><a href="https://www.youtube.com/watch?v=hGBAz63NIH8&list=PLOFEBzvs-VvrXTMy5Y2IqmSaUjfnhvBHR">Lecture Video</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/lectures/introqcqh-lecture-notes-6.pdf?raw=true">Lecture Notes</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/labs/introqcqh-lab-6.zip?raw=true">Lab</a></td></tr>
        <tr><td><ul><li>Superconducting Qubits II: Circuit Quantum Electrodynamics, Readout and Calibration Methods Part 1</ul></td>
        <td><a href="https://www.youtube.com/watch?v=dmYnfGo-8eM&list=PLOFEBzvs-VvrXTMy5Y2IqmSaUjfnhvBHR">Lecture Video</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/lectures/introqcqh-lecture-notes-7.pdf?raw=true">Lecture Notes</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/labs/introqcqh-lab-7.zip?raw=true">Lab</a></td></tr>
        <tr><td><ul><li>Superconducting Qubits II: Circuit Quantum Electrodynamics, Readout and Calibration Methods Part 2</ul></td>
        <td><a href="https://www.youtube.com/watch?v=jUPAeOoZpEU&list=PLOFEBzvs-VvrXTMy5Y2IqmSaUjfnhvBHR">Lecture Video</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/lectures/introqcqh-lecture-notes-7.pdf?raw=true">Lecture Notes</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/labs/introqcqh-lab-7.zip?raw=true">Lab</a></td></tr>
        <tr><td><ul><li>Superconducting Qubits II: Circuit Quantum Electrodynamics, Readout and Calibration Methods Part 3</ul></td>
        <td><a href="https://www.youtube.com/watch?v=_IpCwMvc0dA&list=PLOFEBzvs-VvrXTMy5Y2IqmSaUjfnhvBHR">Lecture Video</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/lectures/introqcqh-lecture-notes-7.pdf?raw=true">Lecture Notes</a></td>
        <td><a href="https://github.com/qiskit-community/intro-to-quantum-computing-and-quantum-hardware/blob/master/labs/introqcqh-lab-7.zip?raw=true">Lab</a></td></tr></table>
        </div>

"""

# -- Project information -----------------------------------------------------
project = "Quantum Metal"  # {version}
copyright = "Quantum Metal Community; 2019-2026 Qiskit Development Team"
author = qiskit_metal.__author__
# -- General configuration ---------------------------------------------------

extensions = [
    "sphinx.ext.napoleon",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.mathjax",
    "sphinx.ext.viewcode",
    "sphinx.ext.extlinks",
    "nbsphinx",
    "qiskit_sphinx_theme",
    "sphinx_design",
    # Renders ``.. mermaid::`` directives in RST + mermaid code fences
    # in nbsphinx-rendered notebooks. Used for the architecture and
    # design-flow diagrams in contributor-guide.rst and tutorial 1.1.
    "sphinxcontrib.mermaid",
    # Parses Markdown so RST pages can ``.. include::`` ``.md`` files
    # via ``:parser: myst_parser.sphinx_``. Currently used by
    # ``docs/roadmap.rst`` to render the repo-root ``ROADMAP.md`` inline
    # without duplicating it.
    "myst_parser",
]

# --- Mermaid --------------------------------------------------------------
# Render mermaid as inline SVG; light theme matches the rest of the docs.
mermaid_output_format = "raw"
mermaid_init_js = "mermaid.initialize({startOnLoad:true, theme:'default'});"

# Intersphinx — resolve cross-references to external project docs so that
# type annotations like ``logging.Logger`` and ``matplotlib.figure.Figure``
# in docstrings become hyperlinks instead of "unresolved reference"
# warnings. Without this, bare names like ``logger`` and ``figure`` in
# Napoleon-style docstrings get resolved against every ``logger`` /
# ``figure`` attribute in our own codebase, causing the "more than one
# target found" ambiguity warnings that previously flooded the build.
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "matplotlib": ("https://matplotlib.org/stable/", None),
    "numpy": ("https://numpy.org/doc/stable/", None),
    "pandas": ("https://pandas.pydata.org/docs/", None),
}

# When autodoc encounters a bare type name in a docstring that matches an
# attribute on many of our classes (``logger``, ``figure``, ...), Sphinx
# emits "more than one target found for cross-reference" warnings. The
# real fix is in the docstrings themselves (use qualified types like
# ``logging.Logger`` or ``matplotlib.figure.Figure``), but this list
# keeps stragglers from breaking builds and matches the patterns that
# have shown up historically.
nitpick_ignore = [
    ("py:attr", "logger"),
    ("py:attr", "figure"),
    ("py:class", "logger"),
    ("py:class", "figure"),
]

# Suppress specific warning categories that are unavoidable trade-offs:
#
# - ``toc.not_included``: the ``docs/apidocs/qiskit_metal.analyses.*.rst``
#   stubs are not toctreed (see comment block in ``docs/apidocs/analyses.rst``
#   for the rationale — adding a toctree there would re-document each class
#   via two paths and trigger 600+ ``duplicate object description`` warnings).
#   Re-classify these stubs as orphans by suppressing the warning instead.
# - ``misc.highlighting_failure``: occasional Pygments hiccups on
#   notebook code that has unicode quirks; harmless.

html_static_path = ["_static"]
html_css_files = ["qm-gallery.css"]
html_js_files = ["qm-hero.js"]
templates_path = ["_templates"]

exclude_patterns = [
    "_build",
    "build",
    "**.ipynb_checkpoints",
    "_utility",  # '*.ipynb',
    "_archive",  # archived configs / configs kept for revival
    "stubs/**",  # autosummary stub files are generated but not included in any toctree
    "**/resources/**",  # data and helper files that notebooks load, not pages
    # Developer notes, read on GitHub (not in any toctree):
    "NEW_DEVELOPER_SETUP.md",
    "dev_notes.md",
    "docstring_cheat_sheet.md",
    "architecture/**",
]

nbsphinx_execute_arguments = [
    "--InlineBackend.figure_formats={'svg', 'pdf'}",
    "--InlineBackend.rc={'figure.dpi': 96}",
]

nbsphinx_execute = os.getenv("QISKIT_DOCS_BUILD_TUTORIALS", "never")

# The "ipython3" Pygments lexer that nbsphinx emits for code cells is
# registered by the ``ipython`` package — see the ``ipython`` entry in
# pyproject.toml's ``[dependency-groups] docs`` for the reason.

# Let Sphinx/nbsphinx choose the appropriate parser for each suffix.
# source_suffix = ['.rst', '.ipynb']
source_suffix = {".rst": "restructuredtext"}

suppress_warnings = [
    "ref.ref",
    # sphinxcontrib-mermaid renders ``mermaid`` code fences in
    # nbsphinx-rendered notebooks as inline SVG via JS at page-load,
    # but nbsphinx still hands the block to Pygments for syntax
    # highlighting first. Pygments has no ``mermaid`` lexer; the block
    # falls back to plaintext and emits this warning. The diagram
    # itself renders correctly — only the (unused) highlighter chokes.
    "misc.highlighting_failure",
    # nbsphinx prints a one-off "nbsphinx_widgets_path not given and
    # ipywidgets module unavailable" notice when the docs env doesn't
    # have ipywidgets pinned. None of the rendered notebooks use widget
    # output, so this is informational noise.
    "nbsphinx.ipywidgets",
]


# --- Auto-generate qlibrary thumbnails + gallery RST at build start ------
# Single source of truth for QComponent thumbnails lives at
# ``src/qiskit_metal/_gui/_imgs/components/`` (referenced by the desktop
# Qt MetalGUI at runtime). Two destinations need their own copy:
#   1. ``docs/apidocs/*.png`` — autodoc resolves ``.. image::`` directives
#      in class docstrings relative to the per-class .rst file's dir.
#   2. ``docs/images/qlibrary/*.png`` — the visual QComponent gallery on
#      the docs site references thumbnails from this folder.
#
# Both destinations + ``docs/qcomponents-gallery.rst`` are regenerated
# at build start (Sphinx ``builder-inited`` event) and are gitignored —
# this keeps the repo free of 100 duplicate PNGs that would otherwise
# double-commit on every thumbnail refresh.
def _regenerate_qlibrary_assets(app):
    """Run the gallery generator + sync scaffold PNGs into docs/apidocs/."""
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    import os

    repo_root = Path(app.srcdir).parent
    gallery_script = repo_root / "_dev" / "generate_qcomponent_gallery.py"
    if gallery_script.is_file():
        # Force the headless flag + quiet onboarding banner in the
        # subprocess. tox + Sphinx may not pass arbitrary env vars
        # through; setting them explicitly here keeps the gallery
        # generator off the desktop-GUI / Qt import path.
        # IMPORTANT: drop ``QISKIT_METAL_DOCS_BUILD`` from the
        # subprocess env. With that flag set, ``qiskit_metal``'s
        # ``renderers/__init__.py`` eagerly imports Qt-tainted modules
        # (matplotlib's qt5agg backend, PySide6) so Sphinx autodoc can
        # walk them via ``autodoc_mock_imports``. The gallery script
        # doesn't need autodoc; it walks ``qlibrary/`` via
        # ``importlib``, and without the flag the import path stays
        # lazy and PySide6-free.
        env = {k: v for k, v in os.environ.items() if k != "QISKIT_METAL_DOCS_BUILD"}
        env["QISKIT_METAL_HEADLESS"] = "1"
        env["QISKIT_METAL_HEADLESS_QUIET"] = "1"
        try:
            subprocess.run(
                [sys.executable, str(gallery_script), "--write"],
                cwd=str(repo_root),
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
        except subprocess.CalledProcessError as exc:
            from sphinx.util import logging as _sphinx_logging

            _sphinx_logging.getLogger(__name__).warning(
                "generate_qcomponent_gallery.py failed (returncode %d)\n"
                "stdout:\n%s\nstderr:\n%s",
                exc.returncode,
                exc.stdout or "",
                exc.stderr or "",
            )

    # Sync scaffold icons (core/, user_components/) that the gallery
    # generator skips — they're not catalog components but their class
    # docstrings still reference an ``.. image::`` filename.
    src_imgs = repo_root / "src" / "qiskit_metal" / "_gui" / "_imgs" / "components"
    dst_apidocs = repo_root / "docs" / "apidocs"
    if src_imgs.is_dir() and dst_apidocs.is_dir():
        for png in src_imgs.glob("*.png"):
            target = dst_apidocs / png.name
            if not target.exists() or target.stat().st_mtime < png.stat().st_mtime:
                shutil.copyfile(png, target)


def _fill_choose_your_path(app, docname, source):
    """Replace the ``{{ QM_PATHS }}`` token with the generated path sections."""
    if docname == "choose-your-path":
        source[0] = source[0].replace("{{ QM_PATHS }}", qm_paths.page_body())


def _fill_home_showcase(app, docname, source):
    """Fill the community-image strip of the home page (empty without gallery data)."""
    if docname == "index":
        strip = qm_showcase.fabricated_rst(limit=4)
        strip = "\n".join("   " + ln if ln else ln for ln in strip.splitlines())
        source[0] = source[0].replace("{{ QM_FABRICATED:4 }}", strip)


def _fill_showcase(app, docname, source):
    """Fill the papers lists and the fabricated-device gallery of ``built-with-metal``."""
    if docname == "built-with-metal":
        text = source[0]
        for sel in qm_showcase.SELECTIONS:
            text = text.replace("{{ QM_PAPERS:%s }}" % sel, qm_showcase.papers_rst(sel))
        text = text.replace("{{ QM_FABRICATED }}", qm_showcase.fabricated_rst())
        source[0] = text


def _fill_capability_table(app, docname, source):
    """Render the solver-backend capability table from the code registry."""
    if docname == "simulation-pathways":
        marker = "{{ QM_CAPABILITY_TABLE }}"
        if marker in source[0]:
            from qiskit_metal.analyses.simulation.capabilities import capability_table

            source[0] = source[0].replace(marker, capability_table("rst"))


def _touch_icon(app, pagename, templatename, context, doctree):
    """Link the home-screen icon (the favicon itself is ``html_favicon``)."""
    link = (
        '<link rel="apple-touch-icon" '
        f'href="{context["pathto"]("_static/apple-touch-icon.png", 1)}">'
    )
    context["metatags"] = context.get("metatags", "") + link


def _nb_nav(app, pagename, templatename, context, doctree):
    """Add a full-width "Next" button and an "Examples" button to notebook pages.

    The next page is the one that follows in the toctree order (the same order
    as the theme's previous/next links). A target outside the tutorials and
    examples falls back to the parent page.
    """
    env = app.env
    marker = "<!--qm-nb-nav-->"
    body = context.get("body", "")
    if marker not in body or pagename in env.config.qm_archived:
        return
    parent, _prev, nxt = env.collect_relations().get(pagename, (None, None, None))
    examples = "circuit-examples/index"

    def allowed(doc):
        if doc is None or doc == "tut/index":
            return False
        return (
            doc == examples
            or doc.startswith("tut/")
            or os.fspath(env.doc2path(doc)).endswith(".ipynb")
        )

    def title(doc):
        return env.titles[doc].astext()

    def href(doc):
        return app.builder.get_relative_uri(pagename, doc)

    buttons = []
    if allowed(nxt):
        buttons.append(
            f'<a class="qm-nb-next" href="{href(nxt)}">Next: {html_escape(title(nxt))}</a>'
        )
    elif parent:
        buttons.append(
            f'<a class="qm-nb-next" href="{href(parent)}">Back to {html_escape(title(parent))}</a>'
        )
    if nxt != examples and not (not allowed(nxt) and parent == examples):
        buttons.append(
            f'<a class="qm-nb-examples" href="{href(examples)}">Examples</a>'
        )
    nav = '<div class="qm-nb-nav">' + "".join(buttons) + "</div>"
    context["body"] = body.replace(marker, nav, 1)


def _check_paths(app):
    qm_paths.check(app.srcdir)


def setup(app):
    app.add_config_value("qm_archived", {}, "env")
    app.add_config_value("qm_paths_by_doc", {}, "env")
    app.connect("builder-inited", _check_paths)
    app.connect("source-read", _fill_choose_your_path)
    app.connect("source-read", _fill_showcase)
    app.connect("source-read", _fill_capability_table)
    app.connect("source-read", _fill_home_showcase)
    app.connect("html-page-context", _nb_nav)
    app.connect("html-page-context", _touch_icon)
    app.connect("builder-inited", _regenerate_qlibrary_assets)


nbsphinx_thumbnails = {
    "tut/quick-topics/Opening-documentation": "_static/qt-open-docs.png",
    "tut/4-Analysis/4.31-Plot-quantum-oscillator-wavefunction": "_static/4-31-plotting-wavefunction.png",
    "tut/4-Analysis/4.32-Transmon-analytics-HCPB": "_static/4-32-transmon-hcpb.png",
    "tut/4-Analysis/4.33-Transmon-analytics": "_static/4-33-transmon-analytics.png",
    "tut/4-Analysis/4.34-Transmon-qubit-CPB-hamiltonian-charge-basis": "_static/4-34-transmon-cpb.png",
    "tut/4-Analysis/4.15-CPW-kappa-calculation": "_static/4-15-kappa-calc.png",
}

# -----------------------------------------------------------------------------
# Autosummary
# -----------------------------------------------------------------------------
autosummary_generate = True

# -----------------------------------------------------------------------------
# Autodoc
# -----------------------------------------------------------------------------

autodoc_default_options = {
    "inherited-members": None,
}

autoclass_content = "both"

# If true, figures, tables and code-blocks are automatically numbered if they
# have a caption.
numfig = True

# Mock heavy/external modules so autodoc does not pull in their docstrings
# (e.g., matplotlib roles that are not defined in our docs build).
#
# As of v0.7.0 the docs tox env installs only the base/lite package
# (no [full] extras). The heavies below are not on disk during a docs
# build; mocking them keeps autodoc's cross-reference walk from blowing
# up when it follows type hints into Qt / pyEPR / pyaedt / gmsh /
# IPython symbols. With these mocks in place, the renderer modules can
# import cleanly under autodoc even though their native libs are absent.
autodoc_mock_imports = [
    "matplotlib",
    "PySide6",
    "qdarkstyle",
    "pyEPR",
    "pyaedt",
    "ansys",  # ansys.aedt.core etc.
    "gmsh",
    "IPython",  # Jupyter-environment only; lazified in display.py
]

# A dictionary mapping 'figure', 'table', 'code-block' and 'section' to
# strings that are used for format of figure numbers. As a special character,
# %s will be replaced to figure number.
numfig_format = {"table": "Table %s"}
# The language for content autogenerated by Sphinx. Refer to documentation
# for a list of supported languages.
#
# This is also used if you do content translation via gettext catalogs.
# Usually you set "language" from the command line for these cases.
language = "en"

# A boolean that decides whether module names are prepended to all object names
# (for object types where a “module” of some kind is defined), e.g. for
# py:function directives.
add_module_names = False

# A list of prefixes that are ignored for sorting the Python module index
# (e.g., if this is set to ['foo.'], then foo.bar is shown under B, not F).
# This can be handy if you document a project that consists of a single
# package. Works only for the HTML builder currently.
modindex_common_prefix = ["qiskit_metal."]

# -- Configuration for extlinks extension ------------------------------------
# Refer to https://www.sphinx-doc.org/en/master/usage/extensions/extlinks.html

# -- Options for HTML output -------------------------------------------------

html_theme = "qiskit-ecosystem"
html_title = f"{project} {release}"
# The icon is the Bloch-sphere mark from the GUI (``_gui/_imgs/metal_logo.png``).
html_favicon = "_static/favicon.ico"

html_last_updated_fmt = "%Y/%m/%d"
