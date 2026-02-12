import streamlit as st
import pandas as pd

from src.graph_utils import get_graph, get_query_processor
from src.executor import execute_sqlserver_query
from src.summarizer import summarize_results
from src.conversation_utils import classify_and_rewrite_question  # NEW


st.set_page_config(
    page_title="Text-to-SQL Chatbot",
    page_icon="🧠",
    layout="wide"
)

st.title("🧠 Text-to-SQL Chatbot")

# --- Conversation history in Streamlit session ---
# Each item:
# {
#   "user_question", "effective_question",
#   "intent", "sql_query", "summary",
#   "result_df", "result_preview_json"
# }
if "history" not in st.session_state:
    st.session_state["history"] = []

st.markdown(
    """
Ask questions in natural language about your data.  
I'll convert it to SQL, run it on SQL Server, and show you:
- The **results table**
- A **summary** of the answer

You can also ask **follow-up questions** like:
- "Now show only the worst 5 tags"
- "Filter to Plant 3 instead"
- "Compare this month with last month"

The app will classify if it's a follow-up or a new question.
"""
)

# Input area
with st.form("query-form"):
    question = st.text_area(
        "Enter your question",
        value="Top 10 Tags by Ppk (best performing parameters) across the location Vilayat and building plant 2 for current Month",
        height=120,
    )
    submitted = st.form_submit_button("Run query")

if submitted:
    if not question.strip():
        st.warning("Please enter a question before running the query.")
    else:
        sql_query = None
        result_df = None
        summary = None

        try:
            # --- Decide if this is follow-up or new question ---
            last_turn = st.session_state["history"][-1] if st.session_state["history"] else None
            effective_question, intent_meta = classify_and_rewrite_question(
                user_question=question,
                last_turn=last_turn,
            )
            intent_label = intent_meta.get("intent", "new")

            # ✅ Real-time step-by-step status
            with st.status(
                f"Detected intent: {intent_label.upper()} — Starting Text-to-SQL pipeline...",
                expanded=True,
            ) as status:

                # Step 1: Build graph & query processor
                status.update(label="1/4: Building graph & query processor...", state="running")
                graph = get_graph()
                if graph is None:
                    raise RuntimeError("Graph object is None. Please check get_graph().")
                query_processor = get_query_processor(graph)
                if query_processor is None:
                    raise RuntimeError("Query processor is None. Please check get_query_processor().")

                # Step 2: Generate SQL
                status.update(
                    label=f"2/4: Generating SQL from your question "
                          f"({'follow-up' if intent_label == 'follow_up' else 'new'})...",
                    state="running",
                )
                sql_query = query_processor.answer_question(effective_question)

                # Step 3: Execute SQL
                status.update(label="3/4: Executing SQL on SQL Server...", state="running")
                result_df = execute_sqlserver_query(sql_query)

                if not isinstance(result_df, pd.DataFrame):
                    raise TypeError("execute_sqlserver_query() did not return a pandas DataFrame.")

                # Step 4: Validate & summarize
                status.update(label="4/4: Validating results & generating summary...", state="running")
                result_for_summary = result_df.head(50)
                result_json = result_for_summary.to_json(orient="records")
                summary = summarize_results(effective_question, result_json)

                status.update(label="✅ Done: Results generated and summarized.", state="complete")

                # --- Update conversation history (for follow-ups) ---
                st.session_state["history"].append({
                    "user_question": question,
                    "effective_question": effective_question,
                    "intent": intent_label,
                    "sql_query": sql_query,
                    "summary": summary,
                    "result_df": result_df,
                    "result_preview_json": result_json,
                    "classifier_raw": intent_meta.get("raw_llm_json", {}),
                })

        except Exception as e:
            st.error(f"Error: {e}")
        else:
            # 🔽 Collapsible Generated SQL (collapsed by default)
            with st.expander("🔍 View Generated SQL", expanded=False):
                if sql_query:
                    st.code(sql_query, language="sql")
                else:
                    st.write("No SQL was generated.")

            # 📊 Results & 📝 Summary & 🗂 History tabs
            tab_results, tab_summary, tab_history = st.tabs(
                ["📊 Results", "📝 Summary", "🗂 Conversation history"]
            )

            with tab_results:
                st.subheader("Query Results")
                if result_df is None or result_df.empty:
                    st.info("The query executed successfully but returned no rows.")
                else:
                    st.caption(f"Returned {len(result_df)} rows.")
                    st.dataframe(result_df)

            with tab_summary:
                st.subheader("Answer Summary")
                if not summary:
                    st.info("No summary was generated.")
                else:
                    st.write(summary)

            with tab_history:
                st.subheader("Conversation history (this session)")
                history = st.session_state["history"]
                if not history:
                    st.info("No history yet.")
                else:
                    for i, turn in enumerate(reversed(history), start=1):
                        idx = len(history) - i
                        label_prefix = "FOLLOW-UP" if turn.get("intent") == "follow_up" else "NEW"
                        title = f"Turn {idx + 1}: {label_prefix} – {turn['user_question'][:80]}"

                        with st.expander(title):
                            st.markdown(f"**User question:** {turn['user_question']}")
                            st.markdown(f"**Effective question used for SQL:** {turn['effective_question']}")
                            st.markdown(f"**Intent:** `{turn.get('intent', 'new')}`")

                            if "summary" in turn and turn["summary"]:
                                st.markdown("**Summary:**")
                                st.write(turn["summary"])

                            if "sql_query" in turn and turn["sql_query"]:
                                st.markdown("**SQL:**")
                                st.code(turn["sql_query"], language="sql")

                            # Optional: show small preview of results
                            if "result_df" in turn and isinstance(turn["result_df"], pd.DataFrame):
                                st.markdown("**Result preview (first 5 rows):**")
                                st.dataframe(turn["result_df"].head(5))
