import networkx as nx
import pandas as pd
import json
import re
import time
import traceback
from typing import Dict, List, Any

def create_table_relationship_graph(table_details_markdown, llm, graph_name="database_graph", batch_size=20):
    """
    Create a graph based on table information, using LLM to identify relationships.
    Process tables in batches to manage large datasets.

    Args:
        table_details_markdown (str): Markdown table with table names and descriptions
        llm: The language model to use for relationship extraction
        graph_name (str): Name for the HTML file (without .html extension)
        batch_size (int): Number of tables to process per iteration

    Returns:
        nx.DiGraph: The created graph
    """
    G = nx.DiGraph()

    print("Processing table descriptions:")
    table_info = {}

    # Extract table information from markdown, handling multi-line descriptions
    lines = [line for line in table_details_markdown.split('\n')
             if '|' in line and not line.startswith('|:') and not line.startswith('| Module Name')]

    current_module = None
    current_table = None
    current_detail = ""

    for line in lines:
        parts = line.split('|')
        if len(parts) >= 4:
            module_name = parts[1].strip()
            table_name = parts[2].strip()
            table_detail = parts[3].strip()

            # New table entry
            if module_name and table_name:
                if current_table and current_detail:
                    table_info[current_table] = {
                        'detail': current_detail,
                        'module': current_module
                    }
                current_module = module_name
                current_table = table_name
                current_detail = table_detail
            # Continuation of previous table's description
            elif current_table and (not module_name and not table_name) and table_detail:
                current_detail += " " + table_detail

    # Add the last table
    if current_table and current_detail:
        table_info[current_table] = {
            'detail': current_detail,
            'module': current_module
        }

    for table_name, info in table_info.items():
        print(f"Module: {info['module']}")
        print(f"Table: {table_name}")
        print(f"Description: {info['detail'][:100]}...")
        print("-" * 40)

    table_items = list(table_info.items())
    total_batches = (len(table_items) + batch_size - 1) // batch_size

    print(f"\nProcessing {len(table_items)} tables in {total_batches} batches of {batch_size}...")

    for table_name, info in table_info.items():
        G.add_node(table_name, type='table', detail=info['detail'], module=info['module'])

    for batch_num in range(total_batches):
        start_idx = batch_num * batch_size
        end_idx = min((batch_num + 1) * batch_size, len(table_items))
        current_batch = table_items[start_idx:end_idx]

        print(f"\nProcessing batch {batch_num + 1}/{total_batches} ({len(current_batch)} tables)")

        batch_header = "| Module Name | TABLE_NAME | TABLE DETAIL |\n|:------------|:-----------|:------------|\n"
        batch_rows = []

        for table_name, info in current_batch:
            batch_rows.append(f"| {info['module']} | {table_name} | {info['detail']} |")

        batch_markdown = batch_header + "\n".join(batch_rows)

        relationship_prompt = f"""
        You are a database expert. Analyze this Markdown table of database tables and their descriptions:

        {batch_markdown}

        Based on the descriptions, identify potential relationships between tables.
        Return your answer as a Python list of dictionaries, where each dictionary has:
        - 'source': the source table name
        - 'target': the target table name 
        - 'relationship': brief description of the relationship

        Format your response as ONLY the Python list, no other text.
        """

        print(f"Asking LLM to analyze relationships for batch {batch_num + 1}...")

        llm_response = llm.invoke(relationship_prompt)
        llm_output = llm_response.content

        try:
            clean_output = llm_output.strip()

            if clean_output.startswith("```python"):
                clean_output = re.sub(r"```python\n", "", clean_output)
                clean_output = re.sub(r"\n```$", "", clean_output)
            elif clean_output.startswith("```"):
                clean_output = re.sub(r"```\n", "", clean_output)
                clean_output = re.sub(r"\n```$", "", clean_output)

            try:
                relationships = json.loads(clean_output)
            except json.JSONDecodeError:
                clean_output = re.sub(r'\s+', ' ', clean_output)
                clean_output = clean_output.replace('\'', '"')
                if clean_output.startswith('[') and clean_output.endswith(']'):
                    relationships = []
                    items = re.findall(r'\{.*?\}', clean_output)
                    for item in items:
                        source = re.search(r'"source":\s*"([^"]+)"', item)
                        target = re.search(r'"target":\s*"([^"]+)"', item)
                        rel = re.search(r'"relationship":\s*"([^"]+)"', item)
                        if source and target and rel:
                            relationships.append({
                                'source': source.group(1),
                                'target': target.group(1),
                                'relationship': rel.group(1)
                            })

            for rel in relationships:
                source = rel['source']
                target = rel['target']
                description = rel['relationship']

                if source not in G:
                    module = next((info['module'] for t, info in table_info.items() if t.lower() == source.lower()), "Unknown")
                    G.add_node(source, type='table', detail="No description available", module=module)
                if target not in G:
                    module = next((info['module'] for t, info in table_info.items() if t.lower() == target.lower()), "Unknown")
                    G.add_node(target, type='table', detail="No description available", module=module)

                G.add_edge(source, target, description=description, type='table_relation')

            print(f"Added {len(relationships)} relationships from batch {batch_num + 1}")

        except Exception as e:
            print(f"Error parsing LLM output for batch {batch_num + 1}: {e}")
            print("Raw LLM output:")
            print(llm_output)

    print(f"\nFinal graph created with {len(G.nodes)} nodes and {len(G.edges)} edges")

    print("\nRelationships identified by the LLM:")
    for source, target, data in G.edges(data=True):
        if data.get('type') == 'table_relation':
            source_module = G.nodes[source].get('module', 'Unknown')
            target_module = G.nodes[target].get('module', 'Unknown')
            print(f"Relationship: {source} ({source_module}) → {target} ({target_module}): {data['description']}")

    return G

def augment_graph_with_columns(table_columns_markdown, table_relation, llm, G=None, batch_size=30, retry_delay=60):
    """
    Augment the existing graph with column information.
    
    Args:
        table_columns_markdown (str): Markdown table with column information
        table_relation: DataFrame or markdown string containing foreign key relationships with columns:
                        Module_Name, Source_Table_Name, Foreign_Key, Target_Table_Name
        llm: The language model to use for relationship extraction
        G (nx.DiGraph, optional): Existing graph to augment. If None, creates a new graph.
        batch_size (int): Number of columns to process in each batch
        retry_delay (int): Seconds to wait after a rate limit error
        
    Returns:
        nx.DiGraph: The updated graph
    """
    if G is None:
        G = nx.DiGraph()
    
    try:
        # Parse the column information from markdown, handling multi-line descriptions
        column_data = []
        lines = table_columns_markdown.strip().split('\n')
        header = False

        current_ui_field = None
        current_module = None
        current_table = None
        current_column = None
        current_column_value = None
        current_data_type = None
        current_column_detail = ""

        for line in lines:
            if line.startswith('|:'):
                header = True
                continue

            if header and line.startswith('|'):
                parts = line.split('|')
                if len(parts) >= 8:
                    ui_field_name = parts[1].strip()
                    module_name = parts[2].strip()
                    table_name = parts[3].strip()
                    column_name = parts[4].strip()
                    column_value = parts[5].strip()
                    data_type = parts[6].strip()
                    column_detail = parts[7].strip() if len(parts) > 7 else ""

                    # New column entry
                    if table_name and column_name:
                        if current_table and current_column and current_column_detail:
                            column_data.append({
                                'ui_field_name': current_ui_field,
                                'module_name': current_module,
                                'table_name': current_table,
                                'column_name': current_column,
                                'column_value': current_column_value,
                                'data_type': current_data_type,
                                'column_detail': current_column_detail,
                            })
                        current_ui_field = ui_field_name
                        current_module = module_name
                        current_table = table_name
                        current_column = column_name
                        current_column_value = column_value
                        current_data_type = data_type
                        current_column_detail = column_detail
                    # Continuation of previous column's description
                    elif current_table and current_column and (not table_name and not column_name) and column_detail:
                        current_column_detail += " " + column_detail

        # Add the last column
        if current_table and current_column and current_column_detail:
            column_data.append({
                'ui_field_name': current_ui_field,
                'module_name': current_module,
                'table_name': current_table,
                'column_name': current_column,
                'column_value': current_column_value,
                'data_type': current_data_type,
                'column_detail': current_column_detail,
            })

        # Add column nodes and connect them to their tables
        for col in column_data:
            table_name = col['table_name']
            column_name = col['column_name']
            data_type = col['data_type']
            column_detail = col['column_detail']
            module_name = col['module_name']
            ui_field_name = col['ui_field_name']
            column_value = col['column_value']

            column_node_id = f"{table_name}.{column_name}"

            G.add_node(column_node_id, 
                      type='column', 
                      table=table_name,
                      module=module_name,
                      ui_field=ui_field_name,
                      column_value=column_value,
                      data_type=data_type, 
                      detail=column_detail)

            if table_name in G:
                G.add_edge(table_name, column_node_id, type='has_column')
            else:
                G.add_node(table_name, type='table', module=module_name, detail="Table added from column data")
                G.add_edge(table_name, column_node_id, type='has_column')

        # Process foreign key relationships from table_relation
        # Check if table_relation is a string (markdown) and convert to DataFrame if needed
        if isinstance(table_relation, str):
            print("Converting table relationship markdown to DataFrame...")
            # Parse the markdown table into a DataFrame
            relation_data = []
            lines = table_relation.strip().split('\n')
            header_found = False
            column_indices = None
            
            for line in lines:
                if '|' not in line:
                    continue
                    
                if line.startswith('|:'):
                    header_found = True
                    continue
                    
                if not header_found:
                    # This should be the header line
                    headers = [h.strip() for h in line.split('|')[1:-1]]
                    # Find indices for required columns
                    try:
                        module_idx = headers.index('MODULE_NAME')
                        source_table_idx = headers.index('SOURCE_TABLE_NAME')
                        foreign_key_idx = headers.index('FOREIGN_KEY')
                        target_table_idx = headers.index('TARGET_TABLE_NAME')
                        column_indices = {
                            'Module_Name': module_idx,
                            'Source_Table_Name': source_table_idx,
                            'Foreign_Key': foreign_key_idx,
                            'Target_Table_Name': target_table_idx
                        }
                        header_found = True
                    except ValueError as e:
                        print(f"Warning: Required column not found in header: {e}")
                        print(f"Headers found: {headers}")
                        # Use positional indices as fallback
                        column_indices = {
                            'Module_Name': 0,
                            'Source_Table_Name': 1,
                            'Foreign_Key': 2,
                            'Target_Table_Name': 3
                        }
                    continue
                
                # Process data rows
                if header_found and column_indices:
                    parts = [p.strip() for p in line.split('|')[1:-1]]
                    if len(parts) >= max(column_indices.values()) + 1:
                        relation_data.append({
                            'Module_Name': parts[column_indices['Module_Name']],
                            'Source_Table_Name': parts[column_indices['Source_Table_Name']],
                            'Foreign_Key': parts[column_indices['Foreign_Key']],
                            'Target_Table_Name': parts[column_indices['Target_Table_Name']]
                        })
            
            # Convert to DataFrame
            fk_df = pd.DataFrame(relation_data)
            print(f"Extracted {len(fk_df)} foreign key relationships from markdown")
        else:
            # Already a DataFrame
            fk_df = table_relation
        
        # Now process the foreign key relationships
        for _, row in fk_df.iterrows():
            module_name = row.get('Module_Name', '')
            source_table = row.get('Source_Table_Name', '')
            foreign_key = row.get('Foreign_Key', '')
            target_tables_str = row.get('Target_Table_Name', '')
            
            # Skip if any required field is missing
            if not source_table or not foreign_key or not target_tables_str:
                continue
                
            # Split target tables (may be comma-separated)
            target_tables = [table.strip() for table in target_tables_str.split(',')]
            
            # Add source table if not already in graph
            if source_table not in G:
                G.add_node(source_table, type='table', module=module_name, detail="Table added from foreign key data")
                
            # Create foreign key column node if not exists
            source_fk_node_id = f"{source_table}.{foreign_key}"
            if source_fk_node_id not in G:
                G.add_node(source_fk_node_id, 
                          type='column', 
                          table=source_table,
                          module=module_name,
                          ui_field='',
                          column_value='',
                          data_type='', 
                          detail=f"Foreign key to {target_tables_str}")
                G.add_edge(source_table, source_fk_node_id, type='has_column')
            
            # Connect to each target table
            for target_table in target_tables:
                # Add target table if not already in graph
                if target_table not in G:
                    G.add_node(target_table, type='table', module=module_name, detail="Table added from foreign key data")
                
                # Create or find matching ID column in target table
                target_pk_node_id = f"{target_table}.{foreign_key}"  # Use same column name as foreign key
                
                # Check if the target column already exists
                if target_pk_node_id not in G:
                    # Create the target column if it doesn't exist
                    G.add_node(target_pk_node_id, 
                              type='column', 
                              table=target_table,
                              module=module_name,
                              ui_field='',
                              column_value='',
                              data_type='', 
                              detail="Primary key referenced by foreign keys")
                    G.add_edge(target_table, target_pk_node_id, type='has_column')
                
                # Connect the foreign key column to the target column
                G.add_edge(source_fk_node_id, target_pk_node_id, 
                         description=f"Foreign key from {source_table} to {target_table}", 
                         type='column_relation')
                
                print(f"Foreign Key Relationship: {source_fk_node_id} → {target_pk_node_id}")

        return G

    except Exception as e:
        print(f"Error processing column data: {e}")
        traceback.print_exc()
        return G

def dataframe_to_markdown(df: pd.DataFrame) -> str:
    """Convert a DataFrame to a Markdown table format."""
    markdown = df.to_markdown(index=False)
    return markdown