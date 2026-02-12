import os
from dotenv import load_dotenv
load_dotenv()


# PostgreSQL Configuration
DB_HOST = os.getenv("DB_HOST")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_PORT = os.getenv("DB_PORT")
RAG_DB_NAME = os.getenv("RAG_DB_NAME")
IKG_DB_NAME = os.getenv("IKG_DB_NAME")




# Create connection string for PostgreSQL
RAG_CONNECTION_STRING = f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{RAG_DB_NAME}"
IKG_CONNECTION_STRING = f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{IKG_DB_NAME}"
