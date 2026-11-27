"""Product Review Intelligence & Voice-of-Customer analysis toolkit."""
from .pipeline import AnalysisConfig, Results, guess_mapping, load_file, reviews_from_text, run_analysis
from .report import export_all

__all__ = ["AnalysisConfig", "Results", "guess_mapping", "load_file", "reviews_from_text", "run_analysis", "export_all"]
__version__ = "1.0.0"
