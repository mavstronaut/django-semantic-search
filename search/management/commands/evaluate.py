from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from search.evaluation import (
    corpus_paths,
    ensure_corpus,
    evaluate_function,
    evaluate_mode,
    format_markdown,
    load_queries,
    spacy_baseline,
)


class Command(BaseCommand):
    help = "Score keyword, semantic and hybrid search on the labelled questions in eval/."

    def add_arguments(self, parser):
        parser.add_argument("--min-similarity", type=float, default=None)
        parser.add_argument(
            "--baseline",
            action="store_true",
            help="Also score the original spaCy prototype (needs requirements-eval.txt).",
        )
        parser.add_argument(
            "--sweep",
            type=lambda value: [float(part) for part in value.split(",")],
            help="Also score hybrid search at each of these comma-separated similarity cut-offs.",
        )
        parser.add_argument("--show-misses", action="store_true")
        parser.add_argument("--output", type=Path, help="Also write the table to this file.")

    def handle(self, *args, **options):
        queries = load_queries()
        paths = corpus_paths()
        reports = []

        if options["baseline"]:
            reports.append(
                evaluate_function(
                    queries, "spaCy word vectors (original prototype)", spacy_baseline(paths)
                )
            )

        # Index the corpus if needed, then roll back, so evaluating never
        # leaves documents behind in your database.
        with transaction.atomic():
            slugs = ensure_corpus(paths)
            for mode, name in [
                ("keyword", "Keyword: Postgres full-text"),
                ("semantic", "Semantic: bge-small + pgvector"),
                ("hybrid", "Hybrid: reciprocal rank fusion"),
            ]:
                reports.append(
                    evaluate_mode(
                        queries, slugs, mode, min_similarity=options["min_similarity"], name=name
                    )
                )
            sweep = [
                evaluate_mode(
                    queries,
                    slugs,
                    "hybrid",
                    min_similarity=value,
                    name=f"Hybrid, cut-off {value:.2f}",
                )
                for value in options["sweep"] or []
            ]
            transaction.set_rollback(True)

        table = format_markdown(reports)
        if sweep:
            table += "\n\nHybrid search at different similarity cut-offs:\n\n" + format_markdown(
                sweep
            )
        answerable = sum(q.answerable for q in queries)
        summary = (
            f"{len(queries)} questions ({answerable} answerable, {len(queries) - answerable} not) "
            f"over {len(paths)} documents."
        )
        self.stdout.write(f"{summary}\n\n{table}\n")

        if options["show_misses"]:
            for report in reports:
                for miss in report.misses():
                    self.stdout.write(
                        f"[{report.name}] {miss.query.id} {miss.query.kind}: {miss.query.query!r} "
                        f"-> {miss.ranked[:3]} (wanted {list(miss.query.relevant)})"
                    )
        if options["output"]:
            options["output"].write_text(f"{summary}\n\n{table}\n", encoding="utf-8")
