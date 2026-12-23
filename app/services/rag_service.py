"""RAG service for restaurant info (parking, spaces, deposit policy) and menu
(ingredients, allergens, spice options). Uses ChromaDB when installed & populated,
otherwise falls back transparently to accent-insensitive TF-IDF over JSON dumps."""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from app.core.config import MENU_PATH, POLICY_DIR


def _load_policy_markdowns(policy_dir: Path) -> list[dict[str, Any]]:
    """Loads policy docs from `harness/policy/*.md`, chunking each file by `## ` headings."""
    docs: list[dict[str, Any]] = []
    if not policy_dir.exists():
        return docs
    for md_file in sorted(policy_dir.glob("*.md")):
        raw = md_file.read_text(encoding="utf-8")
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
                        "source": f"harness/policy/{md_file.name}#{slug}",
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
                    "source": f"harness/policy/{md_file.name}",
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


class _TFIDFIndex:
    def __init__(self, docs: list[dict[str, Any]], text_fn) -> None:
        self.docs = docs
        self.counters = [Counter(_tokenize(text_fn(d))) for d in docs]
        n = len(self.counters) or 1
        df: Counter[str] = Counter()
        for c in self.counters:
            for t in c:
                df[t] += 1
        self.idf = {t: math.log((1 + n) / (1 + cnt)) + 1.0 for t, cnt in df.items()}

    def _cosine(self, q: Counter[str], d: Counter[str]) -> float:
        dot = qn = dn = 0.0
        for t, qc in q.items():
            w = qc * self.idf.get(t, 1.0)
            qn += w * w
            if t in d:
                dot += w * (d[t] * self.idf.get(t, 1.0))
        for t, dc in d.items():
            dw = dc * self.idf.get(t, 1.0)
            dn += dw * dw
        return 0.0 if qn == 0.0 or dn == 0.0 else dot / (math.sqrt(qn) * math.sqrt(dn))

    def search(self, query: str, top_k: int = 3, min_score: float = 0.05) -> list[dict[str, Any]]:
        qc = Counter(_tokenize(query))
        scored = []
        for doc, dc in zip(self.docs, self.counters):
            sc = self._cosine(qc, dc)
            if sc >= min_score:
                scored.append((sc, doc))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [{**doc, "score": round(sc, 4)} for sc, doc in scored[:top_k]]


class RAGService:
    def __init__(
        self,
        policy_dir: Path = POLICY_DIR,
        menu_path: Path = MENU_PATH,
    ) -> None:
        self.info_docs: list[dict[str, Any]] = _load_policy_markdowns(policy_dir)
        self.menu_items: list[dict[str, Any]] = json.loads(menu_path.read_text(encoding="utf-8"))
        self.backend_name = "local-tfidf"
        self._info_index = _TFIDFIndex(
            self.info_docs,
            lambda d: f"{d['title']} {d['topic']} {d['content']}",
        )
        self._menu_index = _TFIDFIndex(
            self.menu_items,
            lambda m: (
                f"{m['name']} {m['category']} {' '.join(m['ingredients'])} "
                f"{' '.join(m['allergens'])} {' '.join(m['options'])} {m['description']}"
            ),
        )
        self._chroma_info = self._try_chroma(menu_path.parent / "chroma", "restaurant_info_v1")
        self._chroma_menu = self._try_chroma(menu_path.parent / "chroma", "menu_v1")
        if self._chroma_info is not None or self._chroma_menu is not None:
            self.backend_name = "chromadb"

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
        return self._query_chroma(self._chroma_info, query, top_k, "content") or self._info_index.search(query, top_k=top_k)

    def search_menu(self, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        return self._query_chroma(self._chroma_menu, query, top_k, "description") or self._menu_index.search(query, top_k=top_k)

    def match_menu_item(self, name: str) -> dict[str, Any] | None:
        hits = self.search_menu(name, top_k=1)
        return hits[0] if hits else None


_rag_instance: RAGService | None = None


def get_rag_service() -> RAGService:
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = RAGService()
    return _rag_instance
