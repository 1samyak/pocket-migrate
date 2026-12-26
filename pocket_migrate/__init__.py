"""Source-aware personal finance CSV portability."""
from .core import InputError, preview, canonical_csv, load_mapping
__version__ = "0.1.0"
__all__ = ["InputError", "preview", "canonical_csv", "load_mapping"]
