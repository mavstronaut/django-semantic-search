from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from search.extract import ExtractionError
from search.ingest import DuplicateDocument, ingest_path


class Command(BaseCommand):
    help = "Index one or more .pdf, .md or .txt files."

    def add_arguments(self, parser):
        parser.add_argument("paths", nargs="+", type=Path)
        parser.add_argument("--title", help="Title to use (only with a single file).")

    def handle(self, *args, paths: list[Path], title: str | None, **options):
        if title and len(paths) > 1:
            raise CommandError("--title only works with a single file.")
        failures = 0
        for path in paths:
            if not path.is_file():
                self.stderr.write(f"Skipped {path}: not a file.")
                failures += 1
                continue
            try:
                document = ingest_path(path, title=title)
            except DuplicateDocument as exc:
                self.stdout.write(f"Skipped {path.name}: {exc}")
            except ExtractionError as exc:
                self.stderr.write(f"Skipped {path.name}: {exc}")
                failures += 1
            else:
                count = document.chunks.count()
                self.stdout.write(
                    self.style.SUCCESS(f"Indexed {path.name} as '{document}' ({count} chunks).")
                )
        if failures:
            raise CommandError(f"{failures} file(s) could not be indexed.")
