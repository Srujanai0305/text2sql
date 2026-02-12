import json
from vertexai.generative_models import GenerativeModel
import vertexai
from google.oauth2 import service_account



# Gemini / Vertex AI setup
PROJECT_ID = "interactive-ai-01-454009"
REGION = "us-central1"
CREDENTIALS_PATH = r"src/credentials.json"



# === Vertex AI init ===
vertexai.init(
    project=PROJECT_ID,
    location=REGION,
    credentials=service_account.Credentials.from_service_account_file(CREDENTIALS_PATH)
)





# --- Gemini summary generation ---
def summarize_results(question, results):
    try:
        if not results or len(results) == 0:
            return "No data found for your query."
        result_str = json.dumps(results, indent=2)
        model = GenerativeModel("gemini-2.0-flash-001")
        prompt = f"""
Summarize the following SQL query results in a concise and user-friendly way.
Do NOT return raw data, just explain key insights in 2–3 sentences.

Question:
{question}

Query Results (first 5 rows):
{result_str}
"""
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Gemini summary error: {e}")
        return "Summary unavailable."



