from __future__ import annotations

from typing import Tuple

import numpy as np

from app.core.logger import logger


def knn_majority_smoothing(
    coords: np.ndarray,
    labels: np.ndarray,
    n_clusters: int,
    size_min: int,
    size_max: int,
    k_neighbors: int,
) -> np.ndarray:
    """
    Optional "anti-confetti" smoothing.

    Safety constraints:
    - Never violates size_min/size_max for any cluster
    - Single pass (fast)

    Notes:
    - This is intentionally conservative and should be OFF by default.
    """
    try:
        n_points: int = int(len(labels))
        if n_points == 0 or n_clusters <= 1:
            return labels
        if coords.shape[0] != n_points:
            return labels

        k: int = max(3, min(50, int(k_neighbors)))
        if n_points <= k:
            return labels

        counts: np.ndarray = np.bincount(labels.astype(int), minlength=n_clusters)
        out: np.ndarray = labels.copy()

        # Compute pairwise distances lazily per point (O(n^2) worst-case, but n per team usually manageable).
        for i in range(n_points):
            d: np.ndarray = np.sum((coords - coords[i]) ** 2, axis=1)
            nn_idx: np.ndarray = np.argpartition(d, k + 1)[: k + 1]  # include self
            nn_labels: np.ndarray = out[nn_idx]

            # Majority label among neighbors
            maj: int = int(np.bincount(nn_labels.astype(int), minlength=n_clusters).argmax())
            cur: int = int(out[i])
            if maj == cur:
                continue

            # Check bounds before moving
            if counts[cur] - 1 < size_min:
                continue
            if counts[maj] + 1 > size_max:
                continue

            out[i] = maj
            counts[cur] -= 1
            counts[maj] += 1

        return out
    except Exception as e:
        logger.warning(f"[engine_next] smoothing failed, skipping: {e}")
        return labels


