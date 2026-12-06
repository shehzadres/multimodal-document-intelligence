import hashlib
import math
import re
from collections import Counter
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Document, PageExtraction, DocumentChunk

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9._%/-]*", re.IGNORECASE)
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "by", "for", "from", "in",
    "is", "it", "of", "on", "or", "that", "the", "this", "to", "was", "were", "with",
}
VECTOR_SIZE = 256
CHUNK_WORDS = 220
OVERLAP_WORDS = 35


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text) if token.lower() not in STOP_WORDS]


def embed_text(text: str) -> list[float]:
    """Create a stable, dependency-free sparse lexical feature vector.

    This is a local retrieval fallback, not a pretrained semantic language model.
    A production semantic provider can replace it without changing the chunk contract.
    """
    tokens = tokenize(text)
    features = tokens + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    vector = [0.0] * VECTOR_SIZE
    counts = Counter(features)
    for feature, count in counts.items():
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest[:4], "little")
        index = value % VECTOR_SIZE
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(value * value for value in vector))
    return [round(value / norm, 8) for value in vector] if norm else vector


def cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return max(0.0, sum(a * b for a, b in zip(left, right)))


def _split_words(text: str, max_words: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS):
    words = text.split()
    if not words:
        return []
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + max_words, len(words))
        chunks.append((" ".join(words[start:end]), start, end))
        if end == len(words):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _page_segments(page: PageExtraction):
    segments = []
    blocks = page.blocks or []
    for block_index, block in enumerate(blocks):
        text = str(block.get("text") or "").strip()
        if not text:
            continue
        for chunk_text, start, end in _split_words(text):
            segments.append({
                "text": chunk_text,
                "source_type": str(block.get("source") or block.get("type") or "native"),
                "bbox": block.get("bbox"),
                "metadata": {
                    "block_index": block_index,
                    "block_type": block.get("type", "paragraph"),
                    "block_metadata": block.get("metadata") or {},
                    "word_start": start,
                    "word_end": end,
                },
            })
    if not segments and page.extracted_text.strip():
        for chunk_text, start, end in _split_words(page.extracted_text):
            segments.append({
                "text": chunk_text,
                "source_type": "ocr" if page.ocr_engine else "native",
                "bbox": None,
                "metadata": {"block_type": "page_text", "word_start": start, "word_end": end},
            })
    return segments


def index_document(db: Session, document_id: UUID) -> dict:
    document = db.get(Document, document_id)
    if document is None:
        raise LookupError("Document not found")
    pages = db.scalars(
        select(PageExtraction).where(PageExtraction.document_id == document_id)
        .order_by(PageExtraction.page_number)
    ).all()
    if not pages:
        raise ValueError("Extract this document before indexing it")

    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    chunk_index = 0
    for page in pages:
        page_offset = 0
        for segment in _page_segments(page):
            text = segment["text"].strip()
            if not text:
                continue
            db.add(DocumentChunk(
                document_id=document_id,
                page_extraction_id=page.id,
                page_number=page.page_number,
                chunk_index=chunk_index,
                text=text,
                token_count=len(tokenize(text)),
                start_char=page_offset,
                end_char=page_offset + len(text),
                source_type=segment["source_type"],
                bbox=segment["bbox"],
                metadata_json=segment["metadata"],
                embedding=embed_text(text),
                embedding_vector=embed_text(text),
            ))
            page_offset += len(text) + 1
            chunk_index += 1
    db.commit()
    return {
        "document_id": document.id,
        "filename": document.original_filename,
        "indexed_chunks": chunk_index,
        "total_words": sum(page.word_count for page in pages),
        "status": "indexed",
    }


def _bm25_scores(query: str, chunks: list[DocumentChunk]) -> list[float]:
    query_terms = tokenize(query)
    if not query_terms or not chunks:
        return [0.0] * len(chunks)
    documents = [tokenize(chunk.text) for chunk in chunks]
    doc_frequency = Counter(term for terms in documents for term in set(terms))
    average_length = sum(len(terms) for terms in documents) / max(len(documents), 1)
    scores = []
    total = len(documents)
    for terms in documents:
        frequencies = Counter(terms)
        score = 0.0
        for term in query_terms:
            frequency = frequencies[term]
            if not frequency:
                continue
            idf = math.log(1 + (total - doc_frequency[term] + 0.5) / (doc_frequency[term] + 0.5))
            denominator = frequency + 1.2 * (1 - 0.75 + 0.75 * len(terms) / max(average_length, 1))
            score += idf * frequency * 2.2 / denominator
        scores.append(score)
    maximum = max(scores, default=0.0)
    return [score / maximum if maximum else 0.0 for score in scores]


def search_document(db: Session, document_id: UUID, query: str, limit: int = 5) -> dict:
    document = db.get(Document, document_id)
    if document is None:
        raise LookupError("Document not found")
    chunks = db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
    ).all()
    if not chunks:
        raise ValueError("This document has not been indexed yet")

    query_vector = embed_text(query)
    lexical_scores = _bm25_scores(query, chunks)
    postgres_vectors = {}
    if db.get_bind().dialect.name == "postgresql":
        vector_rows = db.execute(
            select(
                DocumentChunk.id,
                (1 - DocumentChunk.embedding_vector.cosine_distance(query_vector)).label("similarity"),
            ).where(DocumentChunk.document_id == document_id, DocumentChunk.embedding_vector.is_not(None))
        ).all()
        postgres_vectors = {row.id: max(0.0, float(row.similarity)) for row in vector_rows}
    ranked = []
    for chunk, lexical in zip(chunks, lexical_scores):
        vector = postgres_vectors.get(chunk.id, cosine(query_vector, chunk.embedding))
        score = 0.70 * lexical + 0.30 * vector
        ranked.append((score, lexical, vector, chunk))
    ranked.sort(key=lambda item: (item[0], item[3].page_number), reverse=True)
    return {
        "document_id": document.id,
        "query": query,
        "indexed_chunks": len(chunks),
        "results": [
            {
                "chunk_id": chunk.id,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "score": round(score, 4),
                "lexical_score": round(lexical, 4),
                "vector_score": round(vector, 4),
                "source_type": chunk.source_type,
                "bbox": chunk.bbox,
                "metadata": chunk.metadata_json,
            }
            for score, lexical, vector, chunk in ranked[:limit]
        ],
    }


def answer_question(db: Session, document_id: UUID, question: str, limit: int = 5) -> dict:
    search = search_document(db, document_id, question, limit)
    results = search["results"]
    query_terms = set(tokenize(question))
    citations = []
    selected_sentences = []
    for result in results:
        if result["score"] < 0.12:
            continue
        sentences = re.split(r"(?<=[.!?])\s+|\n+", result["text"])
        best = sorted(
            (sentence.strip() for sentence in sentences if sentence.strip()),
            key=lambda sentence: len(query_terms.intersection(tokenize(sentence))),
            reverse=True,
        )
        excerpt = " ".join(best[:2])[:700]
        if not excerpt:
            continue
        citations.append({
            "page_number": result["page_number"],
            "chunk_id": result["chunk_id"],
            "excerpt": excerpt,
            "score": result["score"],
            "source_type": result["source_type"],
        })
        selected_sentences.append(excerpt)
    insufficient = not citations or max(item["score"] for item in citations) < 0.18
    if insufficient:
        answer = "I couldn't find enough supporting information in this document to answer reliably."
        citations = []
        confidence = "insufficient"
    else:
        answer = " ".join(selected_sentences[:3])
        confidence = "moderate" if citations[0]["score"] < 0.45 else "high"
    return {
        "document_id": document_id,
        "question": question,
        "answer": answer,
        "insufficient_evidence": insufficient,
        "citations": citations,
        "confidence": confidence,
    }
