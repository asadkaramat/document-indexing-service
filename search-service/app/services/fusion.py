def reciprocal_rank_fusion(
    semantic_results: list[dict],
    keyword_results: list[dict],
    k: int = 60,
) -> list[dict]:
    scores: dict[str, dict] = {}

    for rank, result in enumerate(semantic_results):
        doc_id = result["document_id"]
        if doc_id not in scores:
            scores[doc_id] = {
                "document_id": doc_id,
                "chunk_text": result["chunk_text"],
                "rrf_score": 0.0,
                "sources": set(),
            }
        scores[doc_id]["rrf_score"] += 1.0 / (k + rank + 1)
        scores[doc_id]["sources"].add("semantic")

    for rank, result in enumerate(keyword_results):
        doc_id = result["document_id"]
        if doc_id not in scores:
            scores[doc_id] = {
                "document_id": doc_id,
                "chunk_text": result["chunk_text"],
                "rrf_score": 0.0,
                "sources": set(),
            }
        scores[doc_id]["rrf_score"] += 1.0 / (k + rank + 1)
        scores[doc_id]["sources"].add("keyword")

    ranked = sorted(scores.values(), key=lambda x: x["rrf_score"], reverse=True)

    for item in ranked:
        s = item["sources"]
        item["source"] = "both" if len(s) == 2 else next(iter(s))
        item["score"] = round(item["rrf_score"], 4)
        del item["rrf_score"]
        del item["sources"]

    return ranked
