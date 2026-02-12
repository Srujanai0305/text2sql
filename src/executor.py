import pyodbc
import pandas as pd

def execute_sqlserver_query(query):
    """
    Executes a SQL Server query and returns the results.

    Args:
        query (str): The SQL query to execute.

    Returns:
        pandas.DataFrame: Query results with column names (for SELECT queries)
        str: Success message (for non-SELECT queries)
    """

    # # SQL Server credentials
    # server = 'choiceserver.database.windows.net'
    # database = 'Optimon_ClientDB_Demo'
    # username = 'iotadmin'
    # password = 'Choice@2017'
    # driver = 'ODBC Driver 17 for SQL Server'



    # DataBase Connection Credentials
    server = '10.77.43.3'
    authentication = 'SQL Server Authentication'
    username = 'spc-admin'
    password = '_bt(cx8Hi~+Y=F%`'
    database='Optimon_ClientDB_Demo_V2'
    driver = 'ODBC Driver 17 for SQL Server'

    conn = None
    cursor = None

    try:
        # Establish connection
        conn_str = (
            f"DRIVER={{{driver}}};"
            f"SERVER={server};"
            f"DATABASE={database};"
            f"UID={username};"
            f"PWD={password}"
        )
        conn = pyodbc.connect(conn_str)
        cursor = conn.cursor()

        # Execute query
        cursor.execute(query)

        # If the query returns rows (SELECT)
        if cursor.description:
            column_names = [col[0] for col in cursor.description]
            rows = cursor.fetchall()
            df = pd.DataFrame.from_records(rows, columns=column_names)
            print("query executed successfully")
            return df
        
        else:
            # Non-SELECT queries (INSERT, UPDATE, DELETE, etc.)
            conn.commit()
            return f"Query executed successfully. Rows affected: {cursor.rowcount}"

    except Exception as e:
        error_message = f"Error executing query: {e}"
        print(error_message)
        return error_message

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()



