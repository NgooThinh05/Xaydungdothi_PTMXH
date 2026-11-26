"""Vector Store cục bộ tối ưu hóa cho Hybrid GraphRAG (NumPy Float32 + JSON metadata).

Hoạt động không phụ thuộc ChromaDB/OpenTelemetry, độ chính xác Cosine tuyệt đối (Exact Nearest Neighbor)
với độ trễ < 2ms cho hàng chục nghìn vector 384 chiều.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


class VectorCollection:
    def __init__(self, name: str, embeddings: np.ndarray, ids: list[str], documents: list[str], metadatas: list[dict[str, Any]]):
        self.name = name
        self.embeddings = embeddings.astype(np.float32, copy=False)
        self.ids = ids
        self.documents = documents
        self.metadatas = metadatas

    def count(self) -> int:
        return len(self.ids)

    def query(self, query_embedding: list[float] | np.ndarray, n_results: int = 5) -> list[dict[str, Any]]:
        if len(self.ids) == 0:
            return []
        q = np.asarray(query_embedding, dtype=np.float32)
        norm = float(np.linalg.norm(q))
        if norm > 0:
            q = q / norm
        scores = self.embeddings @ q
        k = min(n_results, len(self.ids))
        top_idx = np.argpartition(-scores, k - 1)[:k]
        top_idx = top_idx[np.argsort(-scores[top_idx])]
        return [
            {
                "id": self.ids[int(i)],
                "score": float(scores[int(i)]),
                "document": self.documents[int(i)],
                "metadata": self.metadatas[int(i)],
            }
            for i in top_idx
        ]


class LocalVectorStore:
    def __init__(self, root_dir: Path | str):
        self.root = Path(root_dir)
        self.root.mkdir(parents=True, exist_ok=True)

    def save_collection(
        self,
        name: str,
        ids: list[str],
        documents: list[str],
        embeddings: np.ndarray,
        metadatas: list[dict[str, Any]],
    ) -> int:
        arr = np.asarray(embeddings, dtype=np.float32)
        # Chuẩn hóa L2 để tích vô hướng = Cosine Similarity
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        arr = arr / norms
        np.save(self.root / f"{name}.npy", arr)
        meta_payload = {"ids": ids, "documents": documents, "metadatas": metadatas}
        (self.root / f"{name}.json").write_text(
            json.dumps(meta_payload, ensure_ascii=False),
            encoding="utf-8",
        )
        return len(ids)

    def load_collection(self, name: str) -> VectorCollection:
        npy_path = self.root / f"{name}.npy"
        json_path = self.root / f"{name}.json"
        if not npy_path.exists() or not json_path.exists():
            raise FileNotFoundError(f"Collection '{name}' chưa được xây dựng tại {self.root}")
        arr = np.load(npy_path)
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        return VectorCollection(
            name=name,
            embeddings=arr,
            ids=payload["ids"],
            documents=payload["documents"],
            metadatas=payload["metadatas"],
        )
