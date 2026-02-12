
import os
import pickle
from pathlib import Path
from src.query_processor import GraphQueryProcessor

def get_graph():    
    graph_file = next(Path("src/MKG_creation/data/MKG").glob("database_graph*.gpickle"), None)
    if os.path.exists(graph_file):
        with open(graph_file, "rb") as f:
            G = pickle.load(f)
    else:
        G = None
    return G

def get_query_processor(graph):
    return GraphQueryProcessor(graph=graph)

