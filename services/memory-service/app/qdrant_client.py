from functools import lru_cache

from qdrant_client import QdrantClient


@lru_cache(maxsize=1)
def get_qdrant():
    return QdrantClient(host="localhost", port=6333)
