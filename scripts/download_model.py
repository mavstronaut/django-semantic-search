"""Download the embedding model into EMBEDDING_CACHE_DIR (used at Docker build time).

Baking the model into the image means the container starts without network
access and the first search isn't slowed by a download.
"""

import os

from fastembed import TextEmbedding

model = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
cache_dir = os.environ["EMBEDDING_CACHE_DIR"]
embedding = TextEmbedding(model_name=model, cache_dir=cache_dir)
vector = next(iter(embedding.query_embed(["warm-up"])))
print(f"Cached {model} ({len(vector)} dimensions) in {cache_dir}")
