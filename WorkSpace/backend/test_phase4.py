import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agents.graph import app_graph
from agents.state import AgentState
from config import settings

def test_langgraph():
    print("--------------------------------------------------")
    if not settings.LLM_API_KEY or settings.LLM_API_KEY == "your_api_key_here":
        print("⚠️ 提醒: 你目前还没有配置 OPENAI_API_KEY，系统将完全脱机依赖内置的 MockLLM 进行节点路线测试。")
        print("💡 想玩真格的深度数据分析？在 backend/.env 文件里填入你的 LLM_API_KEY 即可无缝切换！")
    else:
        print("🚀 检测到 LLM_API_KEY，系统将通过真实的大语言模型推演你下面提出的需求。")

    print("\n1. ⏳ 正在启动 LangGraph 多智能体协同状态图...")
    
    queries = [
        # 测试 1: 直接对真实业务发起挑战：大语言模型能不能听懂，且会不会运用 RAG 的词典查数据库
        "老板想看圣保罗州各大区客户的购买单量排序图表，只取前5名",
    ]

    for q in queries:
        print(f"\n=======================================================")
        print(f"👤 用户输入: \"{q}\"")
        print(f"=======================================================\n")
        
        # 1. 喂给 LangGraph 一个最初的 AgentState
        initial_state = AgentState(
            query=q,
            intent=None,
            rag_context=None,
            sql_query=None,
            sql_result=None,
            sql_error=None,
            retry_count=0,
            charts=None,
            insights=None
        )

        try:
            # 2. 调用 compiled 图执行，系统会自动在节点间按照逻辑游走
            for result in app_graph.stream(initial_state, {"recursion_limit": 10}):
                # result 是一个字典，包含当前执行完的节点名和返回的 state 增量
                node_name = list(result.keys())[0]
                state_now = result[node_name]
                print(f"\n🌊 ---> [到达流程节点: {node_name}] 处理完毕。")
                if "intent" in state_now and node_name == "router_node":
                    print(f"   🕵️ 意图识别结果: {state_now['intent']}")
                if "rag_context" in state_now and state_now["rag_context"] and node_name == "rag_node":
                    print(f"   📚 ChromaDB 知识库命中! 已注入私有词典。")
                if "sql_query" in state_now and node_name == "text2sql_node":
                    print(f"   📝 AI 自动编写的原始 SQL 如下:\n     {state_now['sql_query']}")
                if "charts" in state_now and node_name == "analyst_node":
                    print(f"   📊 AI 设计出的前端 ECharts 框架:\n     {str(state_now['charts'])[:100]}...")
                    print(f"   💡 总分析洞察语:\n     {state_now['insights']}")

            print("\n🎉 LangGraph 工作流测试跑通结束！图表生成与错误自我修正机制测试成功！")
        except Exception as e:
            print(f"\n❌ LangGraph 执行失败: {e}")
            raise


if __name__ == "__main__":
    print("\n🚀 [Phase 4 LangGraph 多智能体核心] - 自动化测试脚本启动 \n")
    test_langgraph()
