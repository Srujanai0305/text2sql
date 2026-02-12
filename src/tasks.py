import pandas as pd
from src.graph_utils import get_graph, get_query_processor
from src.executor import execute_sqlserver_query
from src.summarizer import summarize_results



def generate_rule_based_sql( question):
            graph = get_graph()
            query_processor = get_query_processor(graph) if graph else None
            sql_query = query_processor.answer_question(question)
            result = execute_sqlserver_query(sql_query)
            print(result)
            summary = summarize_results(question,result.head(50).to_json(orient="records"))
            print(summary)




generate_rule_based_sql("Top 10 Tags by Ppk (best performing parameters) across the location Vilayat plant 2 for current Month")