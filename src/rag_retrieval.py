from langchain_community.vectorstores import FAISS
import os
import requests
from typing import List, Any, Optional, Sequence
from langchain.embeddings.base import Embeddings



# ============================================================
#  OLLAMA EMBEDDINGS
# ============================================================
class OllamaEmbeddings(Embeddings):
    def __init__(
        self,
        model: str,
        url: str = "http://127.0.0.1:11434",
        embed_path: str = "/api/embed",
        timeout: int = 30,
        headers: Optional[dict] = None,
    ):
        self.model = model
        self.url = url.rstrip("/")
        self.embed_path = embed_path if embed_path.startswith("/") else f"/{embed_path}"
        self.timeout = timeout
        self.headers = headers or {"Content-Type": "application/json"}

    def _call_ollama(self, inputs: Sequence[str]) -> Any:
        endpoint = f"{self.url}{self.embed_path}"
        payload = {"model": self.model, "input": list(inputs)}

        resp = requests.post(
            endpoint,
            json=payload,
            headers=self.headers,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def _parse_response(self, data: Any, requested_len: int) -> List[List[float]]:
        if isinstance(data, dict):
            if "embeddings" in data:
                return data["embeddings"]
            if "embedding" in data:
                return [data["embedding"]]
            if "data" in data:
                return [item["embedding"] for item in data["data"]]

        if isinstance(data, list) and len(data) and isinstance(data[0], list):
            return data

        raise ValueError(f"Unexpected Ollama embedding response: {data}")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if len(texts) == 0:
            return []
        response = self._call_ollama(texts)
        return self._parse_response(response, len(texts))

    def embed_query(self, text: str) -> List[float]:
        return self.embed_documents([text])[0]


# ============================================================
#  MODEL FACTORY
# ============================================================
def get_embedding_model() -> OllamaEmbeddings:
    return OllamaEmbeddings(
        model=os.getenv("OLLAMA_EMBED_MODEL", "bge-m3:latest"),
        url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"),
        embed_path=os.getenv("OLLAMA_EMBED_PATH", "/api/embed"),
        timeout=int(os.getenv("OLLAMA_EMBED_TIMEOUT", "30")),
    )




# ============================================================
#  LOAD FAISS INDEX
# ============================================================
def load_faiss_store(index_path="rag_faiss_index"):
    EMBEDDING_MODEL = get_embedding_model()
    store = FAISS.load_local(
        index_path,
        EMBEDDING_MODEL,
        allow_dangerous_deserialization=True,
    )
    return store


# ============================================================
#  RETRIEVER (0–1 SIMILARITY SCORE)
# ============================================================
def query_retriever(query_text, index_path="rag_faiss_index", k=5, return_scores=False):
    vector_store = load_faiss_store(index_path)

    if return_scores:
        results = vector_store.similarity_search_with_score(query_text, k=k)

        normalized = []
        for doc, score in results:
            # score = cosine similarity in [-1, 1]
            scaled = (score + 1) / 2
            scaled = max(0.0, min(1.0, scaled))  # clamp to 0–1
            normalized.append((doc, scaled))

        return normalized

    # no scores → basic retriever
    retriever = vector_store.as_retriever(search_kwargs={"k": k})
    return retriever.invoke(query_text)


# ============================================================
#  QUICK TEST
# ============================================================
if __name__ == "__main__":
    query = "machine readings table"
    results = query_retriever(query, return_scores=True)

    for doc, score in results:
        print(f"{score:.4f} → {doc.metadata}")
        print(doc.page_content[:200])
        print("----------------------------------------------------")
