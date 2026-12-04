"""
實作層 · RAG（檢索）— 把 knowledge/ 底下的文件建成向量索引，並提供檢索。

對外露出：
  - build_index(): 開機時呼叫一次，讀 knowledge/*.txt → 切段 → embedding → 存成向量庫。
  - retrieve(question, k): 問題轉向量，回傳最相近、且相似度夠高的幾段。
    會在後端印出「撈到哪幾段 + 分數」，方便你 debug RAG 為什麼答成那樣。
"""

import os
import glob

import numpy as np
from sentence_transformers import SentenceTransformer

import config


_model = SentenceTransformer(config.EMBED_MODEL)

_chunks: list[str] = []
_vecs: np.ndarray | None = None


def _load_corpus() -> list[str]:
    """讀 knowledge/*.txt，用空行切段；# 開頭的行當註解跳過。"""
    texts: list[str] = []
    for path in sorted(glob.glob(os.path.join(config.KNOWLEDGE_DIR, "*.txt"))):
        if path.endswith(".example.txt"):
            continue            # 跳過空白範本（例如 about_me.example.txt），只索引真資料
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        for para in raw.split("\n\n"):
            para = "\n".join(line for line in para.splitlines()
                             if not line.strip().startswith("#")).strip()
            if para:
                texts.append(para)
    return texts


def build_index() -> None:
    """建立索引（做一次）：讀文件 → 每段轉向量 → 存成向量庫。"""
    global _chunks, _vecs
    _chunks = _load_corpus()
    _vecs = _model.encode(_chunks, normalize_embeddings=True) if _chunks else None
    print(f"[rag] 建立索引完成，共 {len(_chunks)} 段")


def retrieve(question: str, k: int = 5, min_score: float = 0.25) -> list[str]:
    """
    撈最相關的段落：問題轉向量 → 算餘弦相似度 → 取前 k，但低於門檻的丟掉。
    會印出撈到的段落與分數，讓你看清楚 AI 到底拿到什麼參考資料。
    """
    if _vecs is None or not _chunks:
        return []
    q_vec = _model.encode([question], normalize_embeddings=True)[0]
    scores = _vecs @ q_vec
    order = np.argsort(scores)[::-1][:k]
    ranked = [(_chunks[i], float(scores[i])) for i in order]
    # debug：撈到哪幾段、各多少分（✓ = 有通過門檻、會塞給 AI）
    preview = [(f"{'✓' if s >= min_score else '✗'}{round(s, 2)}", c[:14] + "…")
               for c, s in ranked]
    print(f"[rag] 問「{question[:20]}」撈到：{preview}")
    return [c for c, s in ranked if s >= min_score]


build_index()
