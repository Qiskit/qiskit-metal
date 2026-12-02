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
"""Higher-order curl-conforming tetrahedral Nédélec elements for scikit-fem."""

from __future__ import annotations

import numpy as np
from skfem.element import ElementHcurl
from skfem.element.discrete_field import DiscreteField
from skfem.refdom import RefTet

__all__ = ["ElementTetN1SecondKind"]

_REF_EDGES = RefTet.edges
_REF_FACETS = RefTet.facets
_GRAD_LAM = np.array(
    [
        [-1.0, -1.0, -1.0],
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ],
    dtype=float,
)


def _compute_doflocs() -> np.ndarray:
    """Reference coordinates of all 20 DOFs (2 per edge + 2 per face) on RefTet."""
    pts = RefTet.p
    locs = []
    for a, b in _REF_EDGES:
        pa, pb = pts[:, a], pts[:, b]
        locs.append((2.0 / 3.0) * pa + (1.0 / 3.0) * pb)
        locs.append((1.0 / 3.0) * pa + (2.0 / 3.0) * pb)
    for a, b, c in _REF_FACETS:
        pa, pb, pc = pts[:, a], pts[:, b], pts[:, c]
        locs.append(0.5 * pa + 0.25 * pb + 0.25 * pc)
        locs.append(0.25 * pa + 0.5 * pb + 0.25 * pc)
    return np.asarray(locs, dtype=float)


class ElementTetN1SecondKind(ElementHcurl):
    """Complete linear-curl 2nd-order tetrahedral Nédélec element (20 DOFs/tet).

    Constructed as the hierarchical Zaglmayr/Nédélec space on ``RefTet``:
    - 12 edge DOFs (2 per edge):
        * Whitney 1-forms ``lam_a * grad(lam_b) - lam_b * grad(lam_a)``
          with constant curl ``2 * grad(lam_a) x grad(lam_b)``.
        * Orientation-invariant edge gradient bubbles ``grad(lam_a * lam_b)``
          with zero curl, completing the exact De Rham kernel ``grad(P2)``.
    - 8 face DOFs (2 per triangular face, sorted by global vertex IDs to ensure
      exact tangential continuity on arbitrary unstructured meshes), supplying
      full linear curl ``curl(E) in P1^3`` (``O(h^4)`` eigenvalue accuracy).

    Lowest-order line integrals along each mesh edge depend exclusively on the
    Whitney DOF slot (``basis.dofs.edge_dofs[0]``), since ``grad(lam_a * lam_b)``
    and all face bubbles have zero line integral along every edge.
    """

    edge_dofs = 2
    facet_dofs = 2
    maxdeg = 2
    dofnames = ["u^t", "u^t_grad", "u^f0", "u^f1"]
    doflocs = _compute_doflocs()
    refdom = RefTet

    def orient(self, mapping, i: int, tind=None):
        """Return per-element sign orientation for edge DOF ``i``."""
        if tind is None:
            tind = slice(None)
        if i % 2 == 1:
            n_tets = mapping.mesh.t.shape[1]
            return np.ones(n_tets, dtype=np.int32)[tind]
        t1, t2 = _REF_EDGES[i // 2]
        ori = 1 - 2 * (mapping.mesh.t[t1] > mapping.mesh.t[t2])
        return ori[tind]

    def gbasis(self, mapping, X, i: int, tind=None):
        """Evaluate global covariantly Piola-mapped basis function ``i`` and its curl."""
        if i < 12:
            return self._edge_gbasis(mapping, X, i, tind)
        return self._face_gbasis(mapping, X, i - 12, tind)

    def _edge_lbasis(self, X, i: int):
        x, y, z = X
        lam = [1.0 - x - y - z, x, y, z]
        a, b = _REF_EDGES[i // 2]
        ga, gb = _GRAD_LAM[a], _GRAD_LAM[b]
        if i % 2 == 0:
            phi = np.array([lam[a] * gb[k] - lam[b] * ga[k] for k in range(3)])
            curl_vec = 2.0 * np.cross(ga, gb)
            dphi = np.array([np.full_like(x, curl_vec[k]) for k in range(3)])
        else:
            phi = np.array([lam[a] * gb[k] + lam[b] * ga[k] for k in range(3)])
            zero = 0.0 * x
            dphi = np.array([zero, zero, zero])
        return phi, dphi

    def _edge_gbasis(self, mapping, X, i: int, tind=None):
        phi, dphi = self._edge_lbasis(X, i)
        DF = mapping.DF(X, tind)
        invDF = mapping.invDF(X, tind)
        detDF = mapping.detDF(X, tind)
        ori = self.orient(mapping, i, tind)
        if len(X.shape) == 2:
            return (
                DiscreteField(
                    value=np.einsum("ijkl,il,k->jkl", invDF, phi, ori),
                    curl=np.einsum(
                        "ijkl,jl,kl->ikl", DF, dphi, 1.0 / detDF * ori[:, None]
                    ),
                ),
            )
        return (
            DiscreteField(
                value=np.einsum("ijkl,ikl,k->jkl", invDF, phi, ori),
                curl=np.einsum(
                    "ijkl,jkl,kl->ikl", DF, dphi, 1.0 / detDF * ori[:, None]
                ),
            ),
        )

    def _face_gbasis(self, mapping, X, face_dof: int, tind=None):
        fidx = face_dof // 2
        slot = face_dof % 2
        t_sub = mapping.mesh.t if tind is None else mapping.mesh.t[:, tind]
        fverts = np.asarray(_REF_FACETS[fidx], dtype=np.int64)
        gverts = t_sub[fverts, :]
        # Global vertex ordering guarantees identical tangential trace on shared faces.
        order = np.argsort(gverts, axis=0)
        va = fverts[order[0]]
        vb = fverts[order[1]]
        vc = fverts[order[2]]

        if X.ndim == 2:
            x, y, z = X[0], X[1], X[2]
            lam = np.stack([1.0 - x - y - z, x, y, z], axis=0)  # (4, n_q)
            la, lb, lc = lam[va], lam[vb], lam[vc]  # (n_elems, n_q)
        elif X.ndim == 3:
            # X has shape (3, n_elems, n_q) e.g. from basis.probes / pointwise evaluation
            x, y, z = X[0], X[1], X[2]
            lam = np.stack([1.0 - x - y - z, x, y, z], axis=0)  # (4, n_elems, n_q)
            e_idx = np.arange(va.shape[0])[:, None]
            la = lam[va[:, None], e_idx, np.arange(x.shape[1])[None, :]]
            lb = lam[vb[:, None], e_idx, np.arange(x.shape[1])[None, :]]
            lc = lam[vc[:, None], e_idx, np.arange(x.shape[1])[None, :]]
        else:  # pragma: no cover
            raise ValueError(f"Unsupported quadrature array shape {X.shape}.")

        ga = _GRAD_LAM[va]
        gb = _GRAD_LAM[vb]
        gc = _GRAD_LAM[vc]
        if slot == 0:
            phi = (lc * lb)[:, None, :] * ga[:, :, None] - (lc * la)[:, None, :] * gb[
                :, :, None
            ]
            dphi = (
                lb[:, None, :] * np.cross(gc, ga)[:, :, None]
                + lc[:, None, :] * np.cross(gb, ga)[:, :, None]
                - la[:, None, :] * np.cross(gc, gb)[:, :, None]
                - lc[:, None, :] * np.cross(ga, gb)[:, :, None]
            )
        else:
            phi = (la * lc)[:, None, :] * gb[:, :, None] - (la * lb)[:, None, :] * gc[
                :, :, None
            ]
            dphi = (
                lc[:, None, :] * np.cross(ga, gb)[:, :, None]
                + la[:, None, :] * np.cross(gc, gb)[:, :, None]
                - lb[:, None, :] * np.cross(ga, gc)[:, :, None]
                - la[:, None, :] * np.cross(gb, gc)[:, :, None]
            )

        phi = np.transpose(phi, (1, 0, 2))
        dphi = np.transpose(dphi, (1, 0, 2))
        DF = mapping.DF(X, tind)
        invDF = mapping.invDF(X, tind)
        detDF = mapping.detDF(X, tind)
        return (
            DiscreteField(
                value=np.einsum("ijkl,ikl->jkl", invDF, phi),
                curl=np.einsum("ijkl,jkl,kl->ikl", DF, dphi, 1.0 / detDF),
            ),
        )
