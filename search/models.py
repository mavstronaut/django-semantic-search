from django.db import models

class Document(models.Model):
    title = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return str(self.title)

class DocumentChunk(models.Model):
    # Link every chunk back to its parent document
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    content = models.TextField()
    page_number = models.IntegerField(default=1)

    def __str__(self) -> str:
        return f"{self.document.title} - Page {self.page_number}"