import sys
from agents.llm_setup import get_llm
from langchain_core.messages import HumanMessage

print("Getting LLM...")
llm = get_llm()
print("Invoking LLM...")
try:
    res = llm.invoke([HumanMessage("hi")])
    print(res.content)
except Exception as e:
    print("Error:", e)
