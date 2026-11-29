"""nanop -- turn a paper's claims into evidence-bound nanopublications.

Reuses the author's measured PDF layout engine (engines/layout/blocks/tables/emit)
and its paragraph-unit model; adds the assertion layer: decomposition, a controlled
relation vocabulary, evidence binding, TriG serialisation and verification.
"""

from .pipeline import parse, parse_to_files  # noqa: F401
from . import protect, units  # noqa: F401
from . import decompose, trig, build, verify_np, render_np  # noqa: F401

__all__ = ["parse", "parse_to_files", "protect", "units",
           "decompose", "trig", "build", "verify_np", "render_np"]
__version__ = "1.0.0"
