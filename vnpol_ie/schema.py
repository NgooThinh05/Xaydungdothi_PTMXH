# -*- coding: utf-8 -*-
"""Kiểu dữ liệu chuẩn cho thư viện trích xuất thông tin chính trị – hành chính tiếng Việt (vnpol_ie)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class PipelineConfig:
    """Cấu hình linh hoạt cho VNPolIEPipeline.

    mode:
      - "fast"           : Thuần Python (Gazetteer + Regex + TitleChain + EventArgs), ~1000 câu/s, 0 JVM.
      - "selective"      : Tự động định tuyến câu có dấu hiệu thiếu thực thể sang VnCoreNLP (wseg,pos,ner).
      - "full_vncorenlp" : Chạy VnCoreNLP cho toàn bộ câu đầu vào.
    """
    mode: str = "fast"
    use_title_chain: bool = True
    extract_event_args: bool = True
    vncorenlp_annotators: tuple[str, ...] = ("wseg", "pos", "ner")
    vncorenlp_max_heap: str = "-Xmx2g"


@dataclass
class Entity:
    kind: str               # "PER" | "ORG"
    text: str
    id: str = ""
    start: int = -1
    end: int = -1
    conf: float = 1.0
    source: str = "gazetteer"   # gazetteer | news | coref | title_chain | vncorenlp
    absorbed: bool = False
    roles: list[tuple[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Relation:
    rel: str
    src: str
    dst: str
    src_text: str
    dst_text: str
    src_label: str = "Person"
    dst_label: str = "Organization"
    trigger: str = ""
    conf: float = 0.9
    passive: bool = False
    role: str = ""
    source: str = "rule"
    arguments: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExtractionResult:
    sentence: str
    entities: list[Entity] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)
    routed_to_vncorenlp: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "sentence": self.sentence,
            "entities": [e.to_dict() for e in self.entities],
            "relations": [r.to_dict() for r in self.relations],
            "routed_to_vncorenlp": self.routed_to_vncorenlp,
        }
