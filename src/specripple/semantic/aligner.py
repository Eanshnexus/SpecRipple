"""Hybrid semantic + lexical clause aligner using TF-IDF cosine similarity."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from specripple.schemas.requirements import TechnicalRequirement


@dataclass
class AlignmentPair:
    """Aligned original and revised requirements with similarity metadata."""

    orig: TechnicalRequirement | None
    rev: TechnicalRequirement | None
    score: float
    method: str


def _clause_text(req: TechnicalRequirement) -> str:
    return f"{req.parameter.replace('_', ' ')} {req.rating_semantic.replace('_', ' ')} {req.source_span.quote}"


def align_requirements(
    orig_reqs: list[TechnicalRequirement],
    rev_reqs: list[TechnicalRequirement],
    enable_semantic: bool = True,
) -> list[AlignmentPair]:
    """Align clauses across specification revisions, robust to clause reordering.

    - Strictly prevents cross-aligning distinct physical rating semantics
      (e.g. device_interrupting_capacity vs assembly_sccr).
    - When enable_semantic=False (Rule-only baseline B2), aligns only by exact clause_number
      or exact parameter match.
    """
    if not orig_reqs and not rev_reqs:
        return []
    if not orig_reqs:
        return [AlignmentPair(None, r, 0.0, "unmatched_introduced") for r in rev_reqs]
    if not rev_reqs:
        return [AlignmentPair(o, None, 0.0, "unmatched_removed") for o in orig_reqs]

    n_o, n_r = len(orig_reqs), len(rev_reqs)
    scores = np.zeros((n_o, n_r), dtype=float)

    if enable_semantic:
        orig_texts = [_clause_text(r) for r in orig_reqs]
        rev_texts = [_clause_text(r) for r in rev_reqs]
        vec_word = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
        vec_char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
        all_texts = orig_texts + rev_texts
        w_mat = vec_word.fit_transform(all_texts)
        c_mat = vec_char.fit_transform(all_texts)
        w_sim = cosine_similarity(w_mat[:n_o], w_mat[n_o:])
        c_sim = cosine_similarity(c_mat[:n_o], c_mat[n_o:])
        sem_sim = 0.55 * w_sim + 0.45 * c_sim
    else:
        sem_sim = np.zeros((n_o, n_r), dtype=float)

    for i, o in enumerate(orig_reqs):
        for j, r in enumerate(rev_reqs):
            # Guard: incompatible known rating semantics must never align
            if (
                o.rating_semantic != "unrecognized_semantic"
                and r.rating_semantic != "unrecognized_semantic"
                and o.rating_semantic != r.rating_semantic
            ):
                scores[i, j] = -1.0
                continue

            base = float(sem_sim[i, j]) if enable_semantic else 0.0
            param_bonus = 0.45 if (o.parameter == r.parameter and o.parameter != "unknown_parameter") else 0.0
            clause_bonus = 0.25 if (o.clause_number and o.clause_number == r.clause_number) else 0.0
            if enable_semantic:
                scores[i, j] = min(1.0, 0.55 * base + param_bonus + clause_bonus * 0.4)
            else:
                # Rule-only B2: requires exact clause_number AND exact parameter match
                if o.clause_number and o.clause_number == r.clause_number and o.parameter == r.parameter:
                    scores[i, j] = 0.90
                else:
                    scores[i, j] = -1.0

    # Greedy maximum-weight bipartite matching above threshold
    candidates: list[tuple[float, int, int]] = []
    threshold = 0.42 if enable_semantic else 0.50
    for i in range(n_o):
        for j in range(n_r):
            if scores[i, j] >= threshold:
                candidates.append((scores[i, j], i, j))
    candidates.sort(reverse=True)

    used_o: set[int] = set()
    used_r: set[int] = set()
    pairs: list[AlignmentPair] = []

    for sc, i, j in candidates:
        if i in used_o or j in used_r:
            continue
        used_o.add(i)
        used_r.add(j)
        method = "hybrid_tfidf_semantic_param" if enable_semantic else "rule_clause_exact"
        pairs.append(AlignmentPair(orig_reqs[i], rev_reqs[j], round(sc, 4), method))

    for i, o in enumerate(orig_reqs):
        if i not in used_o:
            pairs.append(AlignmentPair(o, None, 0.0, "unmatched_removed"))
    for j, r in enumerate(rev_reqs):
        if j not in used_r:
            pairs.append(AlignmentPair(None, r, 0.0, "unmatched_introduced"))

    return pairs
