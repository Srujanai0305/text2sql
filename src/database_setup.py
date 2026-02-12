import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import os
import sys
# Add the directory containing auth.py to the Python path
# sys.path.append(os.path.abspath("C:\Users\u1185541\FAVOR\favor_osri\configuration"))
from src.configuration import (
    DB_HOST, RAG_DB_NAME,IKG_DB_NAME, DB_USER, DB_PASSWORD, DB_PORT
)
def ensure_database_exists(db_name):
    """
    Check if the database exists and create it if it doesn't.
    This must be run before attempting to use PGVector.
    """
    # Connect to default postgres database first
    try:
        # Connect to postgres database to check if our target DB exists
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            database="postgres"  # Connect to default postgres DB
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
       
        # Check if database exists
        cursor.execute(f"SELECT 1 FROM pg_database WHERE datname = '{db_name}'")
        exists = cursor.fetchone()
       
        if not exists:
            print(f"Database '{db_name}' does not exist. Creating it now...")
            cursor.execute(f"CREATE DATABASE {db_name}")
            print(f"Database '{db_name}' created successfully.")
        else:
            print(f"Database '{db_name}' already exists.")
           
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Error checking/creating database: {str(e)}")
        return False

def delete_vector_tables(db_name):
    """
    Delete specific tables from the database.
    This should be called before adding new embeddings to avoid duplicates.
    """
    # Tables to delete
    tables_to_delete = [
        "langchain_pg_collection",
        "langchain_pg_embedding"
    ]
   
    try:
        # Connect directly to the target database
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST'),
            port=os.getenv('DB_PORT'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD'),
            database=db_name  # Connect to the specific DB
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
       
        # Delete each table
        for table in tables_to_delete:
            print(f"Deleting table: {table}")
            cursor.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
       
        print(f"Tables in database '{db_name}' deleted successfully!")
           
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Error deleting tables: {str(e)}")
        return False

# # Example usage - add this before ingest_data in the main section
# if __name__ == "__main__":
#     # Ensure database exists before trying to use it
#     ensure_database_exists(RAG_DB_NAME)
#     ensure_database_exists(IKG_DB_NAME)
    