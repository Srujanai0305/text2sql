from dotenv import load_dotenv
load_dotenv()
import pandas as pd
from langchain_core.documents import Document
import os
import sys
import requests
from typing import List, Any, Optional, Sequence
from langchain.embeddings.base import Embeddings
from langchain_postgres import PGVector

from src.configuration import (
    RAG_CONNECTION_STRING,
    IKG_CONNECTION_STRING,
    DB_HOST, RAG_DB_NAME, IKG_DB_NAME, DB_USER, DB_PASSWORD, DB_PORT
)
from src.database_setup import delete_vector_tables


# ==============================
#  OLLAMA EMBEDDINGS CLASS
# ==============================
class OllamaEmbeddings(Embeddings):
    """
    LangChain-compatible embeddings wrapper for a local Ollama HTTP embedding endpoint.
    """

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

        resp = requests.post(endpoint, json=payload, headers=self.headers, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def _parse_response(self, data: Any, requested_len: int) -> List[List[float]]:
        """Normalize Ollama embedding response into list-of-lists."""
        if isinstance(data, list) and len(data) and isinstance(data[0], list):
            return data

        if isinstance(data, dict):
            if "embeddings" in data:
                return data["embeddings"]
            if "embedding" in data:
                return [data["embedding"]]
            if "data" in data:
                return [item["embedding"] for item in data["data"]]

        raise ValueError(f"Unexpected Ollama embedding response: {data}")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if len(texts) == 0:
            return []
        response = self._call_ollama(texts)
        return self._parse_response(response, len(texts))

    def embed_query(self, text: str) -> List[float]:
        vecs = self.embed_documents([text])
        return vecs[0]


# ==============================
#  EMBEDDING MODEL FACTORY
# ==============================
def get_embedding_model() -> OllamaEmbeddings:
    """Load embedding model config from env vars."""
    ollama_url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
    ollama_model = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3:latest")
    ollama_path = os.getenv("OLLAMA_EMBED_PATH", "/api/embed")
    ollama_timeout = int(os.getenv("OLLAMA_EMBED_TIMEOUT", "30"))

    return OllamaEmbeddings(
        model=ollama_model,
        url=ollama_url,
        embed_path=ollama_path,
        timeout=ollama_timeout,
    )


# ==============================
#  EXCEL READING
# ==============================
def read_excel_data(file_path):
    excel_data = pd.read_excel(file_path, sheet_name=None)
    return excel_data["Table_details"], excel_data["Column_details"], excel_data["Tables_ForeignKey_Relation"]


# ==============================
#  RAG INGESTION
# ==============================
def ingest_data(excel_file_path):
    table_detail_df, column_detail_df, table_relation_df = read_excel_data(excel_file_path)

    collection_name = RAG_DB_NAME
    EMBEDDING_MODEL = get_embedding_model()

    delete_vector_tables(RAG_DB_NAME)

    vector_store = PGVector(
        embeddings=EMBEDDING_MODEL,
        connection=RAG_CONNECTION_STRING,
        collection_name=collection_name,
        use_jsonb=True,
    )

    documents = []

    # for _, table_row in table_detail_df.iterrows():
    #     table_name = table_row["TABLE_NAME"]
    #     module_name = "SPC"
    #     table_detail = table_row["TABLE_DETAILS"]

    #     table_columns = column_detail_df[column_detail_df["TABLE_NAME"] == table_name]

    #     table_relationships = {}

    #     for _, rel_row in table_relation_df.iterrows():
    #         source = rel_row["SOURCE_TABLE"]
    #         targets = [t.strip() for t in str(rel_row["TARGET_TABLES"]).split(",")]
    #         fk = rel_row["FOREIGN_KEY"]

    #         if source == table_name or table_name in targets:
    #             table_relationships.setdefault(fk, set())
    #             if source == table_name:
    #                 table_relationships[fk].update(targets)
    #             else:
    #                 table_relationships[fk].add(source)

    #     content = (
    #         f"TABLE: {table_name}\n"
    #         f"MODULE: {module_name}\n"
    #         f"DESCRIPTION: {table_detail}\n\n"
    #         "COLUMNS:\n"
    #     )

    #     for _, col_row in table_columns.iterrows():
    #         content += f"- COLUMN: {col_row['COLUMN_NAME']}\n"
    #         if "Module Name" in col_row:
    #             content += f"  Module: {col_row['Module Name']}\n"
    #         if "DATA_TYPES" in col_row:
    #             content += f"  Data Type: {col_row['DATA_TYPES']}\n"
    #         content += "\n"

    #     if table_relationships:
    #         content += "\nRELATIONSHIPS:\n"
    #         for fk, rels in table_relationships.items():
    #             content += f"• Foreign Key '{fk}' connects to: {', '.join(sorted(list(rels)))}\n"
    #     else:
    #         content += "\nRELATIONSHIPS: None\n"

    #     doc = Document(
    #         page_content=content,
    #         metadata={"table_name": table_name, "module_name": module_name, "source": "OSRI_Schema"},
    #     )
    #     documents.append(doc)



    # Process each table
    for idx, table_row in table_detail_df.iterrows():
        table_name = table_row['TABLE_NAME']
        module_name = table_row['MODULE_NAME']
        table_detail = table_row['TABLE_DETAILS']
       
        # Get all columns for this table
        table_columns = column_detail_df[column_detail_df['TABLE_NAME'] == table_name]
       
        # Process relationships more efficiently
        # Get all relationships for this table at once
        table_relationships = {}
       
        # Check for all relationships involving this table
        for _, rel_row in table_relation_df.iterrows():
            source_table = rel_row['SOURCE_TABLE_NAME']
            target_tables_str = str(rel_row['TARGET_TABLE_NAME'])
            target_tables_list = [t.strip() for t in target_tables_str.split(',')]
            foreign_key = rel_row['FOREIGN_KEY']
           
            # This table is connected to other tables
            if source_table == table_name or table_name in target_tables_list:
                if foreign_key not in table_relationships:
                    table_relationships[foreign_key] = set()
               
                # Add related tables
                if source_table == table_name:
                    table_relationships[foreign_key].update(target_tables_list)
                else:
                    table_relationships[foreign_key].add(source_table)
       
        # Construct the document content
        content = f"TABLE: {table_name}\n"
        content += f"MODULE: {module_name}\n"
        content += f"DESCRIPTION: {table_detail}\n\n"
       
        # Add column information with all available fields
        content += "COLUMNS:\n"
        for _, col_row in table_columns.iterrows():
            content += f"- COLUMN: {col_row['COLUMN_NAME']}\n"
            content += f"  UI Field Name: {col_row['UI_FIELD_NAME']}\n" if 'UI_FIELD_NAME' in col_row and pd.notna(col_row['UI_FIELD_NAME']) else ""
            content += f"  Module: {col_row['MODULE_NAME']}\n" if 'MODULE_NAME' in col_row and pd.notna(col_row['MODULE_NAME']) else ""
            content += f"  Data Type: {col_row['DATA_TYPES']}\n" if 'DATA_TYPES' in col_row and pd.notna(col_row['DATA_TYPES']) else ""
            content += f"  Column Value: {col_row['COLUMN_VALUE']}\n" if 'COLUMN_VALUE' in col_row and pd.notna(col_row['COLUMN_VALUE']) else ""
            content += f"  Description: {col_row['COLUMN_DETAIL']}\n" if 'COLUMN_DETAIL' in col_row and pd.notna(col_row['COLUMN_DETAIL']) else ""
            content += "\n"
       
        # Display relationships in a simplified way
        if table_relationships:
            content += "\nRELATIONSHIPS:\n"
           
            # Display each foreign key and its related tables - show ALL tables
            for fk, related_tables in table_relationships.items():
                tables_list = sorted(list(related_tables))
                content += f"• Foreign Key '{fk}' connects this table to: {', '.join(tables_list)}\n"
        else:
            content += "\nRELATIONSHIPS: None\n"
       
        # Create document with metadata
        doc = Document(
            page_content=content,
            metadata={
                "table_name": table_name,
                "module_name": module_name,
                "source": "SPC_SCHEMA"
            }
        )
       
        documents.append(doc)



    if documents:
        vector_store.add_documents(documents)
        print(f"Added {len(documents)} table documents to RAG vector store.")
    else:
        print("No RAG documents found.")

    return vector_store


# ==============================
#  IKG INGESTION
# ==============================
def read_ikg_excel_data(file_path):
    return pd.read_excel(file_path)


def ikg_injection(excel_file_path):
    ikg_df = read_ikg_excel_data(excel_file_path)

    EMBEDDING_MODEL = get_embedding_model()
    delete_vector_tables(IKG_DB_NAME)

    vector_store = PGVector(
        embeddings=EMBEDDING_MODEL,
        connection=IKG_CONNECTION_STRING,
        collection_name=IKG_DB_NAME,
        use_jsonb=True,
    )

    documents = []

    for _, row in ikg_df.iterrows():
        content = f"USER QUESTION: {row['prompt']}"
        doc = Document(
            page_content=content,
            metadata={"SQL QUERY": row["sql"], "source": "IKG_Data"},
        )
        documents.append(doc)

    if documents:
        vector_store.add_documents(documents)
        print(f"Added {len(documents)} IKG documents.")
    else:
        print("No IKG documents found.")

    return vector_store


# ==============================
#  MAIN EXECUTION
# ==============================
if __name__ == "__main__":
    excel_file_path = "src/MKG_creation/DATABASE_DETAILS.xlsx"
    ingest_data(excel_file_path)

    ikg_excel_file_path = "src/MKG_creation/data/IKG_file/generated_prompts_sql.xlsx"
    ikg_injection(ikg_excel_file_path)
