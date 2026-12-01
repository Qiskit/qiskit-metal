# Decision log

> **Before adding an entry — this file is public.** It is committed,
> searchable, and permanent, like every other file in the repo. Write only
> what you would be comfortable seeing quoted, out of context, by someone
> outside the project.
>
> Record **technical facts and the reasoning behind them**. Leave out:
>
> - strategy, positioning, roadmap intent, or anything about adoption,
>   competitors, or other projects beyond neutral technical fact;
> - commentary about people — contributors, maintainers, reviewers — beyond
>   standard attribution (name + link). No characterisations, no assessments
>   of anyone's work or motives, no notes on how a contribution was handled;
> - anything from a private conversation with the maintainer, including how
>   or why a piece of work was prioritised;
> - self-narration ("we decided to…", "we accepted…") where a plain statement
>   of the technical choice would do.
>
> If it belongs in chat with the maintainer, it stays in chat. When in doubt,
> write the shorter, drier version — or leave it out. See also the
> "Public commits, PRs, and files" section of `CLAUDE.md`.

Append-only record of **decisions and deferrals** — the things
`git log` doesn't capture.

Git already records *what* changed and PRs record *how*. What gets lost is
**why one approach was chosen over the alternative**, and **what was
deliberately not done**. Those are the expensive things to reconstruct six
months later, usually at the moment someone is about to undo them.

Scope rules, so this stays useful instead of becoming a diary:

- One entry per batch of work that made a **non-obvious choice** or left a
  **deliberate deferral**. Routine fixes need no entry — the PR is enough.
- Record the **road not taken** and why. That's the load-bearing part.
- Link PR/issue numbers rather than restating them.
- Keep it factual and terse — see the callout above.
- Newest entry at the top.

Related: `lessons-learned.md` is for things that *bit us in production*;
this file is for choices we made on purpose.

---

## 2026-12-01 — pyaedt ≥ 1.0.1 on every Python (#1275)

### pyaedt 0.2x dropped, not kept installable

`[ansys]` and `[full]` require `pyaedt>=1.0.1`. Keeping 0.21–0.23
installable alongside 1.x would need, per a static check of
`renderer_ansys_pyaedt/` against pyaedt 0.21.0, one code change: the
broadband driven-modal setup passing its frequencies by position again,
because 0.2x spells the keyword `high_frquency`. The pin would have to
exclude 0.24–0.28 one by one (`!=0.24.*` alone admits the later 0.2x
releases). Fresh installs and `uv.lock` resolve to 1.x either way, so CI
would no longer test 0.2x. pyaedt 1.x does not support AEDT older than
2022.2, which 0.21 still drove over COM, so the pyaedt renderers inherit
that floor. Users who need either stay on quantum-metal 0.10.2.

Not done: an AEDT version check before `Desktop()` in
`QPyaedt._initiate_renderer`. pyaedt's version table is internal
(`ansys.aedt.core.internal.aedt_versions`), and on AEDT < 2022.2 the
failure differs by install: `Exception("Unsupported AEDT version")` on
Windows with pythonnet; without it (and on Linux), pyaedt 1.0.1 and 1.10
choose gRPC before the version check and try to start AEDT over gRPC,
which AEDT < 2022.2 does not have.

## 2026-10-10 — follow-ups to #1209 and #1229, pandas concat dtypes

### `fit_transmission` baseline slope: real, multiplicative, opt-in

`baseline_slope=True` multiplies the Probst et al. (2015) notch model by
`(1 + k (f - fr))` with real `k`. A complex `k` was not used: its imaginary
part is, to first order, the same as the cable delay, so the two would be
degenerate. Referencing it to `fr` makes `|A|` the off-resonant level at the
resonance, which is what normalises the circle diameter (Qc). The fit
references it to the span centre and converts at the end, so the Jacobian
does not couple `k` and `fr`. Off by default: the 7-parameter layout of
`full_output` is unchanged, and an extra free parameter costs precision when
the baseline is flat. Not done: a higher-order or complex polynomial
baseline.

### Skipped renderers: DEBUG plus a record, not once per process at INFO

A renderer that cannot start for lack of an optional dependency is logged at
DEBUG on every design and recorded in `QDesign.skipped_renderers`; the
`ValueError` an analysis raises for it includes the recorded reason. Logging
once per process at INFO would still print on the first design of every
lite-install session, and DEBUG once per process would hide the line from
anyone who turns DEBUG on later. The `metal` logger is at INFO. The GUI log
handler takes the logger's level when it is created, so the GUI log shows
INFO and above. To show DEBUG there, call
`qiskit_metal.logger.setLevel(logging.DEBUG)`; if the GUI is already
open, also pick the log widget's Debug filter.

### `concat_tables` casts columns, it does not drop frames

The pandas warning suggests excluding empty or all-NA entries before
`pd.concat`. Dropping the empty frames changes the result: columns and
dtypes that only the empty frame has are lost or change. `concat_tables`
instead casts the empty or all-NA column of a frame to the dtype of the
frames with values, and only when that dtype can hold NA, as pandas 2 does.
The result is the pandas 2 result on pandas 2.2 to 3.

## 2026-09-27 — numpy 2 reach, test guards and notebook lists before v0.9.0

### scqubits aliases restored on `import qiskit_metal`, not only for LOM 2.0

The `np.float_` / `np.complex_` shim (see "scqubits compatibility shims"
below) ran only when the LOM 2.0 module was imported, so a direct scqubits
call still failed on macOS: tutorial 4.34's `Transmon.wavefunction()`.
`qiskit_metal.analyses` now calls `restore_numpy_aliases_if_needed()` on
import. It reads the installed scqubits version from the package metadata
and adds the two aliases only below 4.2; importing scqubits to check would
slow every `import qiskit_metal`. Not done: adding the aliases
unconditionally, which would change numpy's namespace for everyone, or
patching scqubits' Qobj converter at import, which needs scqubits imported
(that patch stays on the LOM path).

### pyEPR floor raised instead of a renderer workaround

pyEPR 1.0.1's `print_matrix` (`np.mat`) fails under numpy 2 at the end of
`analyze_variation(print_result=True)`, which the pyaedt eigenmode renderer
passes by default. The fix is in pyEPR 1.0.2 (zlatko-minev/pyEPR#213), and
`[ansys]` / `[full]` require it. Passing `print_result=False` from the
renderer would have dropped the report and changed a hard-constraint zone.

### Airbridge Elmer tests skip on Windows only

They were limited to Linux, and the recorded reason is a gmsh
heap-corruption crash on the Windows runner. They pass on macOS, so only
Windows is skipped. The mesh still runs in a subprocess, and a signal kill
is still reported as a skip.

### Flip-chip tutorial off the executed notebook lists

`_dev/rerun_auto.py` runs every cell, including cells tagged
`requires-ansys`, which fail off Windows. The notebook is listed in the
external-gated reference block with A.7 and the pyaedt notebooks. Deferred:
skipping tagged cells in `rerun_auto.py`, which would let all of them run in
CI.

## 2026-08-10 — GUI crash defenses: journal file over QSettings cookie, layout restore opt-in

Issue #1048, PR #1180 CI failures.

### Startup crash marker moved from QSettings to a plain fsync'd file

The `restore_in_progress` cookie missed crashes two ways in CI: it was
written partway through init (a native crash before
`restore_window_settings()` — QPA plugin load, early widget construction —
left no cookie), and `QSettings.sync()` is not a synchronous disk barrier
on macOS (writes route through `cfprefsd`, which flushes asynchronously,
so a crash immediately after `sync()` can lose the write). The
replacement (`_gui/startup_journal.py`) is a flag file written with
`flush()` + `os.fsync()` as the first Python instruction of
`MetalGUI.__init__`, removed after `show()` returns. "File exists" is the
whole protocol.

Road not taken: hardening the cookie in place (set it earlier, add a
second sync). Rejected because QSettings' persistence guarantees are
platform-dependent in exactly the failure mode the marker exists for,
and no in-QSettings fix changes that.

### Automatic layout restore is now opt-in (`QISKIT_METAL_RESTORE_LAYOUT=1`)

Replaying a persisted `restoreGeometry`/`restoreState` blob into a
changed display environment is the root trigger of the on-screen
`show()` crash class. Four invalidation heuristics (version, Qt version,
display fingerprint, crash marker) narrowed the window without closing
it, because no heuristic enumerates every way a display environment can
differ between sessions. Default startup now uses the default layout;
the guarded restore still runs for users who set the env var. The
version/fingerprint checks and stylesheet restore are unchanged.

Road not taken: deleting layout persistence outright. Kept behind the
env var because the invalidation machinery already exists and the
restore path stays exercised by `tests/test_gui_init.py`.

### Deferred Qt callbacks must be parented to what they touch

All 12 `QTimer.singleShot(ms, bound_method)` sites in `_gui/` and
`renderer_mpl/` replaced with `single_shot(parent, ms, cb)`
(`_gui/utility/_toolbox_qt.py`), and `_teardown_qt_widgets` stops every
`QTimer` before queueing deletions. PySide6 auto-cancels a bound-method
singleShot when its receiver is destroyed cleanly mid-session, but not
in the at-exit/GC orderings where issue #1048's failure mode 4 lives —
`tests/test_gui_lifecycle_stress.py` documents that sensitivity limit in
its docstring.


---

## 2026-08-01 — design-rule checking: what the rules assume, and what they refuse to claim

PR #1168. Issue #1169.

### `ground-continuity` reports a split, not a floating island

The obvious formulation of the rule — "the ground plane must be one
connected sheet, anything else is floating" — is wrong here, and asserting
it would have made the rule actively misleading.

The check works on one layer at a time, because that is the only way the
overlap and spacing rules can avoid flagging every airbridge as a short.
But an airbridge is also the standard way to *reconnect* ground regions
that a ring of CPW gaps has isolated. On the README hero chip the rule
finds a 2-way split: the ground inside the qubit ring, tied back to the
outer ground by airbridges on layer 30, which a layer-1 check cannot see.

So the rule is a WARNING that reports the split and says explicitly that
it sees only same-layer metal. A split with bridges over every boundary is
a correct design; a split without them is not. The finding tells you which
question to ask rather than answering it wrongly.

Not done: cross-layer connectivity, which would let the rule distinguish
the two cases. It needs a model of which layers are galvanically joined —
`layer_start` / `layer_end` on the chip is not enough, since an airbridge
spans without shorting what it passes over. Left on the roadmap.

`max_void_size` (arXiv:2604.11379 R9's 50 µm parasitic-cavity threshold)
is implemented but **off by default**: enabled, it flags 10 voids on the
hero chip, almost all of them transmon pockets — deliberate voids far
wider than 50 µm. A rule whose default output is dominated by
false positives trains people to ignore it.

### Thresholds are cited or labelled as guesses

`metal-spacing` (2 µm) and `cpw-gap` (3 µm) come from arXiv:2604.11379
(R8, R1). `qubit-clearance` (3× CPW width) does not come from anywhere —
it is a project heuristic, and both the docstring and the tutorial say so
in those words. The alternative, quietly shipping it alongside the cited
values, would have implied a provenance it does not have.

### `QDesignCheck` deprecated rather than fixed or deleted

It uses `shapely.crosses`, which is false when one geometry is wholly
inside the other — so it misses the common case of a trace overlapping
within another trace's width. Fixing that means changing what it detects,
which is a behaviour change on a public class for no gain over
`validation`. Removing it breaks anyone importing it. So: a
`DeprecationWarning` on construction, behaviour untouched, no removal
date.

### Die outline: drawn in the shared renderer, and it changes framing

`QMplRenderer.render` draws it, not the Qt layer, so `qm.view` and
`MetalGUI` get it from one place and `_gui/` (a hard-touch zone) stays
untouched.

It is a patch rather than a line, so it participates in autoscaling — a
design whose components sit well inside the die is now framed to the die.
That is the point of the feature, and it is a visible default change for
small designs. The alternative, `ax.add_artist` (drawn but not
autoscaled), was rejected: for a correctly-laid-out chip the outline would
then fall just outside the view and never be seen, which is precisely the
case the feature exists for. Escape hatch is
`qm.view(design, chip_outline=False)`.

---

## 2026-07-27 — `to_python_script` robustness, and the ruff CI break

PRs #1159, #1160, #1161. Issues closed: #1157, #1134, #1127, #1130, #1135.

### Exported-script event loop

`QDesign.to_python_script()` generated a script that never started the Qt
event loop, so a standalone run opened the MetalGUI window and exited
immediately. #1159 added the event loop; #1160 hardened it and added test
coverage.

An unconditional `gui.qApp.exec_()` is wrong in three ways that only appear
across install variants, which is why the final guard has three conditions
rather than one:

| | |
|---|---|
| `exec_()` | PySide6 deprecated alias for `exec()` |
| unconditional call | blocks on *import*, and inside an existing Qt loop (Jupyter `%gui qt`) |
| `gui.qApp` may be `None` | headless machines where no `QApplication` could be built (`main_window_base._setup_qApp`) |

Result: `if __name__ == "__main__" and gui.qApp is not None: gui.qApp.exec()`.

**Deferred:** in `QComponent.to_script`, a component name that is not a valid
Python identifier makes the generated *variable name* fall back to the full
module path (`qiskit_metal.qlibrary...`). That is what made #1157 (missing
`import qiskit_metal`) possible. Adding the import resolves it; changing the
fallback would change generated variable names, so the fallback was left as
is deliberately.

### Ruff rule set is now pinned by config, not by ruff's release schedule

`lint` and `format` went red on every open PR at once, in files nobody had
touched. Cause: `[tool.ruff.lint]` declared only `ignore`, never `select`, so
ruff applied its **default** rule set — and that default is version-dependent.
CI installs the newest ruff, which moved to 0.16.0 and expanded the defaults
from ~0 findings to **3837**.

Fixed in #1161 by declaring `select` explicitly (the rule groups the repo was
actually enforcing) and excluding `*.md` (0.16 began reformatting Python code
blocks embedded in Markdown, which would have rewritten the README
quick-start). Config only; verified under both ruff 0.15.22 and 0.16.0.

**Deliberately not done: adopting ruff 0.16's new rules.** ~3.8k findings,
~2k of which need `--unsafe-fixes` or manual work, much of it inside the
`_gui/` and Ansys hard-touch zones that cannot be validated here. Adopting a
rule group is now a one-line, reviewable change to `select`. Assessment of
what each group would cost, and which ones contain real bugs rather than
style, is in the ruff-0.16 section below.

### Ruff 0.16: what the deferred rules actually are

Recorded so the next person doesn't have to re-derive it.

**Contains genuine latent bugs — worth doing first:**

- `W605` invalid escape sequence (22, all auto-fixable). Two are live
  regexes written as non-raw strings:
  `re.sub("\W|^(?=\d)", ...)` in `toolbox_python/utility_functions.py`, and the
  MetalGUI `.. image::` thumbnail scanner in
  `_gui/.../file_model_qlibrary.py`. These work today only because Python
  preserves unknown escapes; that is deprecated and becomes a syntax error.
  The rest are LaTeX in non-raw docstrings.
- `B006` mutable argument default (16, needs `--unsafe-fixes`). Classic
  shared-state bug class. Sites include `designs/design_base.py`,
  `renderer_elmer/`, and `renderer_ansys/` (hard-touch).

**Style only — no runtime behavior change:**
`C408` unnecessary `dict()`/`list()` calls (1661, the bulk of the noise),
`UP006` (165) / `UP045` (146) / `UP007` (145) / `UP035` (85) typing
modernization, `RUF013` implicit `Optional` (119), `B018` useless expression
(57), `SIM102` (55), `PIE790` (51), `SIM118` (40), `PERF102` (27),
`UP031` (27).

Counts are per-rule and reproducible with
`uvx ruff@0.16.0 check --select <RULE> --statistics`.

**Risky for this repo specifically:**

- `I001` unsorted imports (366 findings across **283 files**, including
  `qiskit_metal/__init__.py`, `_gui/__init__.py`, `_gui/main_window*.py`).
  Import *order* is load-bearing here because of the lazy-Qt design — the
  package must import without PySide6. Auto-sorting these risks breaking the
  lite/headless path in a way that only `tests-lite` would catch. Do this one
  alone, never bundled.
- `RUF012` mutable class default (41). Would flag `default_options` on
  `QComponent` subclasses, which is the library's core idiom. Adopting it
  means annotating them `ClassVar` — a wide, mechanical change to the public
  component surface. Probably not worth it.
- `BLE001` blind except (250). Many are deliberate defensive catches around
  COM/Qt calls (see #1132). Would need case-by-case review, not a sweep.

Suggested order if picked up: `W605` → `B006` → the pure-style groups → and
`I001` on its own, gated on `tests-lite` passing.

---

## 2026-09-26 — Single-path shape rules, crossover airbridges, PolylineCPW taps

### Chip-sized GDS booleans run in vertical strips

`QGDSRenderer` (positive and negative mask) and `Cheesing` subtract through
`gds_boolean.subtract_in_strips`: the base is sliced into 16 vertical strips
and each strip is subtracted against only the cuts that overlap it. A single
boolean can fail to link a hole and drop it without an error. Strips reduce
that but do not remove it, so each strip's area is checked against the same
difference in shapely (GEOS keeps holes as holes); on a mismatch the strip is
rebuilt from the shapely result, cut into hole-free polygons. gdstk's own
"Unable to link hole" message is silenced for the fast call, since the
result is verified. Output polygons meet along strip edges (fabrication tools
merge them). Cheesing becomes much faster as a side effect.

### `PinAlignmentRule` joins `SHAPE_RULES`

Checks that every connected path end leaves the partner pin along its
normal (1 degree) and starts on it (0.1 um). Connected pins face each other,
so one test covers qubit pads, launchpads, capacitors, airbridges,
terminations and branches off `PolylineCPW` taps. Opt-in like the other
shape rules until the tutorial notebooks are checked against it.

### Ground-continuity ignores links narrower than 0.1 um

`GroundContinuityRule(min_link_width=1e-4)` opens the ground sheet before
counting regions, so floating-point slivers where two etched edges almost
coincide no longer join regions that no fabricated metal joins. Setting it
to 0 restores the exact behavior.

### `StarQubit.rotation_jj`

The junction was always drawn opposite coupler 1. `rotation_jj` places it
independently, with the same convention as the connector rotations; the
default `'auto'` keeps the old placement, so existing designs are unchanged.

### `QComponent.rebuild` restores connections that `make()` does not

A rebuild deletes the component's nets and calls `make()`. Routes re-add
theirs from `pin_inputs`; connections made with `design.connect_pins` were
lost. `rebuild` now records `(pin, partner, partner_pin)` beforehand and, after
`make()`, reconnects each pair where both pins still exist and neither is in
the net table. A partner that cannot be reconnected (pin gone, or a route
retargeted elsewhere) has its `net_id` reset to 0 instead of left stale.
Restoring rather than keeping the nets lets `make()` stay authoritative for
components that manage their own connections.

### Shape rules ship as `SHAPE_RULES`, not in `DEFAULT_RULES`

`SelfIntersectionRule` (ERROR), `SharpTurnRule`, `FilletStarvationRule`
and `DanglingEndRule` (WARNING) check the shape of a single path, which no
pairwise rule can see. They are exported as `qiskit_metal.validation.SHAPE_RULES` and run
with `validate(design, rules=[*DEFAULT_RULES, *SHAPE_RULES])`.

They are not in `DEFAULT_RULES` because four published notebooks call
`validate()` and commit its printed report as output (1.3, 2.24, the
overlap quick-topic, and the 17-qubit example). Any change to the default
set changes that output ("N rules ran", and possibly new warnings). Promote
them together with a refresh of those notebooks through the dual-folder
sync, not separately.

`DanglingEndRule` rests on path metal and its ground cut ending flush:
flat caps in `QMplRenderer` and in `validation.core`, and gdstk
`FlexPath`'s default `ends="flush"` in GDS export. An unconnected CPW end
therefore meets the ground plane and fabricates as a short, not an open.

### `Airbridge` gains pins `a` and `b`

At the inner edge of each landing pad, facing out along the span, so the
component can carry a signal over another line when the cut ends of the
upper line are connected to them. As a ground strap the pins are left
unconnected; no renderer adds geometry for an unconnected pin unless it is
passed in `open_pins`. Existing behaviour and geometry are unchanged.

### `PolylineCPW` taps

`taps={name: [x, y]}` adds a pin on the line at the point nearest
`[x, y]`, normal toward it. A branch connected to a tap shares its net, so
`MetalOverlapRule` treats the overlap at the joint as intended. The
alternative, a DRC `Waiver` per joint, works but records an exception for
what is ordinary connectivity.

### Thumbnail generator: `chip_outline=False`, directive after the summary

`_render_to_png` passes `chip_outline=False` (see "Die outline" above):
with the outline, autoscaling framed small new components as specks.
`_inject_image_directive` inserts the `.. image::` block after the
docstring's summary paragraph; it previously prepended it, which left
`.. image::` as the first docstring line, the line autosummary uses as the
summary.

### One notebook tree under `docs/`

Notebooks were kept twice, in `tutorials/` (names with spaces) and under
`docs/` (hyphenated names, which Sphinx needs), with a sync script and a CI
check. The copies drifted repeatedly, and the sync once restored a stale
notebook over a rewritten one. `docs/` is now the only copy: hyphenated names
also work for GitHub browsing, JupyterLab and Colab, and the Colab/Binder
badges point at the `docs/` paths. `tutorials/README.md` maps each old path
to its new one so old links still lead somewhere. Six notebooks that were
only in `tutorials/` moved to `docs/` and stay out of the site build
(`exclude_patterns`) until they are re-run: they have no stored outputs, or
store errors. Not changed: `jupyterlite_contents` still names `tutorials/`,
a path that has never existed under `docs/`, so JupyterLite bundles no
notebooks; which notebooks to bundle is a separate choice.

### scqubits compatibility shims instead of dependency caps

`analyses/quantization/_scqubits_compat.py` restores `np.float_` /
`np.complex_` (used by scqubits 4.1, which macOS resolves because scqubits
4.2+ caps scipy at 1.13.1 on darwin) and makes scqubits' Qobj converter
return a `csc_matrix` (qutip 5.3 returns sparse arrays, which scqubits 4.3.1
rejects). The alternative, `qutip<5.3` plus a newer scqubits floor, would
hold every user back and still break on macOS. Each shim applies only when
its condition is detected, and `tests/test_lom_core_hamiltonian.py` runs the
failing scqubits call directly, so the shims can go once scqubits handles
both.

## 2026-09-27 — scikit-fem Maxwell solver lives with the tutorials, not in `src/`

The gmsh + scikit-fem solver for tutorials 4.41–4.45 is a resource module,
`docs/tut/resources/package_modes/package_modes.py`, not a `QRenderer`.
The simulation classes' renderer contract (`initialize_eigenmode`,
`analyze_setup`, passes and convergence) does not fit a direct solver, and
the mesher does not yet handle ground planes or CPWs. The path to a reusable
backend is recorded in `ROADMAP.md` ("Solver backends") and
`docs/architecture/open_fem_scikit_fem.md` ("Extension path").

## 2026-09-27 — open solver backends share the Palace RFC's seams

The Palace integration proposed in
[sqdlab/SQDMetal#67](https://github.com/sqdlab/SQDMetal/issues/67) reaches the
simulation classes through the renderer seam (`renderer_name="palace"`) and
adds core seams to `QGmshRenderer` (structured physical-group map, ports,
per-region mesh fields, net naming). The ElmerFEM and scikit-fem backends use
the same seams and the same front door, so the analysis tutorials can switch
solver by renderer name. This supersedes the earlier ROADMAP draft that
proposed a separate backend interface instead of a renderer.

## 2026-09-27 — shared abstractions land before any new backend; Palace packaging open

Stage 1 of the ROADMAP "Solver backends" plan — solver-neutral ports,
mesh-size control, named physical groups, boundary conditions, net naming,
solve setups and per-backend capability declarations in Quantum Metal core —
comes before the scikit-fem, ElmerFEM or Palace renderers, preceded by a gap
analysis against SQDMetal, pypalace and the Ansys renderers. Whether Palace
ships as a native renderer in core or as a downstream plugin is not decided.
Ansys HFSS / Q3D stays fully supported; changes to the Ansys renderers stay
on a separate track gated on AEDT validation.


## 2026-09-27 — solver backends: stage-1 design choices

Design and gap analysis: `docs/architecture/solver_backends.md`.

- Non-Ansys backends are `QRendererAnalysis` subclasses registered by name
  that also implement a small protocol (`prepare(problem)`, `solve(study)`).
  The simulation classes use it when present. Otherwise they keep today's
  calls and arguments, so the Ansys renderers are unchanged.
- Capacitance results use Q3D-style net labels (`{geometry}_{component}`,
  `ground_{chip}_plane`) in alphabetical order. This is the order
  `extract_transmon_coupled_Noscillator` reads by position, and the naming
  the LOM 2.0 cells use.
- Material properties are options with one set of documented defaults; no
  backend holds a material constant. Loss tangents, conductivities and
  interface layers have no defaults. Silicon's default εr is 11.45, the value
  `QElmerRenderer` used.
- Before rendering:
  - a missing study, port kind, boundary condition or output is an error
    that names the backends supporting it;
  - an ignored setting is a warning, recorded with the result;
  - on the Ansys path only the study type is checked.
- EPR numerics stay in pyEPR. Non-Ansys backends pass mode frequencies, Q,
  junction inductances and signed participations to it through an
  array-based entry to `QuantumAnalysis`, with no Ansys project involved.
- Palace packaging (native renderer or downstream plugin) is not decided.

## 2026-09-27 — Palace ships as a downstream plugin, after v0.9.0

Decision D2 of `docs/architecture/solver_backends.md`: the Palace renderer is
a separate package on the stage-1 abstractions, not a module in core, and
comes after the v0.9.0 release. The stage-1 modules it imports
(`analyses/simulation/problem.py`, `capabilities.py`,
`toolbox_metal/nets.py`, `renderer_gmsh/groups.py`) then need a deprecation
policy. How the plugin registers (on import, or through entry points) is
decided when it is built.

## 2026-10-24 — docs navigation: Learn, Examples, Research

Navigation is now Learn (`docs/tut/index.rst`, four parts), Examples
(`docs/circuit-examples/index.rst`, component gallery, component examples,
reference designs), and Research (`docs/research.rst`). Notebook files and
URLs are unchanged; only `.rst` pages and `docs/conf.py` changed.

- Each notebook has one home: an explicit `nbgallery` entry on one page, no
  globs. Other pages use `nblinkgallery`, which adds no toctree entry. The
  previous layout listed 1.1, 2.22 and A.4 twice, so Sphinx chose their
  previous/next parent by alphabetical order.
- No sidebar node under Learn, Examples or Research has more than 16 children
  (the previous Tutorials node had 66).
- `tut/index.html`, `circuit-examples/index.html` and `workflow.html` keep their
  URLs, so no redirect extension is installed. Section anchors on the two
  index pages other than "Featured: package modes and qubit couplings" are gone.
