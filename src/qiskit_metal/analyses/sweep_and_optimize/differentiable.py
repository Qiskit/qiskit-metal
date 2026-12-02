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
"""Differentiable CAD-to-Hamiltonian co-design connecting Qiskit Metal geometry
parameters through FP64 JAX physics and ``pyEPR.solvers.jax_solver.epr_value_and_grad``.

All ``jax`` imports stay strictly lazy inside functions/methods so lite installs
and non-JAX workflows never pull in JAX.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Sequence

import numpy as np
from scipy.constants import e as _E_CHG
from scipy.constants import epsilon_0 as _EPS0
from scipy.constants import h as _H_PLANCK
from scipy.optimize import minimize

__all__ = ["DifferentiableTransmonPocket", "optimize_transmon_layout"]

_PHI0_RED = _H_PLANCK / (2.0 * math.pi * 2.0 * _E_CHG)


def _require_jax():
    try:
        import jax
        import jax.numpy as jnp

        jax.config.update("jax_enable_x64", True)
        return jax, jnp
    except ImportError as exc:
        raise ImportError(
            "Differentiable layout optimization requires JAX. "
            "Install with: pip install 'quantum-metal[diff]'"
        ) from exc


def _agm_k_ratio_jnp(k, jnp):
    """Smoothly compute K(k') / K(k) via 6 unrolled Arithmetic-Geometric Mean steps."""
    k_c = jnp.clip(k, 1e-6, 1.0 - 1e-6)
    kp = jnp.sqrt(jnp.maximum(1.0 - k_c * k_c, 1e-12))

    def _agm(m_comp):
        a = jnp.ones_like(m_comp, dtype=jnp.float64)
        b = m_comp
        for _ in range(6):
            a_next = 0.5 * (a + b)
            b = jnp.sqrt(a * b)
            a = a_next
        return a

    # K(k) = pi / (2 * agm(k')), K(k') = pi / (2 * agm(k)) -> K(k')/K(k) = agm(k') / agm(k)
    return _agm(kp) / _agm(k_c)


class DifferentiableTransmonPocket:
    """Smooth FP64 JAX geometry-to-Hamiltonian forward map for pocket transmons.

    Parameter vector layout: ``[pad_width_um, pad_height_um, pad_gap_um, lj_nh]``.
    """

    PARAM_NAMES = ("pad_width_um", "pad_height_um", "pad_gap_um", "lj_nh")

    def __init__(
        self,
        *,
        eps_r: float = 11.45,
        pocket_gap_um: float = 30.0,
    ) -> None:
        self.eps_r = float(eps_r)
        self.pocket_gap_um = float(pocket_gap_um)

    def predict_jnp(self, params_jnp) -> dict[str, Any]:
        """Traceable FP64 JAX map ``params -> {C_sigma_F, f_0_GHz, phi_zpf, E_J_GHz, E_C_GHz}``."""
        _, jnp = _require_jax()
        p = jnp.asarray(params_jnp, dtype=jnp.float64)
        pw_m = p[0] * 1e-6
        ph_m = p[1] * 1e-6
        pg_m = p[2] * 1e-6
        lj_h = p[3] * 1e-9

        eps_eff = 0.5 * (1.0 + self.eps_r)
        k_12 = pg_m / (pg_m + 2.0 * ph_m)
        c12_f = _EPS0 * eps_eff * pw_m * _agm_k_ratio_jnp(k_12, jnp)

        end_gap = jnp.maximum(self.pocket_gap_um * 1e-6, 1e-6)
        k_g = end_gap / (end_gap + ph_m)
        perim_g = 2.0 * ph_m + pw_m
        cg_f = 0.65 * _EPS0 * eps_eff * perim_g * _agm_k_ratio_jnp(k_g, jnp)

        c_sigma_f = c12_f + 0.5 * cg_f
        f0_ghz = (1.0 / (2.0 * jnp.pi * jnp.sqrt(lj_h * c_sigma_f))) * 1e-9
        ej_ghz = ((_PHI0_RED**2) / (lj_h * _H_PLANCK)) * 1e-9
        ec_ghz = ((_E_CHG**2) / (2.0 * c_sigma_f * _H_PLANCK)) * 1e-9
        phi_zpf = jnp.sqrt(f0_ghz / (2.0 * ej_ghz))
        return {
            "C_sigma_F": c_sigma_f,
            "f_0_GHz": f0_ghz,
            "E_J_GHz": ej_ghz,
            "E_C_GHz": ec_ghz,
            "phi_zpf": phi_zpf,
            "Lj_H": lj_h,
        }

    def predict(self, params: Sequence[float]) -> dict[str, float]:
        """Evaluate scalar float64 predictions for concrete ``params``."""
        out = self.predict_jnp(params)
        return {k: float(v) for k, v in out.items()}

    def jacobian_and_value(
        self, params: Sequence[float]
    ) -> tuple[dict[str, float], dict[str, np.ndarray]]:
        """Return concrete predictions plus exact FP64 gradients wrt ``params``."""
        jax, jnp = _require_jax()
        p0 = jnp.asarray(params, dtype=jnp.float64)

        def _vec_fn(x):
            d = self.predict_jnp(x)
            return (
                d["f_0_GHz"],
                d["Lj_H"],
                d["phi_zpf"],
                d["C_sigma_F"],
                d["E_J_GHz"],
                d["E_C_GHz"],
            )

        vals = _vec_fn(p0)
        jacs = jax.jacobian(_vec_fn)(p0)
        keys = ("f_0_GHz", "Lj_H", "phi_zpf", "C_sigma_F", "E_J_GHz", "E_C_GHz")
        return (
            {k: float(v) for k, v in zip(keys, vals)},
            {k: np.asarray(g, dtype=np.float64) for k, g in zip(keys, jacs)},
        )


def optimize_transmon_layout(
    target_freq_ghz: float,
    target_alpha_mhz: float,
    *,
    initial_params: Sequence[float] = (455.0, 300.0, 30.0, 10.0),
    bounds: Sequence[tuple[float, float]] = (
        (150.0, 900.0),
        (100.0, 600.0),
        (10.0, 120.0),
        (4.0, 30.0),
    ),
    eps_r: float = 11.45,
    pocket_gap_um: float = 30.0,
    use_pyepr_epr_grad: bool = True,
    cos_trunc: int = 8,
    fock_trunc: int = 7,
    maxiter: int = 40,
    gtol: float = 1e-8,
    weight_freq: float = 1.0,
    weight_alpha: float = 1.0,
) -> dict[str, Any]:
    """Closed-loop FP64 gradient-based inverse design of a TransmonPocket.

    Chains :class:`DifferentiableTransmonPocket` geometric Jacobians through
    :func:`pyEPR.solvers.jax_solver.epr_value_and_grad` (exact Hellmann-Feynman
    eigenvalue gradients) using L-BFGS-B. Note ``target_alpha_mhz`` follows
    superconducting circuit convention (typically negative, e.g. ``-210.0``).
    """
    _, jnp = _require_jax()
    model = DifferentiableTransmonPocket(eps_r=eps_r, pocket_gap_um=pocket_gap_um)
    x0_phys = np.asarray(initial_params, dtype=np.float64)
    scales = np.maximum(np.abs(x0_phys), 1.0)
    x0_scaled = x0_phys / scales
    scaled_bounds = [(lo / sc, hi / sc) for (lo, hi), sc in zip(bounds, scales)]

    t_f_hz = float(target_freq_ghz) * 1e9
    t_alpha_mhz = float(target_alpha_mhz)
    w_f = float(weight_freq)
    w_a = float(weight_alpha)

    if use_pyepr_epr_grad:
        from pyEPR.solvers.jax_solver import epr_value_and_grad

        def _epr_loss(f_nd_hz, chi_nd_mhz):
            # pyEPR chi_ND diagonal is positive anharmonicity alpha magnitude unless signed;
            # compute |chi_00| or signed alpha against |target_alpha_mhz| safely:
            # Recall chi_ND[0, 0] = -alpha in MHz (> 0 for transmon, or check sign in pyEPR).
            df = (f_nd_hz[0] - t_f_hz) * 1e-9  # GHz
            alpha_mhz_pred = -chi_nd_mhz[0, 0]
            da = (alpha_mhz_pred - t_alpha_mhz) / 100.0
            return w_f * (df**2) + w_a * (da**2)
    else:
        epr_value_and_grad = None
        _epr_loss = None

    history: list[dict[str, float]] = []

    def _eval_point(x_sc: np.ndarray) -> tuple[float, np.ndarray, float, float]:
        x_phys = np.asarray(x_sc, dtype=np.float64) * scales
        vals, jacs = model.jacobian_and_value(x_phys)

        if use_pyepr_epr_grad and epr_value_and_grad is not None:
            loss_val, grads, (f_nd, chi_nd) = epr_value_and_grad(
                np.array([vals["f_0_GHz"]], dtype=np.float64),
                np.array([vals["Lj_H"]], dtype=np.float64),
                np.array([[vals["phi_zpf"]]], dtype=np.float64),
                loss_fn=_epr_loss,
                cos_trunc=cos_trunc,
                fock_trunc=fock_trunc,
            )
            grad_phys = (
                float(grads["freqs"][0]) * jacs["f_0_GHz"]
                + float(grads["Ljs"][0]) * jacs["Lj_H"]
                + float(grads["phi_zpf"][0, 0]) * jacs["phi_zpf"]
            )
            f_out_ghz = float(np.asarray(f_nd).flat[0]) * 1e-9
            alpha_out_mhz = -float(np.asarray(chi_nd)[0, 0])
            return float(loss_val), grad_phys * scales, f_out_ghz, alpha_out_mhz

        # Fallback pure analytic perturbation loss & grad wrt C_sigma / f0
        f0_ghz = vals["f_0_GHz"]
        alpha_mhz_an = -vals["E_C_GHz"] * 1e3
        df = f0_ghz - float(target_freq_ghz)
        da = (alpha_mhz_an - t_alpha_mhz) / 100.0
        loss_val = w_f * (df**2) + w_a * (da**2)
        dloss_df0 = 2.0 * w_f * df
        dloss_dalpha = 2.0 * w_a * da / 100.0
        grad_phys = dloss_df0 * jacs["f_0_GHz"] + dloss_dalpha * (
            -1e3 * jacs["E_C_GHz"]
        )
        return float(loss_val), grad_phys * scales, f0_ghz, alpha_mhz_an

    def _obj(x_sc: np.ndarray):
        loss_val, grad_sc, f_ghz, alpha_mhz = _eval_point(x_sc)
        history.append(
            {
                "loss": loss_val,
                "f_ND_GHz": f_ghz,
                "alpha_MHz": alpha_mhz,
            }
        )
        return loss_val, grad_sc

    res = minimize(
        _obj,
        x0_scaled,
        method="L-BFGS-B",
        jac=True,
        bounds=scaled_bounds,
        options={"maxiter": int(maxiter), "gtol": float(gtol)},
    )
    opt_phys = np.asarray(res.x, dtype=np.float64) * scales
    loss_final, _, f_final_ghz, alpha_final_mhz = _eval_point(res.x)

    params_dict = {name: float(val) for name, val in zip(model.PARAM_NAMES, opt_phys)}
    comp_options = {
        "pad_width": f"{params_dict['pad_width_um']:.3f}um",
        "pad_height": f"{params_dict['pad_height_um']:.3f}um",
        "pad_gap": f"{params_dict['pad_gap_um']:.3f}um",
        "hfss_inductance": f"{params_dict['lj_nh']:.4f}nH",
    }

    def _apply_to_component(component: Any) -> Any:
        for k, v in comp_options.items():
            component.options[k] = v
        return component

    return {
        "params": params_dict,
        "component_options": comp_options,
        "f_ND_GHz": float(f_final_ghz),
        "alpha_MHz": float(alpha_final_mhz),
        "loss": float(loss_final),
        "history": history,
        "success": bool(res.success),
        "scipy_result": res,
        "apply_to_component": _apply_to_component,
    }
