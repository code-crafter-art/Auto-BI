import os
from dotenv import load_dotenv
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction

load_dotenv()

ef = OpenAIEmbeddingFunction(
    api_key=os.getenv("LLM_API_KEY"),
    api_base=os.getenv("LLM_BASE_URL"),
    model_name="BAAI/bge-m3"
)

res = ef(["测试文本"])
print("EMBEDDING SUCCESS, length:", len(res[0]))
