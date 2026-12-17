from django.contrib import admin

from .models import Chunk, Document


class ChunkInline(admin.TabularInline):
    model = Chunk
    fields = ("index", "page_number", "text")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = False


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "content_type", "page_count", "embedding_model", "created_at")
    list_filter = ("content_type", "embedding_model")
    search_fields = ("title", "source_name")
    readonly_fields = ("sha256", "page_count", "embedding_model", "created_at")
    inlines = [ChunkInline]
