from .base import Benchmark, Splits
from .lifelong import Lifelong
from .officeqa import OfficeQA
from .sealqa import SealQA

REGISTRY = {"lifelong": Lifelong, "sealqa": SealQA, "officeqa": OfficeQA}


def make_benchmark(cfg: dict, root=None, judge=None) -> Benchmark:
    name = cfg["name"]
    if name not in REGISTRY:
        raise KeyError(f"unknown benchmark {name!r}; choose from {sorted(REGISTRY)}")
    return REGISTRY[name](cfg, root, judge)


__all__ = ["Benchmark", "Splits", "Lifelong", "OfficeQA", "SealQA", "REGISTRY", "make_benchmark"]
