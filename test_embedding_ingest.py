from langchain_community.embeddings import OllamaEmbeddings

embeddings = OllamaEmbeddings(
    model="bge-m3",
    base_url="http://localhost:11434"   # default Ollama endpoint
)
vec = embeddings.embed_query(["Patient with", "acute chest pain"])
print(len(vec))