"""Repli si la DLL de grpc est bloquée par Windows (Smart App Control).

qdrant_client importe grpc dès son chargement, même quand on parle à Qdrant en REST.
Si l'import échoue, on installe un module grpc factice (jamais appelé en REST) et on
force le mode REST. La recherche, l'ingestion et la démo passent alors par HTTP :6333.
"""

from __future__ import annotations

import os
import sys
import types


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _make(f"{cls.__name__}.{name}")


def _make(name: str) -> type:
    return _Meta(name, (object,), {"__init__": lambda self, *a, **k: None})


def _module(name: str) -> types.ModuleType:
    mod = types.ModuleType(name)
    mod.__path__ = []  # type: ignore[attr-defined]

    def __getattr__(attr: str):
        if attr.startswith("__"):
            raise AttributeError(attr)
        value = _make(attr)
        setattr(mod, attr, value)
        return value

    mod.__getattr__ = __getattr__  # type: ignore[method-assign]
    return mod


def install() -> bool:
    try:
        import grpc  # noqa: F401

        return False
    except ImportError:
        pass
    root = _module("grpc")
    root.__version__ = "0.0.0-stub"  # type: ignore[attr-defined]
    aio = _module("grpc.aio")
    utilities = _module("grpc._utilities")
    utilities.first_version_is_lower = lambda *a, **k: False  # type: ignore[attr-defined]
    root.aio = aio  # type: ignore[attr-defined]
    root._utilities = utilities  # type: ignore[attr-defined]
    for mod in (root, aio, utilities, _module("grpc.experimental")):
        sys.modules[mod.__name__] = mod
    os.environ["QDRANT_PREFER_GRPC"] = "false"
    return True


GRPC_STUBBED = install()
