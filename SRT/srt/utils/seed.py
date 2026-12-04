from __future__ import annotations

import os
import random


def set_seed(seed: int) -> random.Random:
    """Seed every RNG we control; returns the local Random for simulation code."""
    random.seed(seed)
    os.environ.setdefault("PYTHONHASHSEED", str(seed))
    try:  # numpy is optional at import time
        import numpy as np

        np.random.seed(seed % (2**32 - 1))
    except ImportError:  # pragma: no cover
        pass
    return random.Random(seed)
