from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from django.urls import reverse
from pgvector.django import HnswIndex, VectorField

from .embeddings import EMBEDDING_DIMENSIONS


class Document(models.Model):
    """An uploaded file. Its text lives in its chunks."""

    class ContentType(models.TextChoices):
        PDF = "pdf", "PDF"
        TXT = "txt", "Text"
        MD = "md", "Markdown"

    title = models.CharField(max_length=255)
    source_name = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=8, choices=ContentType)
    # Hash of the uploaded bytes, so the same file isn't indexed twice.
    sha256 = models.CharField(max_length=64, unique=True)
    page_count = models.PositiveIntegerField(default=1)
    embedding_model = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("search:document", args=[self.pk])


class Chunk(models.Model):
    """A paragraph-sized piece of a document, with its embedding."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    index = models.PositiveIntegerField()
    page_number = models.PositiveIntegerField(default=1)
    text = models.TextField()
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS)
    # Kept up to date by Postgres itself, so keyword search needs no extra code.
    search_vector = models.GeneratedField(
        expression=SearchVector("text", config="english"),
        output_field=SearchVectorField(),
        db_persist=True,
    )

    class Meta:
        ordering = ["document", "index"]
        constraints = [
            models.UniqueConstraint(fields=["document", "index"], name="unique_chunk_index"),
        ]
        indexes = [
            HnswIndex(
                name="chunk_embedding_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
            GinIndex(fields=["search_vector"], name="chunk_search_vector_gin"),
        ]

    def __str__(self) -> str:
        return f"{self.document.title}, page {self.page_number}, chunk {self.index}"
