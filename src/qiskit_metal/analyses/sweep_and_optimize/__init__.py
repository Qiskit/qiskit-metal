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
"""Sweep, DOE, HDF5 dataset export, and differentiable co-design helpers."""

from __future__ import annotations

from importlib import import_module
from typing import Any

_LAZY_EXPORTS = {
    "BatchSweeper": (
        "qiskit_metal.analyses.sweep_and_optimize.batch_sweeper",
        "BatchSweeper",
    ),
    "DifferentiableTransmonPocket": (
        "qiskit_metal.analyses.sweep_and_optimize.differentiable",
        "DifferentiableTransmonPocket",
    ),
    "SweepRecord": (
        "qiskit_metal.analyses.sweep_and_optimize.batch_sweeper",
        "SweepRecord",
    ),
    "export_virtual_chip_hdf5": (
        "qiskit_metal.analyses.sweep_and_optimize.batch_sweeper",
        "export_virtual_chip_hdf5",
    ),
    "load_virtual_chip_hdf5": (
        "qiskit_metal.analyses.sweep_and_optimize.batch_sweeper",
        "load_virtual_chip_hdf5",
    ),
    "optimize_transmon_layout": (
        "qiskit_metal.analyses.sweep_and_optimize.differentiable",
        "optimize_transmon_layout",
    ),
}

__all__ = [
    "BatchSweeper",
    "DifferentiableTransmonPocket",
    "SweepRecord",
    "export_virtual_chip_hdf5",
    "load_virtual_chip_hdf5",
    "optimize_transmon_layout",
]


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_name, attr_name = target
    value = getattr(import_module(mod_name), attr_name)
    globals()[name] = value
    return value
