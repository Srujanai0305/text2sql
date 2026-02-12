import psycopg2, os
from src.configuration import (
    DB_NAME,DB_HOST, DB_USER, DB_PASSWORD, DB_PORT
)


class PgVectorDB:
    def __init__(self):
        print("DB_name",os.getenv('DB_NAME'))
        self.conn = psycopg2.connect(
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            host=DB_HOST,
            port=DB_PORT,
            options=f"-c search_path=public,{os.getenv('DB_SCHEMA')}"
        )
        self.table_name = os.getenv('DB_TABLE')
        self.create_table()

    def create_table(self):
        create_table_query = f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            user_query TEXT PRIMARY KEY,
            user_id TEXT,
            business_group TEXT,
            access_data TEXT,
            sql_query TEXT,
            process TEXT
        );
        """
        with self.conn.cursor() as cur:
            cur.execute(create_table_query)
            self.conn.commit()
        print(f"Table '{self.table_name}' is ready.")

    def clear_cache(self):
        print("Clearing cache....")
        drop_table_query = f"""
        DROP TABLE IF EXISTS {self.table_name};
        """
        with self.conn.cursor() as cur:
            cur.execute(drop_table_query)
            self.conn.commit()
        print(f"Table '{self.table_name}' dropped.")


    def insert_data(self, user_query, user_id, business_group, access_data, sql_query,process):
        try:
            insert_query = f"""
            INSERT INTO {self.table_name} (user_query, user_id, business_group, access_data, sql_query, process)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_query) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                business_group = EXCLUDED.business_group,
                access_data = EXCLUDED.access_data,
                sql_query = EXCLUDED.sql_query,
                process = EXCLUDED.process;
            """
            with self.conn.cursor() as cur:
                cur.execute(insert_query, (user_query, user_id, business_group, access_data, sql_query,process ))
                self.conn.commit()
            print("Data inserted successfully")
        except Exception as e:
            self.conn.rollback()
            print("Data insertion failed due to error:", e)
       

    def search_query(self, user_query, user_id, business_group, access_data):
        try:
            search_query = f"""
                SELECT sql_query,process FROM {self.table_name}
                WHERE user_query = %s
                AND user_id = %s
                AND business_group = %s
                AND access_data = %s
                LIMIT 1;
            """
            with self.conn.cursor() as cur:
                cur.execute(search_query, (user_query,user_id, business_group, access_data))
                result = cur.fetchone()
                if result:
                    print("Query found in the database.")
                    return result
                else:
                    return (None,None)
        except Exception as e:
            print("Search failed due to error:", e)
            return (None,None)
            