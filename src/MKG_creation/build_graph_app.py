import streamlit as st
import pandas as pd
import networkx as nx
import os
from dotenv import load_dotenv
from warnings import filterwarnings
import json
from types import SimpleNamespace
import pickle

# Google / Vertex AI imports
from vertexai.generative_models import GenerativeModel
import vertexai
from google.oauth2 import service_account

# Suppress warnings
filterwarnings("ignore")

from graph_builder import create_table_relationship_graph, augment_graph_with_columns, dataframe_to_markdown
from graph_visualizer import visualize_graph_interactive

# Set page config
st.set_page_config(
    page_title="SQL Query Generator",
    page_icon=" ",
    layout="wide"
)

# Load environment variables
load_dotenv()

# ============================
# 🔹 GEMINI LLM IMPLEMENTATION
# ============================

# Vertex AI Configuration
PROJECT_ID = "interactive-ai-01-454009"
REGION = "us-central1"
CREDENTIALS_PATH = "credentials.json"

# Initialize Vertex AI
try:
    creds = service_account.Credentials.from_service_account_file(CREDENTIALS_PATH)
    vertexai.init(project=PROJECT_ID, location=REGION, credentials=creds)
except Exception as e:
    st.error(f"Error initializing Vertex AI: {e}")

class GeminiLLM:
    """
    Wrapper for Gemini similar to OllamaLLM interface.
    Ensures llm.invoke(prompt) returns SimpleNamespace(content="...")
    """

    def __init__(self, model_name="gemini-2.0-flash-001"):
        self.model_name = model_name
        self.model = GenerativeModel(self.model_name)

    def invoke(self, prompt: str):
        """Generate text using Gemini Flash model."""
        try:
            response = self.model.generate_content(
                prompt,
                generation_config={
                    "temperature": 0.0,
                    "top_p": 1.0,
                    "top_k": 40
                }
            )
            return SimpleNamespace(content=response.text, raw=response.text)
        except Exception as e:
            st.error(f"Gemini Error: {str(e)}")
            return SimpleNamespace(content="", raw="", error=str(e))


def init_llm():
    """Initialize Gemini LLM and return the wrapper."""
    try:
        st.success("Gemini LLM Initialized Successfully")
        return GeminiLLM()
    except Exception as e:
        st.error(f"Failed to initialize Gemini LLM: {e}")
        return None


# Create directories
os.makedirs("data/Schema_file", exist_ok=True)
os.makedirs("data/MKG", exist_ok=True)
os.makedirs("data/IKG_file", exist_ok=True)

# =============================
# DATA LOADER
# =============================
@st.cache_data
def load_data(file_path=None):
    try:
        if file_path is None:
            return None
        
        if not os.path.exists(file_path):
            st.error(f"File not found: {file_path}")
            return None

        xls = pd.ExcelFile(file_path)
        required_sheets = ["Table_details", "Column_details", "Tables_ForeignKey_Relation"]

        for sheet in required_sheets:
            if sheet not in xls.sheet_names:
                st.error(f"Missing sheet: {sheet}")
                return None

        table_details_data = pd.read_excel(file_path, sheet_name="Table_details")
        table_columns_data = pd.read_excel(file_path, sheet_name="Column_details")
        table_rel_data = pd.read_excel(file_path, sheet_name="Tables_ForeignKey_Relation")

        return {
            'table_details_data': table_details_data,
            'table_columns_data': table_columns_data,
            'table_realationships_data': table_rel_data,
            'table_details_markdown': dataframe_to_markdown(table_details_data),
            'table_columns_markdown': dataframe_to_markdown(table_columns_data),
            'table_realationships_markdown': dataframe_to_markdown(table_rel_data)
        }
    except Exception as e:
        st.error(f"Error loading data: {str(e)}")
        return None


# =============================
# GRAPH BUILDER
# =============================
@st.cache_resource
def get_graph(_llm, data):
    try:
        graph_file = "data/MKG/database_graph.gpickle"

        with st.spinner("Building database graph..."):
            G = create_table_relationship_graph(
                data['table_details_markdown'],
                _llm,
                batch_size=5
            )

        with st.spinner("Adding column relationships..."):
            G = augment_graph_with_columns(
                data['table_columns_markdown'],
                data['table_realationships_markdown'],
                _llm,
                G=G,
                batch_size=3
            )

        with open(graph_file, 'wb') as f:
            pickle.dump(G, f)

        return G
    except Exception as e:
        st.error(f"Graph build error: {str(e)}")
        return None


# ===========================================================
# START STREAMLIT APP
# ===========================================================
st.title("Database Schema Analyzer")

if 'uploaded_file' not in st.session_state:
    st.session_state.uploaded_file = None

llm = init_llm()
data = None

# Load existing graph if exists
try:
    if os.path.exists("data/MKG/database_graph.gpickle"):
        with open("data/MKG/database_graph.gpickle", "rb") as f:
            G = pickle.load(f)
        st.success("Loaded existing MKG graph.")
    else:
        G = None
except:
    G = None

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Graph Generater",
    "Database Schema",
    "Graph Visualization",
    "IKG Manager",
    "IKG Data Viewer"
])

# ===========================================================
# TAB 1 — GRAPH GENERATOR
# ===========================================================
with tab1:
    st.header("Upload Excel File and Create Graph")

    excel_file = st.file_uploader("Choose an Excel schema file", type=["xlsx", "xls"])

    if st.button("Upload File"):
        if excel_file:
            dest = os.path.join("data/Schema_file", excel_file.name)
            with open(dest, "wb") as f:
                f.write(excel_file.getbuffer())
            st.session_state.uploaded_file = dest
            st.success(f"Uploaded: {excel_file.name}")
        else:
            st.warning("Please select a file first.")

    if st.button("Create Graph"):
        if st.session_state.uploaded_file:
            file_data = load_data(st.session_state.uploaded_file)
            if file_data:
                G = get_graph(llm, file_data)
                st.success("Graph created successfully.")
        else:
            st.warning("Upload a file first.")

    # Download MKG graph
    if os.path.exists("data/MKG/database_graph.gpickle"):
        with open("data/MKG/database_graph.gpickle", "rb") as f:
            st.download_button(
                label="Download MKG Graph",
                data=f.read(),
                file_name="database_graph.gpickle"
            )

# ===========================================================
# TAB 2 — SCHEMA VIEWER
# ===========================================================
with tab2:
    st.header("Database Schema Explorer")
    schema_dir = "data/Schema_file"
    files = os.listdir(schema_dir)

    if files:
        selected = st.selectbox("Select Schema File", files)
        df_file = os.path.join(schema_dir, selected)
        sheets = pd.ExcelFile(df_file).sheet_names
        sheet = st.selectbox("Select Sheet", sheets)
        st.dataframe(pd.read_excel(df_file, sheet_name=sheet))
    else:
        st.info("No schema files found.")

    if G:
        st.subheader("Graph Tables")
        tables = []
        for node, attrs in G.nodes(data=True):
            if attrs.get("type") == "table":
                tables.append({"Table": node, "Module": attrs.get("module", ""), "Description": attrs.get("detail", "")})
        st.dataframe(pd.DataFrame(tables))

# ===========================================================
# TAB 3 — GRAPH VISUALIZER
# ===========================================================
with tab3:
    st.header("Knowledge Graph Visualization")
    
    if G is None:
        st.warning("No graph data available. Please upload a file and create a graph first.")
    else:
        # Button to generate visualization - simplified without filtering options
        if st.button("Generate Complete Graph Visualization"):
            with st.spinner("Generating complete graph visualization..."):
                # Use the complete graph without any filtering
                st.info(f"Visualizing the complete graph with {G.number_of_nodes()} nodes and {G.number_of_edges()} edges")
                
                # Set the path for the HTML visualization in the MKG folder
                html_file_path = os.path.join("data/MKG", "graph_visualization.html")
                
                # Generate HTML visualization using the complete graph and save to MKG folder
                html_file = visualize_graph_interactive(G, html_file_path)
                
                # Display in Streamlit (reading from the MKG folder)
                with open(html_file, 'r', encoding='utf-8') as f:
                    html_content = f.read()
                    
                st.components.v1.html(html_content, height=800)
                
                # Provide download link for the visualization
                with open(html_file, 'rb') as f:
                    html_bytes = f.read()
                
                st.download_button(
                    label="Download HTML Visualization",
                    data=html_bytes,
                    file_name="graph_visualization.html",
                    mime="text/html",
                    help="Download the graph visualization as an HTML file"
                )
            
                st.warning("The complete graph visualization may be large and slow to render. Be patient while it loads.")
                
        st.info("The graph visualization shows tables (blue) and columns (orange) with their relationships.")


# ===========================================================
# TAB 4 — IKG MANAGER
# ===========================================================
with tab4:
    st.header("IKG Manager")

    ikg_file = st.file_uploader("Upload IKG Excel File", type=["xlsx", "xls"])

    if st.button("Upload IKG File"):
        if ikg_file:
            dest = os.path.join("data/IKG_file", ikg_file.name)
            with open(dest, "wb") as f:
                f.write(ikg_file.getbuffer())
            st.success("IKG file uploaded.")
        else:
            st.warning("Select a file first.")

    st.subheader("Existing IKG Files")
    ikg_files = os.listdir("data/IKG_file")
    for f in ikg_files:
        st.write("-", f)

# ===========================================================
# TAB 5 — IKG VIEWER
# ===========================================================
with tab5:
    st.header("IKG Data Viewer")

    ikg_dir = "data/IKG_file"
    files = [f for f in os.listdir(ikg_dir) if f.endswith((".xlsx", ".xls"))]

    if files:
        selected = st.selectbox("Select IKG File", files)
        df = pd.read_excel(os.path.join(ikg_dir, selected))
        st.dataframe(df)
    else:
        st.info("No IKG files found.")

# Footer
st.markdown("---")
st.markdown("Built with Streamlit + Gemini (Vertex AI)")
