import networkx as nx
import json
import re
from typing import Dict, List, Any
import os
import sys

# Import query_retriever from its module
from src.rag_retrieval import query_retriever
from src.gemini_chat import init_llm
# sys.path.append(os.path.abspath("/home/FAVOR/favor_osri/configuration"))
from src.configuration import RAG_DB_NAME,IKG_DB_NAME,RAG_CONNECTION_STRING,IKG_CONNECTION_STRING

from datetime import datetime

today = datetime.today()
current_year = today.year
current_month = today.month
today_str = today.strftime("%Y-%m-%d")
first_day_of_month = today.replace(day=1).strftime("%Y-%m-%d")


# --- Extract SQL from Gemini response ---
def extract_sql_from_response(response):
    import re
    if not response:
        return ""
    if response.lower().startswith("can you") or (
        response.strip().endswith("?") and not response.strip().lower().startswith("select")
    ):
        return json.dumps({
            "clarification_needed": True,
            "message": response.strip()
        })
    if response.startswith("```sql"):
        sql = response.replace("```sql", "").replace("```", "").strip()
        return sql
    return response.strip()



# --- Normalize SQL for SQL Server ---
def normalize_to_tsql(sql: str) -> str:
    if not sql or not isinstance(sql, str):
        return sql
    s = sql.strip()
    match = re.search(r'\bLIMIT\s+(\d+)\b', s, flags=re.IGNORECASE)
    if match:
        n = match.group(1)
        if not re.search(r'\bTOP\s*\(\s*\d+\s*\)', s, flags=re.IGNORECASE):
            s = re.sub(r'(?i)^\s*SELECT\s+', f'SELECT TOP ({n}) ', s, count=1)
        s = re.sub(r'\bLIMIT\s+\d+\b\s*;?', '', s, flags=re.IGNORECASE)
    s = re.sub(r'!=', '<>', s)
    s = re.sub(r'`([^`]+)`', r'[\1]', s)
    s = re.sub(r'\bNOW\(\)', 'GETDATE()', s, flags=re.IGNORECASE)
    if not s.endswith(';'):
        s += ';'
    return s





class GraphQueryProcessor:
      def __init__(self, graph: nx.DiGraph):
            """
            Initialize a query processor for an existing graph
            
            Parameters:
            - graph: Pre-built NetworkX graph containing schema information
            - llm: Language model instance for query processing
            """
            self.graph = graph
      
      def find_relevant_schema(self, query: str) -> Dict:
            """
            Use LLM to identify which parts of the schema are relevant to the query
            """
                  
            # Extract graph information for LLM
            tables = []
            columns = []
            
            for node, attrs in self.graph.nodes(data=True):
                  if attrs.get('type') == 'table':
                        tables.append({
                              'name': node,
                              'module': attrs.get('module', 'Unknown'),
                              'description': attrs.get('detail', '')
                        })
                  elif attrs.get('type') == 'column':
                        table_name, col_name = node.split('.')
                        columns.append({
                              'table': table_name,
                              'name': col_name,
                              'module': attrs.get('module', 'Unknown'),
                              'ui_field': attrs.get('ui_field', ''),
                              'data_type': attrs.get('data_type', ''),
                              'description': attrs.get('detail', ''),
                              'column_value': attrs.get('column_value', ''),
                        })
            
            schema_info = {
                  'tables': tables,
                  'columns': columns
            }
            print("SCHEMA INFO:")
            print({json.dumps(schema_info["columns"], indent=2)})
            
            prompt = f"""
            You are a database expert that helps identify relevant schema elements for SQL queries.
            
            TASK: Given a natural language query and database schema information, identify which tables and columns would be relevant to answer the query.
            Query: {query}
            
            Schema Information:
            {json.dumps(schema_info, indent=2)}
            
            IMPORTANT: You must respond ONLY with a valid JSON object in exactly this format:
            {{
                  "relevant_tables": ["table1", "table2"],
                  "relevant_columns": ["table1.column1", "table2.column2"]
            }}
            
            DO NOT include any explanations, notes or other text. ONLY the JSON object is required.
            """
            
            # Call LLM
            llm = init_llm("gemini-2.0-flash-001")
            response = llm.invoke(prompt)
            
            try:
                  # Extract JSON from response
                  print(response)
                  try:
                      json_text = re.search(r"\{.*\}", response, re.DOTALL).group()
                      relevant_elements = json.loads(json_text)
                  except:
                      relevant_elements = json.loads(response)

                  
                  # Validate expected keys exist
                  if not all(k in relevant_elements for k in ['relevant_tables', 'relevant_columns']):
                        raise ValueError("Missing required keys in JSON response")
                        
            except ValueError as e:
                  print(f"Warning: Could not parse LLM response as JSON: {str(e)}")
                  print(f"Raw response: {response.content}")
                  # Default to empty relevant elements
                  relevant_elements = {
                        "relevant_tables": [],
                        "relevant_columns": []
                  }
            
            # Extract the subgraph with relevant elements
            relevant_schema = self._extract_schema_info(relevant_elements)
            return relevant_schema
      
      def _extract_schema_info(self, relevant_elements: Dict) -> Dict:
            """Extract schema information for relevant elements from the graph"""
            schema_info = {
                  'tables': [],
                  'columns': [],
                  'relationships': []
            }
            
            # Extract table information
            for table_name in relevant_elements['relevant_tables']:
                  if table_name in self.graph:
                        table_attrs = self.graph.nodes[table_name]
                        table_info = {
                              'name': table_name,
                              'module': table_attrs.get('module', 'Unknown'),
                              'description': table_attrs.get('detail', ''),
                              'columns': []
                        }
                        
                        # Find all columns of this table
                        for node, attrs in self.graph.nodes(data=True):
                              if attrs.get('type') == 'column' and node.startswith(f"{table_name}."):
                                    _, col_name = node.split('.')
                                    table_info['columns'].append({
                                          'name': col_name,
                                          'module': attrs.get('module', 'Unknown'),
                                          'ui_field': attrs.get('ui_field', ''),
                                          'data_type': attrs.get('data_type', ''),
                                          'description': attrs.get('detail', ''),
                                          'column_value': attrs.get('column_value', ''),
                                    })
                        
                        schema_info['tables'].append(table_info)
            
            # Extract specific column information
            for column_id in relevant_elements['relevant_columns']:
                  if column_id in self.graph:
                        table_name, col_name = column_id.split('.')
                        col_attrs = self.graph.nodes[column_id]
                        
                        schema_info['columns'].append({
                              'table': table_name,
                              'name': col_name,
                              'module': col_attrs.get('module', 'Unknown'),
                              'ui_field': col_attrs.get('ui_field', ''),
                              'data_type': col_attrs.get('data_type', ''),
                              'description': col_attrs.get('detail', ''),
                              'column_value': col_attrs.get('column_value', '')
                        })
            
            # Find relationships between relevant tables
            for source, target, attrs in self.graph.edges(data=True):
                  source_parts = source.split('.')
                  target_parts = target.split('.')
                  
                  # Handle both table-level and column-level relationships
                  if attrs.get('type') in ['table_relation', 'column_relation']:
                        source_table = source_parts[0]
                        target_table = target_parts[0]
                        
                        if (source_table in relevant_elements['relevant_tables'] and 
                              target_table in relevant_elements['relevant_tables']):
                              schema_info['relationships'].append({
                                    'source': source,
                                    'target': target,
                                    'type': attrs.get('type', ''),
                                    'description': attrs.get('description', '')
                              })
            
            return schema_info

   

      def generate_sql_generic(self, query: str, relevant_schema: Dict) -> str:
            """
            Generate SQL from natural language query using the relevant schema
            """
            
            # Get extra context if available
            extra_context = relevant_schema.get("extra_context", "")

            ikg_context = relevant_schema.get("ikg_context", "")

            # Create a clean schema dictionary without the context fields
            schema_for_json = {k: v for k, v in relevant_schema.items() if k not in ["extra_context", "ikg_context"]}
            schema_str = json.dumps(schema_for_json, indent=2)
            # print(f"Schema for SQL generation: {schema_str}")
            
            prompt = f"""
            You are a helpful and expert SQL assistant for a Microsoft SQL Server database.
            
            You are provided with:
            1. A complete database schema.
            2. SPC hierarchy knowledge explaining relationships between entities (Tenant → Location → Building → Floor → Devices → Parameters → Readings).
            
            Your task:
            - If the user's question is clear, generate a correct SQL query using valid T-SQL syntax.
            - Use hierarchy knowledge to determine the correct joins and relationships between tables.
            - NEVER assume or invent column names or relationships not mentioned.
            - You can join multiple tables if required.
            - For any query that involves time or date filtering, ALWAYS use the columns `FromDate` and `ToDate`. Never use CreatedDate or any other column.
            - If the user’s question refers to an entire year , the query must calculate each month separately by creating a date range per month. 
              You can either:
                (a) write a UNION ALL of 12 SELECT statements (one per month, each with its own FromDate and ToDate condition), OR
                (b) use a table or CTE that defines all months and joins on date range.
            - Do NOT use GROUP BY MONTH(FromDate). Instead, explicitly use FromDate and ToDate ranges for accuracy.
            - FromDate and ToDate values must always be written in full precision: yyyy-MM-dd.
            - When user says “this year”, “this month”, or “today”, dynamically substitute the current year, month, or date.
            - If a table contains a column named `StatusID`, ALWAYS include a condition `StatusID = 1` in the WHERE clause to filter only active records.
            - Whenever tag or parameter is mentioned in user question then that means DisplayText.
            - ALWAYS include the following filters wherever applicable:
                • If a table contains `StatusID`, include `StatusID = 1` in the WHERE clause to ensure only active records are selected.
            ...

            DATE HANDLING RULES (MANDATORY):
            - If the user explicitly mentions a date, month, or year, use exactly what is mentioned.
            - If the user mentions only a year, generate month-wise ranges for that year.
            - If the user mentions only a month (without year), assume the CURRENT YEAR.
            - If the user does NOT mention any date, month, or year at all:
            → Assume the CURRENT MONTH and CURRENT YEAR.
            → Use:
                  FromDate = first day of the current month (yyyy-MM-01)
                  ToDate   = current date (yyyy-MM-dd)
            - If the user says:
            • "this year" → use current year
            • "this month" → use current month and year
            • "today" → FromDate = ToDate = today’s date
            - NEVER leave FromDate and ToDate undefined.

            ...
            
            SYSTEM DATE CONTEXT:
            - Current Date: {today_str}
            - Current Year: {current_year}
            - Current Month: {current_month}
            - Default FromDate (if not specified): {first_day_of_month}
            - Default ToDate (if not specified): {today_str}

            
            Output Format:
            - If you're writing SQL, respond only with SQL code wrapped in ```sql.

            
            """

            if extra_context:
                  prompt += f"""
                  SCHEMA Context (from knowledge base):
                  {extra_context}

                  Example SQLs:
                  {ikg_context}
                  
                  User Input:
                  {query}    
                  """       


            # Call LLM
            llm = init_llm("gemini-2.0-flash-001")
            response = llm.invoke(prompt)
            print(response)
            print(type(response))
            
            # Extract SQL from response
            sql_query = response
            # result = json.loads(response.content)
            # sql_query = result["message"]["content"]
            print("Raw sql :-" ,sql_query)
            # # Remove any markdown code block formatting (more comprehensive)
            # # First check if the entire response is wrapped in code blocks
            # if sql_query.startswith('```') and sql_query.endswith('```'):
            #       # Remove the enclosing ```
            #       sql_query = sql_query[3:].strip()
            #       if sql_query.endswith('```'):
            #             sql_query = sql_query[:-3].strip()
                  
            #       # If there's a language specifier on the first line, remove it
            #       lines = sql_query.split('\n')
            #       if lines and not lines[0].strip().upper().startswith('SELECT') and not lines[0].strip().startswith('WITH'):
            #             sql_query = '\n'.join(lines[1:]).strip()
            
            # # Also apply the regex replacements for other cases
            # sql_query = re.sub(r'```sql', '', sql_query, flags=re.IGNORECASE)
            # sql_query = re.sub(r'```', '', sql_query)
            sql_query = normalize_to_tsql(extract_sql_from_response(response))

            return sql_query
             

      def answer_question(self, query: str) -> str:
            """
            Answer a natural language question using the graph schema
            
            Parameters:
            - query: Natural language query about the database
            
            Returns:
            - SQL query that answers the question
            
            relevant_schema =rele
            
            """
            # 1. Find relevant schema elements for the query
            relevant_schema = self.find_relevant_schema(query)
            # print(f"Relevant schema for query by llm'{query}': '{json.dumps(relevant_schema, indent=2)}'")
            
            # 2. Get RAG context and append to relevant_schema
            try:
                  rag_docs = query_retriever(query,RAG_DB_NAME,k=5,return_scores=True)
                  rag_context = []
                  rag_table_names = []
                  # print(f"RAG Retrieved Documents: {(rag_docs)}")
                  for doc,score in rag_docs:
                        # For PGVector, the score is typically a distance metric (lower = more similar)
                        # Convert to similarity percentage (assuming cosine distance)
                        print(score)
                        similarity_percentage = round((score) * 100, 2)
                        # If score is negative or the conversion doesn't work well, try:
                        # similarity_percentage = round(max(0, (1 - score)) * 100, 2)
                        
                        table_name = doc.page_content.split('\n')[0].replace('TABLE: ', '')
                        rag_table_names.append(table_name)
                        rag_context.append(f"Similarity: {similarity_percentage}%")
                        rag_context.append(doc.page_content)

                        # Print similarity for each RAG document
                        print(f"RAG Doc - Table: {table_name}, Similarity: {similarity_percentage}%")
                  
                  # print(f"RAG Retrieved Tables ({len(rag_table_names)}): {rag_table_names}")
                  
                  # Append RAG context to relevant_schema
                  relevant_schema["extra_context"] = "\n\n".join(rag_context) 



                  # Get IKG docs with similarity scores
                  ikg_docs_with_scores = query_retriever(query, IKG_DB_NAME, k=3, return_scores=True)

                  # Append IKG context to relevant_schema
                  ikg_context = []
                  ikg_similarities = []
                  for doc, score in ikg_docs_with_scores:
                        # For PGVector, the score is typically a distance metric (lower = more similar)
                        # Convert to similarity percentage (assuming cosine distance)
                        similarity_percentage = round((score) * 100, 2)
                        # If score is negative or the conversion doesn't work well, try:
                        # similarity_percentage = round(max(0, (1 - score)) * 100, 2)
                        ikg_similarities.append(similarity_percentage)
                        ikg_context.append(f"Similarity: {similarity_percentage}%")
                        ikg_context.append(doc.page_content + '\n')
                        ikg_context.append('SQL Query: ' + doc.metadata['SQL QUERY'])
                        
                        # Print similarity for each IKG document
                        print(f"IKG Doc - Similarity: {similarity_percentage}%, Content: {doc.page_content[:500]}...")
                  relevant_schema["ikg_context"] = "\n\n".join(ikg_context)
   
                  
            except Exception as e:
                  print(f"Warning: RAG retrieval failed: {str(e)}")
            
            table_names = [table["name"] for table in relevant_schema.get("tables", [])]
            print(f"Relevant table names for query '{query}': {table_names}")

            try:
                 # Use the highest similarity score to determine SQL generation path
                 print('Generating SQL')
                 sql_query = self.generate_sql_generic(query, relevant_schema)
  
            except Exception as e:
                 print(f"Error evaluating IKG similarity: {str(e)}")

            return sql_query
      
'''
   
if __name__ == "__main__":
    from src.graph_utils import get_graph
    query = "What are the weekly Cp and Ppk values for each production line in Vilayat Plant-2 for the current month?"
    graph = get_graph()
    query_processor = GraphQueryProcessor(graph=graph)
    rele = query_processor.find_relevant_schema(query)
    sql_query = query_processor.answer_question(query)          
'''