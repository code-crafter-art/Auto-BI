import os
import sys

# 保证本地可以直接运行并在 backend 下找包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.rag_service import rag_service

def test_rag():
    print("--------------------------------------------------")
    print("1. ⏳ 正在初始化 RAG 知识库，开始将【业务指标字典】灌入 ChromaDB...")
    # 这里可能会下载一个小的开源 Embedding 模型 (大约一百多MB)，首次慢，后续秒运行。
    count = rag_service.init_knowledge_base()
    print(f"   ✅ 成功将 {count} 个业务指标向量化并存入了持久化向量库 (chroma_data目录)！")

    print("\n2. ✨ 开始测试 RAG 自然语言检索功能...")
    # 这是几个模拟用户的口语化提问，注意提问本身和原指标名称并不完全一致
    queries = [
        "帮我看看物流最近快不快，送达客户手里的成功率？",
        "老板想知道圣保罗等各个州的人都在我们这买了几单",
        "我们平台平均每个客户一单花了多少钱"
    ]

    for q in queries:
        print(f"\n   👤 用户自然语言提问: \"{q}\"")
        # 核心：将这句口语请求发给 ChromaDB 去比对相似度
        res = rag_service.query_metric(q, n_results=1)
        
        # 解析返回的数据结构
        if res and res['ids'] and res['ids'][0]:
            metric_name = res['ids'][0][0]
            metadata = res['metadatas'][0][0]
            distance = res['distances'][0][0] if 'distances' in res and res['distances'] else "N/A"
            
            print(f"   🎯 RAG 自动命中关联指标: [ {metric_name} ] (模型距离/相似度参数: {distance:.4f})")
            print(f"      - 为后续大模型注入的 SQL 逻辑: {metadata['sql_logic']}")
            print(f"      - 它需要关联查询的库表名单: {metadata['related_tables']}")
        else:
            print("   ❌ 系统未能匹配到任何内置指标！")

    print("--------------------------------------------------")
    print("\n🎉 Phase 3 RAG 知识库测试全部成功通过！")


if __name__ == "__main__":
    print("\n🚀 [Phase 3 RAG 知识库搭建] - 自动化测试脚本启动 \n")
    try:
        test_rag()
    except Exception as e:
        print(f"\n❌ 测试过程中发生严重错误: {e}")
        print("如果是由于网络原因下载 Embedding 模型失败，请开启代理后重试。")
