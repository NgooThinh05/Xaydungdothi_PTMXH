# -*- coding: utf-8 -*-
"""vnpol_ie — Thư viện trích xuất thực thể, chức vụ và sự kiện chính trị – hành chính tiếng Việt."""
from .pipeline import VNPolIEPipeline
from .router import needs_vncorenlp
from .schema import Entity, ExtractionResult, PipelineConfig, Relation

__all__ = [
    "Entity",
    "ExtractionResult",
    "PipelineConfig",
    "Relation",
    "VNPolIEPipeline",
    "needs_vncorenlp",
]
__version__ = "0.1.0"
