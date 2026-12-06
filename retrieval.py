import math
import re
import time

from google.genai import types

SEMANTIC_MIN = 0.6
EXACT_WEIGHT = 1.0
KEYWORD_WEIGHT = 0.5
EMBEDDING_RETRY_SECONDS = 60
MIN_KEYWORD_OVERLAP = 2

CODE_PATTERN = re.compile(r"[a-z]{2,}[-# ]{0,2}\d+[a-z]?")
STOP_WORDS = {"the", "is", "a", "an", "of", "on", "in", "to", "for", "and", "or", "hai", "ka", "ke", "pe", "what", "how"}


def codes(text):
    return {re.sub(r"[-# ]", "", match) for match in CODE_PATTERN.findall(text.lower())}


def words(text):
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOP_WORDS}


def cosine(a, b):
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


class GeminiEmbedder:
    def __init__(self, client, model="gemini-embedding-001"):
        self.client = client
        self.model = model

    def embed(self, texts, task):
        response = self.client.models.embed_content(
            model=self.model, contents=texts, config=types.EmbedContentConfig(task_type=task))
        return [embedding.values for embedding in response.embeddings]


class Retriever:
    def __init__(self, store, embedder=None):
        self.store = store
        self.embedder = embedder
        self.retry_at = 0.0

    def search(self, query, role, limit=4):
        query_vector = self.query_vector(query)
        documents = self.store.documents(role)
        query_codes, query_words = codes(query), words(query)
        ranked = []
        for document in documents:
            text = f"{document['id']} {document['text']}"
            exact = len(query_codes & codes(text))
            overlap = len(query_words & words(text))
            semantic = self.semantic_score(query_vector, document)
            relevant = exact > 0 or overlap >= MIN_KEYWORD_OVERLAP or semantic >= SEMANTIC_MIN
            if relevant:
                score = EXACT_WEIGHT * exact + KEYWORD_WEIGHT * overlap / max(len(query_words), 1) + semantic
                ranked.append((score, document))
        ranked.sort(key=lambda item: -item[0])
        hits = [{"id": d["id"], "source": d["source"], "text": d["text"]} for _, d in ranked[:limit]]
        return {"mode": "hybrid" if query_vector else "lexical", "hits": hits}

    def semantic_score(self, query_vector, document):
        if query_vector is None or document["embedding"] is None:
            return 0.0
        return cosine(query_vector, document["embedding"])

    def query_vector(self, query):
        if self.embedder is None or time.monotonic() < self.retry_at:
            return None
        try:
            self.index_documents()
            return self.embedder.embed([query], "RETRIEVAL_QUERY")[0]
        except Exception:
            self.retry_at = time.monotonic() + EMBEDDING_RETRY_SECONDS
            return None

    def index_documents(self):
        missing = self.store.documents_without_embedding()
        if missing:
            vectors = self.embedder.embed([text for _, text in missing], "RETRIEVAL_DOCUMENT")
            self.store.save_embeddings(list(zip([doc_id for doc_id, _ in missing], vectors)))
