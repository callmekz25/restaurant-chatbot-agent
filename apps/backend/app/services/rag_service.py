"""RAG service for restaurant info (BM25 over policy markdowns) and menu
(Hybrid RRF combining Gemini vector embeddings and BM25 over SQLite `menu_items`,
with automatic BM25 fallback when `GEMINI_API_KEY` is unset or unavailable)."""
from __future__ import annotations

import math
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from app.core.config import MENU_PATH, POLICY_DIR, get_settings
from app.repositories.menu_repo import (
    get_menu_items_by_ids,
    list_menu_embeddings,
    list_menu_items,
    upsert_menu_embedding,
)
from app.services.embedding_service import cosine_similarity, embed_text


def _load_policy_markdowns(policy_dir: Path) -> list[dict[str, Any]]:
    """Loads policy docs from `policy/*.md`, chunking each file by `## ` headings."""
    docs: list[dict[str, Any]] = []
    if not policy_dir.exists():
        return docs
    for md_file in sorted(policy_dir.glob("*.md")):
        raw = md_file.read_text(encoding="utf-8")
        updated_date = time.strftime("%Y-%m-%d", time.gmtime(md_file.stat().st_mtime))
        # Split on level-2 headings (`## Title`)
        sections = re.split(r"(?m)^##\s+", raw)
        if len(sections) > 1:
            for idx, sec in enumerate(sections[1:], start=1):
                lines = sec.splitlines()
                title = lines[0].strip()
                body = "\n".join(lines[1:]).strip()
                if not body:
                    continue
                slug = re.sub(r"[^a-z0-9]+", "-", _strip_accents(title)).strip("-")
                docs.append(
                    {
                        "doc_id": f"{md_file.stem}::{idx:02d}",
                        "category": "restaurant_info",
                        "topic": slug,
                        "title": title,
                        "updated_date": updated_date,
                        "source": f"policy/{md_file.name}#{slug}",
                        "content": body,
                    }
                )
        else:
            docs.append(
                {
                    "doc_id": md_file.stem,
                    "category": "restaurant_info",
                    "topic": md_file.stem,
                    "title": md_file.stem.replace("-", " ").title(),
                    "updated_date": updated_date,
                    "source": f"policy/{md_file.name}",
                    "content": raw.strip(),
                }
            )
    return docs


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d")


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", _strip_accents(text))
    bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    return tokens + bigrams


class _BM25Index:
    """Okapi BM25 index over accent-insensitive unigrams + bigrams."""

    def __init__(self, docs: list[dict[str, Any]], text_fn, k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.counters = [Counter(_tokenize(text_fn(d))) for d in docs]
        self.doc_lens = [sum(c.values()) for c in self.counters]
        self.avgdl = (sum(self.doc_lens) / len(self.doc_lens)) if self.doc_lens else 1.0
        n = len(self.counters)
        df: Counter[str] = Counter()
        for c in self.counters:
            for t in c:
                df[t] += 1
        # Robertson-Sparck Jones IDF smoothed to stay strictly positive
        self.idf = {t: math.log(1.0 + (n - cnt + 0.5) / (cnt + 0.5)) for t, cnt in df.items()}

    def _score(self, query_tokens: list[str], doc_counter: Counter[str], doc_len: int) -> float:
        score = 0.0
        denom_norm = self.k1 * (1.0 - self.b + self.b * (doc_len / self.avgdl))
        for t in query_tokens:
            tf = doc_counter.get(t, 0)
            if tf == 0:
                continue
            idf = self.idf.get(t, 0.0)
            score += idf * (tf * (self.k1 + 1.0)) / (tf + denom_norm)
        return score

    def search(self, query: str, top_k: int = 3, min_score: float = 0.1) -> list[dict[str, Any]]:
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        scored = []
        for doc, dc, dl in zip(self.docs, self.counters, self.doc_lens):
            sc = self._score(q_tokens, dc, dl)
            if sc >= min_score:
                scored.append((sc, doc))
        scored.sort(key=lambda pair: (round(pair[0], 4), str(pair[1].get("updated_date") or "")), reverse=True)
        return [{**doc, "score": round(sc, 4)} for sc, doc in scored[:top_k]]


MIN_VECTOR_COSINE = 0.63
RRF_K = 60


def _rrf_fuse(
    vec_hits: list[dict[str, Any]],
    bm25_hits: list[dict[str, Any]],
    *,
    id_key: str,
    top_k: int,
    k: int = RRF_K,
) -> list[dict[str, Any]]:
    """Fuse vector and BM25 ranked lists via Reciprocal Rank Fusion (RRF)."""
    scores: dict[str, float] = {}
    items_by_id: dict[str, dict[str, Any]] = {}
    for rank, item in enumerate(vec_hits, start=1):
        key = str(item.get(id_key) or "")
        if not key:
            continue
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
        items_by_id.setdefault(key, item)
    for rank, item in enumerate(bm25_hits, start=1):
        key = str(item.get(id_key) or "")
        if not key:
            continue
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
        items_by_id.setdefault(key, item)
    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)[:top_k]
    return [{**items_by_id[key], "score": round(sc, 4)} for key, sc in ranked]


def _menu_search_text(m: dict[str, Any]) -> str:
    return (
        f"{m['name']} {m['category']} {' '.join(m['ingredients'])} "
        f"{' '.join(m['options'])} {m['description']}"
    )


class RAGService:
    def __init__(
        self,
        policy_dir: Path = POLICY_DIR,
        menu_path: Path = MENU_PATH,
    ) -> None:
        self.info_docs: list[dict[str, Any]] = _load_policy_markdowns(policy_dir)
        self.backend_name = "sqlite+bm25"
        self._info_index = _BM25Index(
            self.info_docs,
            lambda d: f"{d['title']} {d['topic']} {d['content']}",
        )
        self.menu_items: list[dict[str, Any]] = []
        self._menu_index = _BM25Index([], _menu_search_text)
        self.reload_menu()
        self._chroma_info = self._try_chroma(menu_path.parent / "chroma", "restaurant_info_v1")
        self._chroma_menu = self._try_chroma(menu_path.parent / "chroma", "menu_v1")
        if self._chroma_info is not None or self._chroma_menu is not None:
            self.backend_name = "chromadb"

    def reload_menu(self) -> None:
        """Tải lại dữ liệu thực đơn từ bảng SQLite `menu_items` và dựng lại chỉ mục BM25 fallback."""
        self.menu_items = list_menu_items()
        self._menu_index = _BM25Index(self.menu_items, _menu_search_text)

    def embed_all_menu_items(self, force: bool = False) -> int:
        """Embed toàn bộ món trong bảng `menu_items` bằng Gemini và lưu `(item_id, vector)` vào `menu_embeddings`."""
        settings = get_settings()
        if not settings.has_gemini_api_key:
            return 0
        model = settings.gemini_embedding_model
        existing = {} if force else dict(list_menu_embeddings(model))
        embedded_count = 0
        for item in list_menu_items():
            if not force and item["item_id"] in existing:
                continue
            vec = embed_text(_menu_search_text(item), settings, task_type="RETRIEVAL_DOCUMENT")
            if vec is not None:
                upsert_menu_embedding(item["item_id"], model, vec)
                embedded_count += 1
        return embedded_count

    def _search_menu_by_vector(
        self,
        query: str,
        top_k: int,
        *,
        min_score: float = MIN_VECTOR_COSINE,
    ) -> list[dict[str, Any]]:
        """Tìm top-K `item_id` bằng Gemini embedding + cosine, sau đó truy vấn dữ liệu gốc từ SQLite."""
        settings = get_settings()
        if not settings.has_gemini_api_key:
            return []
        self.embed_all_menu_items(force=False)
        vectors = list_menu_embeddings(settings.gemini_embedding_model)
        if not vectors:
            return []
        q_vec = embed_text(query, settings, task_type="RETRIEVAL_QUERY")
        if q_vec is None:
            return []
        scored = sorted(
            (
                (sc, item_id)
                for item_id, vec in vectors
                if (sc := cosine_similarity(q_vec, vec)) >= min_score
            ),
            key=lambda pair: pair[0],
            reverse=True,
        )[:top_k]
        if not scored:
            return []
        top_ids = [item_id for _, item_id in scored]
        rows_by_id = get_menu_items_by_ids(top_ids)
        return [
            {**rows_by_id[item_id], "score": round(sc, 4)}
            for sc, item_id in scored
            if item_id in rows_by_id
        ]

    @staticmethod
    def _try_chroma(chroma_dir: Path, collection_name: str) -> Any:
        try:
            import chromadb  # type: ignore[import-not-found]

            if not chroma_dir.exists():
                return None
            col = chromadb.PersistentClient(path=str(chroma_dir)).get_collection(collection_name)
            return col if col.count() > 0 else None
        except Exception:
            return None

    @staticmethod
    def _query_chroma(collection: Any, query: str, top_k: int, text_field: str) -> list[dict[str, Any]]:
        """Truy vấn ChromaDB; trả danh sách rỗng khi lỗi hoặc không có kết quả để fallback sang TF-IDF."""
        if collection is None:
            return []
        try:
            res = collection.query(query_texts=[query], n_results=top_k)
            docs = res.get("documents", [[]])[0]
            metas = res.get("metadatas", [[]])[0]
            dists = res.get("distances", [[]])[0]
            return [
                {**meta, text_field: doc, "score": round(max(0.0, 1.0 - float(dist)), 4)}
                for doc, meta, dist in zip(docs, metas, dists)
            ]
        except Exception:
            return []

    def search_info(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        unigrams = re.findall(r"[a-z0-9]+", _strip_accents(query))
        min_score = 2.0 if len(unigrams) >= 3 else 1.0
        return self._query_chroma(self._chroma_info, query, top_k, "content") or self._info_index.search(
            query, top_k=top_k, min_score=min_score
        )

    def search_menu(self, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        candidate_k = max(top_k * 3, 10)
        vec_hits = self._search_menu_by_vector(query, candidate_k)
        bm25_hits = self._menu_index.search(query, top_k=candidate_k)
        if vec_hits and bm25_hits:
            self.last_menu_backend = "sqlite+hybrid-rrf"
            return _rrf_fuse(vec_hits, bm25_hits, id_key="item_id", top_k=top_k)
        if vec_hits:
            self.last_menu_backend = "sqlite+gemini-embedding"
            return vec_hits[:top_k]
        chroma_hits = self._query_chroma(self._chroma_menu, query, top_k, "description")
        if chroma_hits:
            self.last_menu_backend = "chromadb"
            return chroma_hits
        self.last_menu_backend = "sqlite+bm25"
        return bm25_hits[:top_k]

    def match_menu_item(self, name: str) -> dict[str, Any] | None:
        hits = self.search_menu(name, top_k=1)
        return hits[0] if hits else None


_rag_instance: RAGService | None = None


def get_rag_service() -> RAGService:
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = RAGService()
    return _rag_instance
