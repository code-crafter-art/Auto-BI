import os
import logging
import chromadb
from services.metrics_dict import BUSINESS_METRICS_DICT
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

CHROMA_DB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "chroma_data")

class RAGService:
    def __init__(self):
        self._ready = False
        self.collection = None
        self._init_chromadb()

    def _init_chromadb(self):
        """初始化 ChromaDB，API Key 不可用时静默降级"""
        api_key = os.getenv("LLM_API_KEY")
        if not api_key or api_key == "your_api_key_here":
            logger.warning("⚠️ 未配置 LLM_API_KEY，ChromaDB RAG 不可用")
            return

        try:
            from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction

            self.client = chromadb.PersistentClient(path=CHROMA_DB_DIR)
            self.embedding_function = OpenAIEmbeddingFunction(
                api_key=api_key,
                api_base=os.getenv("LLM_BASE_URL"),
                model_name="BAAI/bge-m3"
            )
            self.collection = self.client.get_or_create_collection(
                name="business_metrics",
                embedding_function=self.embedding_function,
                metadata={"hnsw:space": "cosine"}
            )
            self._ready = True
            logger.info("✅ ChromaDB RAG 就绪")
        except Exception as e:
            logger.warning(f"⚠️ ChromaDB 初始化失败: {e}")

    def init_knowledge_base(self):
        if not self._ready:
            logger.warning("ChromaDB 未就绪，跳过知识库初始化")
            return 0

        documents, metadatas, ids = [], [], []
        for metric_name, conf in BUSINESS_METRICS_DICT.items():
            ids.append(metric_name)
            documents.append(f"指标名称: {metric_name}\n指标定义与描述: {conf['description']}")
            metadatas.append({
                "name": metric_name,
                "sql_logic": conf["sql_logic"],
                "related_tables": ",".join(conf["related_tables"]),
            })

        self.collection.upsert(documents=documents, metadatas=metadatas, ids=ids)
        return len(ids)

    def query_metric(self, query_text: str, n_results: int = 3):
        if not self._ready:
            return None
        return self.collection.query(query_texts=[query_text], n_results=n_results)

    def query_with_expansion(self, query_text: str, n_results: int = 3):
        if not self._ready:
            return None
        import re
        keywords = re.findall(r'[\w一-鿿]+', query_text)
        expanded = " ".join(keywords[:5]) if len(keywords) > 3 else query_text
        return self.collection.query(
            query_texts=[query_text, expanded],
            n_results=n_results
        )


rag_service = RAGService()
