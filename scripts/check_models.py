from sentence_transformers import CrossEncoder, SentenceTransformer

from app.llm.catalog import load_catalog

QUERY = "Issue date of the income document"
DOCS = [
    "Pay stub issued on 3 October 2026.",
    "The applicant lives in Ohio.",
]

retrieval = load_catalog().retrieval

embedder = SentenceTransformer(retrieval.embedder)
query_vectors = embedder.encode_query([QUERY])
doc_vectors = embedder.encode_document(DOCS)
print("embedding size:", query_vectors.shape[1])
print("similarities:", embedder.similarity(query_vectors, doc_vectors))

reranker = CrossEncoder(retrieval.reranker)
for rank in reranker.rank(QUERY, DOCS, return_documents=True):
    print(f"{rank['score']:.2f}  {rank['text']}")
