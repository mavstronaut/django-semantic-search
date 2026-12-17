import os
import django

# Set up Django environment settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
django.setup()

from search.models import Document, DocumentChunk

def seed_database() -> None:
    # Clear out any old records first
    Document.objects.all().delete()

    # Create sample documents for your NLP engine to search
    documents_to_add = [
        ("Fedora Linux Guide", "These are the official linux installation instructions for Fedora. Make sure to use Podman instead of Docker for containers."),
        ("Django and Python Tips", "Django is a Python web framework. It supports async workflows using ASGI and servers like Daphne."),
        ("NLP Project Overview", "Natural Language Processing (NLP) models like spaCy can extract keywords and entities from unstructured document text strings."),
    ]

    for title, content in documents_to_add:
        parent_doc = Document.objects.create(title=title)
        DocumentChunk.objects.create(document=parent_doc, content=content, page_number=1)

    print("\n🎉 SUCCESS: Database populated with 3 test documents!\n")

if __name__ == '__main__':
    seed_database()