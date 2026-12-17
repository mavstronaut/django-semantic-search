"""Offline retrieval evaluation against a labelled set of questions.

``eval/queries.jsonl`` holds questions about the demo handbook in
``eval/corpus/``, each labelled with the document(s) that answer it. Kinds:

* ``paraphrase``: shares almost no words with its answer
* ``keyword``: hinges on an exact token, such as a form number
* ``mixed``: an ordinary question with some word overlap
* ``none``: the handbook doesn't answer it, so the right result is nothing

Metrics are per document: Hit@k (is a right document in the top k), MRR@10
(1 / rank of the first right document) and, for ``none`` questions, how often
the search correctly returned nothing.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings

from .ingest import ingest_path
from .models import Document
from .retrieval import Mode, search

EVAL_DIR = Path(settings.BASE_DIR) / "eval"
KINDS = ("paraphrase", "keyword", "mixed", "none")


@dataclass(frozen=True)
class EvalQuery:
    id: str
    query: str
    relevant: tuple[str, ...]
    kind: str

    @property
    def answerable(self) -> bool:
        return bool(self.relevant)


@dataclass
class QueryResult:
    query: EvalQuery
    ranked: list[str]  # document slugs, best first

    def hit_at(self, k: int) -> bool:
        return any(slug in self.query.relevant for slug in self.ranked[:k])

    def reciprocal_rank(self, k: int = 10) -> float:
        for rank, slug in enumerate(self.ranked[:k], start=1):
            if slug in self.query.relevant:
                return 1.0 / rank
        return 0.0


@dataclass
class Report:
    name: str
    results: list[QueryResult] = field(default_factory=list)

    def _answerable(self, kind: str | None = None) -> list[QueryResult]:
        return [
            r for r in self.results if r.query.answerable and (kind is None or r.query.kind == kind)
        ]

    def hit_rate(self, k: int, kind: str | None = None) -> float:
        rows = self._answerable(kind)
        return sum(r.hit_at(k) for r in rows) / len(rows) if rows else 0.0

    def mrr(self, kind: str | None = None) -> float:
        rows = self._answerable(kind)
        return sum(r.reciprocal_rank() for r in rows) / len(rows) if rows else 0.0

    def abstention_rate(self) -> float:
        rows = [r for r in self.results if not r.query.answerable]
        return sum(not r.ranked for r in rows) / len(rows) if rows else 0.0

    def misses(self, k: int = 3) -> list[QueryResult]:
        return [r for r in self._answerable() if not r.hit_at(k)]


def load_queries(path: Path | None = None) -> list[EvalQuery]:
    path = path or EVAL_DIR / "queries.jsonl"
    queries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            queries.append(EvalQuery(row["id"], row["query"], tuple(row["relevant"]), row["kind"]))
    return queries


def corpus_paths(corpus_dir: Path | None = None) -> list[Path]:
    return sorted((corpus_dir or EVAL_DIR / "corpus").glob("*.md"))


def ensure_corpus(paths: Sequence[Path]) -> dict[int, str]:
    """Index any corpus file that isn't in the database yet.

    Returns ``{document_id: slug}`` for the whole corpus.
    """
    slugs: dict[int, str] = {}
    for path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        document = Document.objects.filter(sha256=digest).first() or ingest_path(path)
        slugs[document.pk] = path.stem
    return slugs


def evaluate_mode(
    queries: Sequence[EvalQuery],
    slugs: dict[int, str],
    mode: Mode,
    *,
    min_similarity: float | None = None,
    name: str | None = None,
) -> Report:
    report = Report(name or mode)
    for item in queries:
        hits = search(
            item.query,
            mode=mode,
            limit=10,
            min_similarity=min_similarity,
            document_ids=slugs.keys(),
        )
        report.results.append(QueryResult(item, [slugs[hit.document_id] for hit in hits]))
    return report


def evaluate_function(
    queries: Sequence[EvalQuery], name: str, rank: Callable[[str], list[str]]
) -> Report:
    """Evaluate any ``query -> ranked slugs`` function (used for baselines)."""
    return Report(name, [QueryResult(item, rank(item.query)) for item in queries])


def spacy_baseline(paths: Sequence[Path], threshold: float = 0.20) -> Callable[[str], list[str]]:
    """The original prototype: one averaged spaCy word vector per page.

    Every corpus file is a single page, so this is one vector per document,
    ranked by cosine similarity with the same 0.20 cut-off the prototype used.
    Needs the optional packages in ``requirements-eval.txt``.
    """
    import numpy as np
    import spacy

    from .extract import extract_pages

    nlp = spacy.load(
        "en_core_web_md", exclude=["tagger", "parser", "ner", "lemmatizer", "attribute_ruler"]
    )
    slugs, vectors = [], []
    for path in paths:
        text = "\n".join(page.text for page in extract_pages(path.name, path.read_bytes()))
        slugs.append(path.stem)
        vectors.append(nlp(text).vector)
    matrix = np.array(vectors)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)

    def rank(query: str) -> list[str]:
        vector = nlp(query).vector
        norm = np.linalg.norm(vector)
        if not norm:
            return []
        scores = matrix @ (vector / norm)
        order = np.argsort(-scores)
        return [slugs[i] for i in order if scores[i] > threshold]

    return rank


def format_markdown(reports: Sequence[Report]) -> str:
    """A results table with one row per method."""
    lines = [
        "| Method | Hit@1 | Hit@3 | MRR@10 | Paraphrase Hit@3 | Keyword Hit@3 | Mixed Hit@3 "
        "| Unanswerable: returned nothing |",
        "|---|---|---|---|---|---|---|---|",
    ]

    def pct(value: float) -> str:
        return f"{value:.0%}"

    for report in reports:
        lines.append(
            f"| {report.name} | {pct(report.hit_rate(1))} | {pct(report.hit_rate(3))} "
            f"| {report.mrr():.2f} | {pct(report.hit_rate(3, 'paraphrase'))} "
            f"| {pct(report.hit_rate(3, 'keyword'))} | {pct(report.hit_rate(3, 'mixed'))} "
            f"| {pct(report.abstention_rate())} |"
        )
    return "\n".join(lines)
