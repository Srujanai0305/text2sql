# src/conversation_utils.py

import json
import re
from typing import Optional, Dict, Any, Tuple

from src.gemini_chat import init_llm


def _extract_json(text: str) -> Dict[str, Any]:
    """
    Extract first JSON object from text and parse it.
    Falls back to direct json.loads if needed.
    """
    try:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group())
        return json.loads(text)
    except Exception:
        raise ValueError(f"Could not parse JSON from LLM text: {text[:200]}...")


def classify_and_rewrite_question(
    user_question: str,
    last_turn: Optional[Dict[str, Any]] = None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Decide if the user_question is:
      - a follow-up to the last_turn, or
      - a brand new question.

    If it's a follow-up, rewrite it into a proper standalone question that matches the intent of the user and
    that can be sent to the Text-to-SQL pipeline.

    Returns:
      (effective_question, meta)
      where meta = {"intent": "follow_up"|"new", "raw_llm_json": {...}}
    """

    # If there is no previous turn, it's obviously a new question
    if not last_turn:
        return user_question, {
            "intent": "new",
            "raw_llm_json": {"intent": "new", "rewritten_question": user_question},
        }

    prev_question = last_turn.get("user_question", "")
    prev_sql = last_turn.get("sql_query", "")
    prev_summary = last_turn.get("summary", "")
    prev_res = last_turn.get("result_df","")
    prev_result_preview = last_turn.get("result_preview_json", "")

    system_instructions = """
You are a classifier and rewriter for a Text-to-SQL chatbot.

You get:
- The user's PREVIOUS QUESTION and its answer (summary,previous data frame and SQL query),
- The NEW USER QUESTION.

Your tasks:

1. Determine if the NEW USER QUESTION is:
   - a FOLLOW-UP that depends on the previous answer/results, or
   - a completely NEW question that does not depend on the previous context.

2. If it is a FOLLOW-UP, rewrite the NEW USER QUESTION into a fully self-contained
   question that includes all necessary context derived from the previous question and answer and can act as a standalone question.

3. If it is a NEW question, you may keep it as-is in the rewritten_question.

ALWAYS answer in JSON ONLY, with this exact structure:

{
  "intent": "follow_up" | "new",
  "rewritten_question": "..."
}

- Do NOT add any extra keys.
- Do NOT add comments or explanations.
- Do NOT include markdown.
"""

    prompt = f"""
{system_instructions}

PREVIOUS QUESTION:
{prev_question}

PREVIOUS SQL:
{prev_sql}

PREVIOUS FETCHED DATAFRAME:
{prev_res}

PREVIOUS SUMMARY:
{prev_summary}

PREVIOUS RESULT PREVIEW (JSON):
{prev_result_preview}

NEW USER QUESTION:
{user_question}
"""

    llm = init_llm("gemini-2.0-flash-001")
    raw_text = llm.invoke(prompt)

    try:
        data = _extract_json(raw_text)
    except Exception:
        # Fallback: treat as new if parsing fails
        data = {
            "intent": "new",
            "rewritten_question": user_question,
        }

    intent = data.get("intent", "new")
    rewritten = data.get("rewritten_question", user_question) or user_question

    effective_question = rewritten if intent == "follow_up" else user_question

    return effective_question, {
        "intent": intent,
        "raw_llm_json": data,
        "raw_llm_text": raw_text,
    }
