# -*- coding: utf-8 -*-
"""Pipeline trích xuất thực thể – quan hệ – sự kiện đa tầng cho tin tức chính trị Việt Nam."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
EXTRACTION_DIR = ROOT / "extraction"
if str(EXTRACTION_DIR) not in sys.path:
    sys.path.insert(0, str(EXTRACTION_DIR))

from event_extractor import extract_event_arguments  # noqa: E402
from ie_combine import org_ok, same_giu  # noqa: E402
from ie_pilot_eval import GIU, norm, overlap  # noqa: E402
from ner_link import HISTORICAL_OR_FOREIGN, DocContext, Linker, analyse_sentence  # noqa: E402
from relations import extract_sentence, merge_vncorenlp_mentions  # noqa: E402
from textnorm import norm_text, slug  # noqa: E402
from title_chain import extract_giu  # noqa: E402
from vncorenlp_wrapper import VnCoreNLPBatch  # noqa: E402

from .router import needs_vncorenlp
from .schema import Entity, ExtractionResult, PipelineConfig, Relation

def _in_sentence(surface: str, sentence: str) -> bool:
    """Chỉ nhận thực thể bổ trợ nếu chuỗi bề mặt thực sự xuất hiện nguyên văn trong câu."""
    if not surface:
        return False
    return norm(surface) in norm(sentence)


def _find_span(surface: str, sentence: str) -> tuple[int, int]:
    m = re.search(re.escape(surface), sentence, re.I)
    return (m.start(), m.end()) if m else (-1, -1)


class VNPolIEPipeline:
    """Thư viện trích xuất thực thể/quan hệ/sự kiện nội chính tiếng Việt theo kiến trúc Hybrid Multi-Stage.

    Các tầng xử lý:
      1. Text Normalization (Unicode NFC + dấu thanh chuẩn mới).
      2. Gazetteer + Prefix-Trie Regex NER + Apposition + Temporal Homonym Disambiguation + Coref.
      3. Title-Chain Parser (bổ sung chuỗi chức danh dài, cơ quan lạ, quá trình công tác -> GIU_CHUC_VU).
      4. Selective VnCoreNLP (wseg, pos, ner) chỉ chạy theo lô trên câu mơ hồ/thiếu thực thể.
      5. Syntactic Relation Extractor (12 luật + thể bị động + lọc phủ định 2 phía).
      6. Event Argument Extractor (8 tham số sự kiện chi tiết).
    """

    def __init__(self, config: PipelineConfig | None = None, linker: Linker | None = None):
        self.config = config or PipelineConfig()
        self.linker = linker or Linker()
        self._vncorenlp: VnCoreNLPBatch | None = None

    def _get_vncorenlp(self) -> VnCoreNLPBatch:
        if self._vncorenlp is None:
            self._vncorenlp = VnCoreNLPBatch(
                annotators=self.config.vncorenlp_annotators,
                max_heap=self.config.vncorenlp_max_heap,
            )
        return self._vncorenlp

    def extract(
        self,
        sentence: str,
        context: Iterable[str] = (),
        doc_date: str = "",
    ) -> ExtractionResult:
        """Trích xuất một câu đơn (có thể truyền 1–2 câu ngữ cảnh trước đó)."""
        return self.extract_batch([{"sentence": sentence, "context": list(context), "doc_date": doc_date}])[0]

    def extract_batch(self, items: list[dict | str]) -> list[ExtractionResult]:
        """Trích xuất hàng loạt câu; tự động gom lô gọi VnCoreNLP 1 lần duy nhất nếu bật selective/full."""
        norm_items: list[dict] = []
        for it in items:
            if isinstance(it, str):
                norm_items.append({"sentence": it, "context": [], "doc_date": ""})
            else:
                norm_items.append({
                    "sentence": it.get("sentence", ""),
                    "context": list(it.get("context") or []),
                    "doc_date": it.get("doc_date") or it.get("date") or "",
                })

        # --- Tầng 1 & 2: Gazetteer + Regex + Coref ---
        mentions_list = []
        results: list[ExtractionResult] = []
        for it in norm_items:
            sent = norm_text(it["sentence"])
            ctx_sents = [norm_text(c) for c in it["context"]]
            doc_date = it["doc_date"]
            ctx = DocContext()
            for c in ctx_sents:
                analyse_sentence(c, self.linker, ctx, doc_date=doc_date)
            ms = analyse_sentence(sent, self.linker, ctx, doc_date=doc_date)
            mentions_list.append((sent, ctx_sents, ms))

        routed_idx = []
        if self.config.mode == "full_vncorenlp":
            routed_idx = list(range(len(mentions_list)))
        elif self.config.mode == "selective":
            routed_idx = [i for i, (sent, _, ms) in enumerate(mentions_list) if needs_vncorenlp(sent, ms)]
        if routed_idx:
            tokens = self._get_vncorenlp().annotate_sentences([mentions_list[i][0] for i in routed_idx])
            for i, toks in zip(routed_idx, tokens, strict=True):
                sent, ctx_sents, ms = mentions_list[i]
                mentions_list[i] = (sent, ctx_sents, merge_vncorenlp_mentions(sent, ms, toks, self.linker))

        routed = set(routed_idx)
        for i, (sent, ctx_sents, ms) in enumerate(mentions_list):

            entities: list[Entity] = []
            seen_ent = set()
            for m in ms:
                if m.kind in ("PER", "ORG") and m.via not in ("coref", "title"):
                    a, b = m.name_span or (m.start, m.end)
                    text = sent[a:b] if m.name_span else m.text
                    k = (m.kind, norm(text))
                    if k not in seen_ent:
                        seen_ent.add(k)
                        entities.append(Entity(
                            kind=m.kind,
                            text=text,
                            id=m.id,
                            start=a,
                            end=b,
                            conf=m.conf,
                            source=m.via or "gazetteer",
                            absorbed=m.absorbed,
                            roles=list(m.roles),
                        ))

            # --- Tầng 5 & 6: Relation & Event Argument Extraction ---
            relations: list[Relation] = []
            for r in extract_sentence(sent, ms):
                args = (
                    extract_event_arguments(
                        sentence=sent,
                        event_type=r["rel"],
                        trigger=r.get("trigger", ""),
                        agent_text=r.get("src_text", ""),
                        target_text=r.get("dst_text", ""),
                    )
                    if self.config.extract_event_args
                    else {}
                )
                relations.append(Relation(
                    rel=r["rel"],
                    src=r["src"],
                    dst=r["dst"],
                    src_text=r.get("src_text", ""),
                    dst_text=r.get("dst_text", ""),
                    src_label=r.get("src_label", "Person"),
                    dst_label=r.get("dst_label", "Organization"),
                    trigger=r.get("trigger", ""),
                    conf=float(r.get("conf", 0.9)),
                    passive=bool(r.get("passive", False)),
                    role=r.get("role", ""),
                    source="rule",
                    arguments=args,
                ))

            # GIU_CHUC_VU từ appositive của ner_link
            giu_dicts = []
            for m in ms:
                if m.kind == "PER" and m.via != "coref":
                    for role, oid in m.roles:
                        oname = self.linker.org_name.get(oid) or self.linker.new_orgs.get(oid, {}).get("name", oid)
                        giu_dicts.append({"agent": m.text, "target": oname, "role": role})
                        relations.append(Relation(
                            rel=GIU,
                            src=m.id,
                            dst=oid,
                            src_text=m.text,
                            dst_text=oname,
                            src_label="Person",
                            dst_label="Organization",
                            trigger="appositive",
                            conf=round(min(m.conf, 0.9), 2),
                            role=role,
                            source="appositive",
                        ))

            # --- Tầng 3: Title-Chain Parser (bổ sung GIU_CHUC_VU + thực thể neo nguyên văn trong câu) ---
            if self.config.use_title_chain:
                person_ids = {norm(e.text): e.id for e in entities if e.kind == "PER"}
                for v in extract_giu(sent, [e.text for e in entities if e.kind == "PER"], ctx_sents):
                    candidates = self.linker.per_lookup.get(v["agent"], set())
                    if v["agent"] in HISTORICAL_OR_FOREIGN or (candidates and candidates <= self.linker.per_historical):
                        continue
                    if not any(same_giu(v, x) for x in giu_dicts):
                        giu_dicts.append(v)
                        pid = person_ids.get(norm(v["agent"])) or "per:news:" + slug(v["agent"])
                        oid = self.linker.org_lookup.get(v["target"].lower(), "org:" + slug(v["target"])) if v["target"] else ""
                        relations.append(Relation(
                            rel=GIU,
                            src=pid,
                            dst=oid,
                            src_text=v["agent"],
                            dst_text=v["target"],
                            src_label="Person",
                            dst_label="Organization",
                            trigger="title_chain",
                            conf=0.9,
                            role=v.get("role", ""),
                            source="title_chain",
                        ))
                    if v["agent"] and _in_sentence(v["agent"], sent):
                        if not any(e.kind == "PER" and norm(e.text) == norm(v["agent"]) for e in entities):
                            a, b = _find_span(v["agent"], sent)
                            entities.append(Entity(
                                kind="PER", text=v["agent"], id="per:news:" + slug(v["agent"]),
                                start=a, end=b, conf=0.88, source="title_chain",
                            ))
                    if v["target"] and _in_sentence(v["target"], sent) and org_ok(v["target"]):
                        if not any(e.kind == "ORG" and overlap(e.text, v["target"]) for e in entities):
                            a, b = _find_span(v["target"], sent)
                            oid = self.linker.org_lookup.get(v["target"].lower(), "org:" + slug(v["target"]))
                            entities.append(Entity(
                                kind="ORG", text=v["target"], id=oid,
                                start=a, end=b, conf=0.85, source="title_chain",
                            ))

            results.append(ExtractionResult(
                sentence=sent, entities=entities, relations=relations, routed_to_vncorenlp=i in routed,
            ))

        return results
