# -*- coding: utf-8 -*-
"""Wrapper gọi VnCoreNLP-1.2 (wseg, pos, ner, parse) qua Java CLI ở chế độ batch.

Thiết kế dùng Java CLI trực tiếp thay vì pyjnius để:
- Tránh lỗi chặn file .pyd của Windows Application Control / Smart App Control.
- Xử lý hàng loạt câu trong một lần khởi chạy JVM duy nhất (nhanh hơn nhiều so với gọi từng câu).
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_DIR = ROOT / "models" / "vncorenlp"


def extract_ner_spans(tokens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gộp các token BIO của VnCoreNLP thành danh sách thực thể PER / ORG / LOC."""
    spans: list[dict[str, Any]] = []
    cur_type = ""
    cur_words: list[str] = []
    cur_indices: list[int] = []

    def flush():
        nonlocal cur_type, cur_words, cur_indices
        if cur_type and cur_words:
            text = " ".join(w.replace("_", " ") for w in cur_words).strip()
            spans.append({
                "type": cur_type,
                "text": text,
                "token_indices": list(cur_indices),
            })
        cur_type, cur_words, cur_indices = "", [], []

    for tok in tokens:
        label = tok.get("nerLabel", "O")
        if label.startswith("B-"):
            flush()
            cur_type = label[2:]
            cur_words = [tok["wordForm"]]
            cur_indices = [tok["index"]]
        elif label.startswith("I-") and cur_type == label[2:]:
            cur_words.append(tok["wordForm"])
            cur_indices.append(tok["index"])
        else:
            flush()
    flush()
    return spans


class VnCoreNLPBatch:
    def __init__(
        self,
        model_dir: Path | str = DEFAULT_MODEL_DIR,
        annotators: tuple[str, ...] = ("wseg", "pos", "ner", "parse"),
        max_heap: str = "-Xmx2g",
    ):
        self.model_dir = Path(model_dir)
        self.jar_path = self.model_dir / "VnCoreNLP-1.2.jar"
        if not self.jar_path.exists():
            raise FileNotFoundError(f"Không tìm thấy {self.jar_path}")
        self.annotators = annotators
        self.max_heap = max_heap

    def annotate_sentences(self, sentences: list[str]) -> list[list[dict[str, Any]]]:
        """Phân tích danh sách câu trong 1 lần gọi JVM.

        Mỗi câu đầu vào được ghi trên 1 dòng; nếu VnCoreNLP tách thành nhiều câu con,
        các token được gộp lại theo đúng thứ tự câu gốc (dùng mốc đánh dấu dòng).
        """
        if not sentences:
            return []
        marker_prefix = "SENTMARKER"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            fin = tmp_dir / "input.txt"
            fout = tmp_dir / "output.txt"
            lines = []
            for idx, s in enumerate(sentences):
                clean_s = " ".join((s or "").splitlines()).strip()
                lines.append(f"{marker_prefix}{idx} {clean_s}")
            fin.write_text("\n".join(lines) + "\n", encoding="utf-8")

            cmd = [
                "java",
                self.max_heap,
                "-jar",
                str(self.jar_path),
                "-fin",
                str(fin),
                "-fout",
                str(fout),
                "-annotators",
                ",".join(self.annotators),
            ]
            res = subprocess.run(
                cmd,
                cwd=str(self.model_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if res.returncode != 0:
                raise RuntimeError(f"VnCoreNLP lỗi (exit {res.returncode}): {res.stderr[:500]}")

            raw = fout.read_text(encoding="utf-8")

        grouped: list[list[dict[str, Any]]] = [[] for _ in range(len(sentences))]
        cur_idx = -1
        for block in raw.strip().split("\n\n"):
            if not block.strip():
                continue
            toks = []
            for line in block.splitlines():
                parts = line.replace("\t\t", "\t").split("\t")
                if len(parts) < 6:
                    continue
                toks.append({
                    "index": int(parts[0]),
                    "wordForm": parts[1],
                    "posTag": parts[2],
                    "nerLabel": parts[3],
                    "head": int(parts[4]) if parts[4].isdigit() else 0,
                    "depLabel": parts[5],
                })
            if not toks:
                continue
            first_w = toks[0]["wordForm"]
            if first_w.startswith(marker_prefix) and first_w[len(marker_prefix):].isdigit():
                cur_idx = int(first_w[len(marker_prefix):])
                toks = toks[1:]
            if 0 <= cur_idx < len(sentences):
                grouped[cur_idx].extend(toks)
        return grouped


def filter_vncorenlp_candidates(
    tokens: list[dict[str, Any]],
    vn_surnames: set[str],
    org_validator,
) -> list[dict[str, Any]]:
    """Lọc ứng viên PER/ORG chất lượng cao từ đầu ra VnCoreNLP để bổ trợ cho Gazetteer/Regex.

    - PER: yêu cầu >= 3 âm tiết (tránh địa danh/năm âm lịch 2 chữ như 'Hà Thành', 'Đinh Mùi'),
      bắt đầu bằng họ Việt Nam và viết hoa các âm tiết.
    - ORG: yêu cầu >= 4 ký tự và vượt qua bộ lọc org_validator (chặn địa danh, văn bản, cụm chung).
    """
    out: list[dict[str, Any]] = []
    for sp in extract_ner_spans(tokens):
        txt = sp["text"].strip(" ,.;:()\"“”")
        if sp["type"] == "PER":
            parts = txt.split()
            if len(parts) in (3, 4) and parts[0] in vn_surnames and all(p[:1].isupper() for p in parts):
                out.append({"type": "PER", "text": txt, "token_indices": sp["token_indices"]})
        elif sp["type"] == "ORG":
            if len(txt) >= 4 and org_validator(txt):
                out.append({"type": "ORG", "text": txt, "token_indices": sp["token_indices"]})
    return out
