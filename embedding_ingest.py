import os
import pandas as pd
import numpy as np
import shutil
from dotenv import load_dotenv
load_dotenv()
from typing import List
from langchain_core.documents import Document
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_community.docstore.in_memory import InMemoryDocstore
from langchain_community.vectorstores.faiss import dependable_faiss_import

# ============================================================
#  EMBEDDING MODEL (BGE-M3 via Ollama)
# ============================================================
def get_embedding_model():
   return OllamaEmbeddings(
       model=os.getenv("OLLAMA_EMBED_MODEL", "bge-m3"),
       base_url=os.getenv("OLLAMA_URL", "http://localhost:11434"),
   )

# ============================================================
#  NORMALIZATION FOR COSINE SIMILARITY
# ============================================================
def normalize(v):
   v = np.array(v, dtype=np.float32)
   norm = np.linalg.norm(v)
   return v / norm if norm != 0 else v

# ============================================================
#  FAISS COSINE STORE (IndexFlatIP)
# ============================================================
def build_faiss_cosine_store(documents, embedding_model):
   texts = [doc.page_content for doc in documents]
   raw_emb = embedding_model.embed_documents(texts)
   norm_emb = np.array([normalize(e) for e in raw_emb], dtype="float32")
   faiss = dependable_faiss_import()
   dim = norm_emb.shape[1]
   index = faiss.IndexFlatIP(dim)
   index.add(norm_emb)
   # Map doc ID → document
   docstore = InMemoryDocstore({i: documents[i] for i in range(len(documents))})
   index_map = {i: i for i in range(len(documents))}
   return FAISS(
       embedding_function=embedding_model,
       index=index,
       docstore=docstore,
       index_to_docstore_id=index_map,
   )

# ============================================================
#  EXCEL READING
# ============================================================
def read_excel_data(file_path):
   excel_data = pd.read_excel(file_path, sheet_name=None)
   return (
       excel_data["Table_details"],
       excel_data["Column_details"],
       excel_data["Tables_ForeignKey_Relation"],
   )

# ============================================================
#  RAG INGESTION (Schema → Vector DB)
# ============================================================
def ingest_data(excel_file_path):
   table_df, column_df, relation_df = read_excel_data(excel_file_path)
   EMBEDDING_MODEL = get_embedding_model()
   documents = []
   for _, table_row in table_df.iterrows():
       table_name = table_row["TABLE_NAME"]
       module_name = table_row["MODULE_NAME"]
       table_detail = table_row["TABLE_DETAILS"]
       table_columns = column_df[column_df["TABLE_NAME"] == table_name]
       # Build relationships
       table_relationships = {}
       for _, rel_row in relation_df.iterrows():
           source = rel_row["SOURCE_TABLE_NAME"]
           targets = [t.strip() for t in str(rel_row["TARGET_TABLE_NAME"]).split(",")]
           fk = rel_row["FOREIGN_KEY"]
           if source == table_name or table_name in targets:
               table_relationships.setdefault(fk, set())
               if source == table_name:
                   table_relationships[fk].update(targets)
               else:
                   table_relationships[fk].add(source)
       # Build document text
       content = f"TABLE: {table_name}\nMODULE: {module_name}\nDESCRIPTION: {table_detail}\n\nCOLUMNS:\n"
       for _, col in table_columns.iterrows():
           content += f"- COLUMN: {col['COLUMN_NAME']}\n"
           for field in ["UI_FIELD_NAME", "MODULE_NAME", "DATA_TYPES", "COLUMN_VALUE", "COLUMN_DETAIL"]:
               if field in col and pd.notna(col[field]):
                   content += f"  {field.replace('_', ' ').title()}: {col[field]}\n"
           content += "\n"
       if table_relationships:
           content += "\nRELATIONSHIPS:\n"
           for fk, tables in table_relationships.items():
               content += f"• Foreign Key '{fk}' connects to: {', '.join(sorted(tables))}\n"
       else:
           content += "\nRELATIONSHIPS: None\n"
       documents.append(
           Document(
               page_content=content,
               metadata={"table_name": table_name, "module_name": module_name, "source": "SPC_SCHEMA"},
           )
       )
   vector_store = build_faiss_cosine_store(documents, EMBEDDING_MODEL)
   folder_path = "rag_faiss_index"
   if os.path.exists(folder_path):
       shutil.rmtree(folder_path)
   vector_store.save_local(folder_path)
   print(f"Added {len(documents)} documents to RAG FAISS index.")
   return vector_store

# ============================================================
#  IKG INGESTION (NL → SQL Pairs)
# ============================================================
def read_ikg_excel_data(file_path):
   return pd.read_excel(file_path)

def ikg_injection(excel_file_path):
   df = read_ikg_excel_data(excel_file_path)
   EMBEDDING_MODEL = get_embedding_model()
   documents = [
       Document(
           page_content=f"USER QUESTION: {row['prompt']}",
           metadata={"SQL QUERY": row["sql"], "source": "IKG_Data"},
       )
       for _, row in df.iterrows()
   ]
   vector_store = build_faiss_cosine_store(documents, EMBEDDING_MODEL)
   folder_path = "ikg_faiss_index"
   if os.path.exists(folder_path):
       shutil.rmtree(folder_path)
   vector_store.save_local(folder_path)
   print(f"Added {len(documents)} IKG examples to FAISS.")
   return vector_store

# ============================================================
#  MAIN
# ============================================================
if __name__ == "__main__":
   ingest_data("src/MKG_creation/DATABASE_DETAILS.xlsx")
   ikg_injection("src/MKG_creation/data/IKG_file/generated_prompts_sql.xlsx")