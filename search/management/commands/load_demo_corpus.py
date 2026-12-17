from django.core.management.base import BaseCommand

from search.evaluation import corpus_paths, ensure_corpus


class Command(BaseCommand):
    help = "Index the demo handbook in eval/corpus/ (skips files that are already indexed)."

    def handle(self, *args, **options):
        paths = corpus_paths()
        slugs = ensure_corpus(paths)
        self.stdout.write(self.style.SUCCESS(f"Demo corpus ready: {len(slugs)} documents."))
