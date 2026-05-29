import sys
print("Loading chromadb...")
try:
    from services.rag_service import rag_service
    print("Querying chromadb...")
    res = rag_service.query_metric("测试", n_results=1)
    print("Result:", res)
except Exception as e:
    print("Error:", e)
