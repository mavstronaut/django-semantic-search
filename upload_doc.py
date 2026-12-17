import os
import sys
import django
from pypdf import PdfReader # type: ignore

# Initialize Django environment settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
django.setup()

from search.models import Document, DocumentChunk

def ingest_text_file(file_path: str) -> str:
    """Reads a plain text file safely."""
    print("⚡ Reading plain text file locally...")
    with open(file_path, 'r', encoding='utf-8') as f:
        return f.read()

def ingest_large_pdf(file_path: str, custom_title: str | None = None) -> None:
    if not os.path.exists(file_path):
        print(f"❌ Error: File not found at '{file_path}'")
        return

    title = custom_title if custom_title else os.path.basename(file_path)
    
    # 1. Create the parent document metadata row
    parent_doc = Document.objects.create(title=title)
    
    # 2. Stream the file page by page to keep memory usage flat
    reader = PdfReader(file_path)  # type: ignore
    chunks_to_create: list[DocumentChunk] = []
    
    print(f"⚡ Processing {len(reader.pages)} pages in a stream pipeline...")
    for page_idx, page in enumerate(reader.pages):
        page_text = page.extract_text()
        if page_text and page_text.strip():
            # Create a small chunk payload
            chunks_to_create.append(
                DocumentChunk(
                    document=parent_doc,
                    content=page_text.strip(),
                    page_number=page_idx + 1
                )
            )
            
        # Bulk save every 50 pages to keep memory clear during massive files
        if len(chunks_to_create) >= 50:
            DocumentChunk.objects.bulk_create(chunks_to_create)
            chunks_to_create = []

    # Save any remaining chunks left over
    if chunks_to_create:
        DocumentChunk.objects.bulk_create(chunks_to_create)

    print(f"🎉 SUCCESS! '{title}' split into small database rows safely.\n")

def smart_upload(file_path: str, custom_title: str | None = None) -> None:
    """Detects file extension and routes to the correct parsing method."""
    if not os.path.exists(file_path):
        print(f"❌ Error: File not found at '{file_path}'")
        return

    # Extract the file extension and convert to lowercase
    _, file_extension = os.path.splitext(file_path)
    ext = file_extension.lower()

    # Fallback to filename if no custom title is passed
    title = custom_title if custom_title else os.path.basename(file_path)

    # Route based on the detected format
    if ext == '.pdf':
        ingest_large_pdf(file_path, title)
        return
    elif ext == '.txt':
        content = ingest_text_file(file_path)
    else:
        print(f"❌ Error: Unsupported file format '{file_extension}'. Only .txt and .pdf are allowed.")
        return

    print("🚀 Streaming extracted content to Podman PostgreSQL container...")
    parent_doc = Document.objects.create(title=title)
    DocumentChunk.objects.create(document=parent_doc, content=content, page_number=1)
    print(f"🎉 SUCCESS! Saved '{title}' to the database.\n")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("💡 Usage: python upload_doc.py <file_path> [optional_title]")
    else:
        file_path_input = sys.argv[1]
        title_input = sys.argv[2] if len(sys.argv) > 2 else None
        
        smart_upload(file_path_input, title_input)