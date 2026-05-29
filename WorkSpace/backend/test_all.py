import sys
from agents.llm_setup import get_llm
from langchain_core.messages import HumanMessage
from database import engine

print("Testing LLM...")
llm = get_llm()
try:
    res = llm.invoke([HumanMessage(content="你好")])
    print("LLM Success:", res.content[:50])
except Exception as e:
    print("LLM Error:", type(e).__name__, e)

print("Testing DB...")
from sqlalchemy import text
try:
    with engine.connect() as conn:
        res = conn.execute(text("SELECT 1"))
        print("DB Success:", list(res))
except Exception as e:
    print("DB Error:", type(e).__name__, e)
