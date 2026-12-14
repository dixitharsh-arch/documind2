import sys

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.embeddings.embedder import embed
from app.ingestion.pipeline import ingest

COLLECTION = "documind"


def build_index(client, chunks):
    """Embed every chunk and store it with its metadata."""
    vectors = embed([chunk["text"] for chunk in chunks])
    client.create_collection(
        COLLECTION,
        vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE),
    )
    points = [
        PointStruct(id=i, vector=vector, payload=chunk)
        for i, (vector, chunk) in enumerate(zip(vectors, chunks))
    ]
    client.upsert(COLLECTION, points=points)


def search(client, question, k=3):
    """Return the k chunks whose meaning is closest to the question."""
    query_vector = embed([question])[0]
    return client.query_points(COLLECTION, query=query_vector, limit=k).points


if __name__ == "__main__":
    client = QdrantClient(":memory:")  # lives only while the script runs
    build_index(client, ingest(sys.argv[1]))

    while question := input("\nQuestion (Enter to quit): ").strip():
        for hit in search(client, question):
            print(f"\nscore {hit.score:.3f} | page {hit.payload['page']}")
            print(hit.payload["text"][:250])