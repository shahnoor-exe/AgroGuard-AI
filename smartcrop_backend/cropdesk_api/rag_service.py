"""Hybrid RAG service (Qdrant + FastEmbed ONNX + BM25 RRF) over approved ICAR/SAU references."""

import json
import logging
import re
from typing import Any, Dict, List, Optional

from rank_bm25 import BM25Okapi

from .config import settings
from .db import get_db, init_db, utc_now_iso
from .translations import translate_reference_doc

logger = logging.getLogger(__name__)

COLLECTION_NAME = "icar_sau_advisories"


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class HybridRAGService:
    """Indexes verified ICAR/SAU documents and performs hybrid dense+BM25 retrieval."""

    def __init__(self) -> None:
        self.docs: List[Dict[str, Any]] = []
        self.bm25: Optional[BM25Okapi] = None
        self.embedder = None
        self.qdrant = None
        self._vectors_ready = False
        self._load_corpus()
        self._init_bm25()

    def _load_corpus(self) -> None:
        corpus_file = settings.corpus_dir / "icar_sau_corpus.json"
        if not corpus_file.exists():
            logger.warning("Reference corpus missing at %s", corpus_file)
            return
        with open(corpus_file, "r", encoding="utf-8") as f:
            self.docs = json.load(f)

        # Sync into SQLite reference_documents table
        init_db()
        now = utc_now_iso()
        with get_db() as conn:
            for d in self.docs:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO reference_documents
                    (id, title, source_org, crop, disease_or_issue, section_or_page, license_note, content_json, ingested_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        d["doc_id"],
                        d["title"],
                        d["source_org"],
                        d["crop"],
                        d["disease_or_issue"],
                        d["section_or_page"],
                        "Verified Public Agricultural Extension Reference",
                        json.dumps(d, ensure_ascii=False),
                        now,
                    ),
                )

    def _doc_text(self, d: Dict[str, Any]) -> str:
        return " ".join(
            [
                d.get("crop", ""),
                d.get("disease_or_issue", ""),
                d.get("pathogen_or_factor", ""),
                " ".join(d.get("growth_stages", [])),
                " ".join(d.get("favorable_weather", [])),
                " ".join(d.get("symptoms", [])),
                " ".join(d.get("cultural_controls", [])),
                " ".join(d.get("approved_chemicals_and_doses", [])),
                d.get("verbatim_quote", ""),
            ]
        )

    def _init_bm25(self) -> None:
        if not self.docs:
            return
        tokenized = [_tokenize(self._doc_text(d)) for d in self.docs]
        self.bm25 = BM25Okapi(tokenized)

    def _ensure_vector_index(self) -> bool:
        if self._vectors_ready:
            return True
        if not self.docs:
            return False
        try:
            from fastembed import TextEmbedding
            from qdrant_client import QdrantClient
            from qdrant_client.models import Distance, PointStruct, VectorParams

            self.embedder = TextEmbedding(model_name=settings.embedding_model_name)
            self.qdrant = QdrantClient(path=str(settings.qdrant_dir))

            texts = [f"passage: {self._doc_text(d)}" for d in self.docs]
            embeddings = list(self.embedder.embed(texts))
            dim = len(embeddings[0])

            existing = [c.name for c in self.qdrant.get_collections().collections]
            if COLLECTION_NAME in existing:
                self.qdrant.delete_collection(COLLECTION_NAME)
            self.qdrant.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )
            points = [
                PointStruct(id=idx + 1, vector=vec.tolist(), payload={"doc_id": d["doc_id"], "crop": d["crop"]})
                for idx, (d, vec) in enumerate(zip(self.docs, embeddings))
            ]
            self.qdrant.upsert(collection_name=COLLECTION_NAME, points=points)
            self._vectors_ready = True
            logger.info("Qdrant + FastEmbed index ready (%d docs, dim=%d)", len(points), dim)
            return True
        except Exception as exc:
            logger.warning("Vector index unavailable, using BM25 lexical retrieval: %s", exc)
            return False

    def warm_index(self) -> Dict[str, Any]:
        ok = self._ensure_vector_index()
        return {"docs_loaded": len(self.docs), "bm25_ready": self.bm25 is not None, "vector_ready": ok}

    def list_references(self, crop: Optional[str] = None, lang: str = "en") -> List[Dict[str, Any]]:
        if not crop or crop.lower() == "all":
            items = self.docs
        else:
            items = [d for d in self.docs if d["crop"].lower() == crop.strip().lower()]
        return [translate_reference_doc(d, lang) for d in items]

    def search(self, query: str, crop: Optional[str] = None, top_k: int = 5, lang: str = "en") -> List[Dict[str, Any]]:
        if not self.docs:
            return []

        candidate_indices = [
            i for i, d in enumerate(self.docs)
            if not crop or crop.lower() in ("all", "unknown", "") or d["crop"].lower() == crop.strip().lower()
        ]
        if not candidate_indices:
            return []

        # 1. BM25 lexical ranking
        bm25_ranks: Dict[str, int] = {}
        if self.bm25 is not None:
            q_tokens = _tokenize(query)
            scores = self.bm25.get_scores(q_tokens)
            ranked_bm25 = sorted(candidate_indices, key=lambda i: scores[i], reverse=True)
            for rank, idx in enumerate(ranked_bm25):
                if scores[idx] > 0 or len(bm25_ranks) < top_k:
                    bm25_ranks[self.docs[idx]["doc_id"]] = rank + 1

        # 2. Dense vector ranking (Qdrant + FastEmbed)
        dense_ranks: Dict[str, int] = {}
        if self._ensure_vector_index() and self.embedder is not None and self.qdrant is not None:
            try:
                q_vec = next(self.embedder.embed([f"query: {query}"])).tolist()
                hits = self.qdrant.query_points(
                    collection_name=COLLECTION_NAME,
                    query=q_vec,
                    limit=len(self.docs),
                ).points
                rank_num = 1
                allowed_ids = {self.docs[i]["doc_id"] for i in candidate_indices}
                for h in hits:
                    doc_id = h.payload.get("doc_id")
                    if doc_id in allowed_ids:
                        dense_ranks[doc_id] = rank_num
                        rank_num += 1
            except Exception as exc:
                logger.warning("Dense search fallback to BM25: %s", exc)

        # 3. Reciprocal Rank Fusion (RRF)
        rrf_k = 60.0
        doc_map = {d["doc_id"]: d for d in self.docs}
        scored: List[Dict[str, Any]] = []
        for idx in candidate_indices:
            doc_id = self.docs[idx]["doc_id"]
            score = 0.0
            if doc_id in bm25_ranks:
                score += 1.0 / (rrf_k + bm25_ranks[doc_id])
            if doc_id in dense_ranks:
                score += 1.2 / (rrf_k + dense_ranks[doc_id])
            scored.append(
                {
                    "doc": translate_reference_doc(doc_map[doc_id], lang),
                    "rrf_score": round(score, 5),
                    "bm25_rank": bm25_ranks.get(doc_id),
                    "dense_rank": dense_ranks.get(doc_id),
                }
            )

        scored.sort(key=lambda x: x["rrf_score"], reverse=True)
        return scored[:top_k]


rag_service = HybridRAGService()
