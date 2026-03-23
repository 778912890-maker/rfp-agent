# orchestrator/workflow.py
"""
工作流定义：使用 LangGraph 构建 RFP 应答工作流

核心流程：
解析 → 检索 → 生成 → 审核（可选） → 定稿
"""

import sys
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).parent.parent))

from langgraph.graph import StateGraph, END

from orchestrator.state import RFPState, create_initial_state
from orchestrator.nodes import (
    parse_node,
    retrieve_node,
    generate_all_node,
    review_node,
    polish_node,
    finalize_node
)


def should_review(state: RFPState) -> Literal["review", "finalize"]:
    """条件边：判断是否需要审核"""
    if state.get("enable_review", False):
        return "review"
    return "finalize"


def should_continue_generating(state: RFPState) -> Literal["generate", "finalize"]:
    """条件边：判断是否继续生成（用于迭代模式）"""
    current = state.get("current_draft_index", 0)
    total = len(state.get("scoring_criteria", []))
    
    if current < total:
        return "generate"
    return "finalize"


def create_rfp_workflow():
    """
    创建 RFP 应答工作流
    
    流程：
    parse → retrieve → generate → [review] → polish → finalize
    
    Returns:
        编译后的工作流图
    """
    # 创建状态图
    workflow = StateGraph(RFPState)
    
    # 添加节点
    workflow.add_node("parse", parse_node)
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("generate", generate_all_node)
    workflow.add_node("review", review_node)
    workflow.add_node("polish", polish_node)
    workflow.add_node("finalize", finalize_node)
    
    # 设置入口点
    workflow.set_entry_point("parse")
    
    # 添加边
    workflow.add_edge("parse", "retrieve")
    workflow.add_edge("retrieve", "generate")
    
    # 条件边：是否需要审核
    workflow.add_conditional_edges(
        "generate",
        should_review,
        {
            "review": "review",
            "polish": "polish"  # 不审核则直接润色
        }
    )
    
    # 审核后润色
    workflow.add_edge("review", "polish")
    
    # 润色后定稿
    workflow.add_edge("polish", "finalize")
    
    # 定稿后结束
    workflow.add_edge("finalize", END)
    
    # 编译
    return workflow.compile()


class RFPWorkflow:
    """
    RFP 工作流封装
    
    提供简单的接口来执行工作流
    """
    
    def __init__(self):
        self.app = create_rfp_workflow()
    
    def run(
        self,
        file_path: str,
        company_id: str = "default",
        use_cache: bool = True,
        enable_review: bool = False,
        max_items: int = 10,
        model: str = "deepseek-chat"
    ) -> RFPState:
        """
        执行工作流
        
        Args:
            file_path: 招标文件路径
            company_id: 公司ID
            use_cache: 是否使用缓存
            enable_review: 是否启用审核
            max_items: 最大处理项数
            model: LLM模型
        
        Returns:
            最终状态
        """
        # 创建初始状态
        initial_state = create_initial_state(
            file_path=file_path,
            company_id=company_id,
            use_cache=use_cache,
            enable_review=enable_review,
            max_items=max_items,
            model=model
        )
        
        # 执行工作流
        final_state = self.app.invoke(initial_state)
        
        return final_state
    
    def run_with_progress(
        self,
        file_path: str,
        company_id: str = "default",
        use_cache: bool = True,
        enable_review: bool = False,
        max_items: int = 10,
        model: str = "deepseek-chat",
        progress_callback=None
    ):
        """
        执行工作流（带进度回调）
        
        Args:
            progress_callback: 进度回调函数 callback(stage, state)
        """
        initial_state = create_initial_state(
            file_path=file_path,
            company_id=company_id,
            use_cache=use_cache,
            enable_review=enable_review,
            max_items=max_items,
            model=model
        )
        
        # 流式执行
        for event in self.app.stream(initial_state):
            for node_name, node_state in event.items():
                if progress_callback:
                    progress_callback(node_name, node_state)
        
        return node_state


# ==================== 测试 ====================

def test_workflow():
    """测试工作流"""
    import os
    
    print("="*50)
    print("RFP 工作流测试")
    print("="*50)
    
    # 设置环境变量
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    os.environ["LLM_API_KEY"] = os.getenv("LLM_API_KEY", "")
    
    workflow = RFPWorkflow()
    
    test_file = "sample_data/tenders/zhejiang_tender_2022.pdf"
    
    if os.path.exists(test_file):
        print(f"\n处理文件: {test_file}")
        
        # 进度回调
        def on_progress(stage, state):
            print(f"  [{stage}] {state.get('logs', [''])[-1] if state.get('logs') else ''}")
        
        # 执行
        result = workflow.run(
            file_path=test_file,
            enable_review=False,  # 测试时不启用审核（节省API调用）
            max_items=3  # 只处理3项
        )
        
        print(f"\n结果:")
        print(f"  项目名称: {result.get('project_name', 'N/A')}")
        print(f"  评分标准: {len(result.get('scoring_criteria', []))} 条")
        print(f"  生成草稿: {len(result.get('drafts', []))} 个")
        print(f"  输出文件: {result.get('output_path', 'N/A')}")
        print(f"  API调用: {result.get('api_calls', 0)} 次")
        
        if result.get("error"):
            print(f"  错误: {result['error']}")
    else:
        print(f"测试文件不存在: {test_file}")


if __name__ == "__main__":
    test_workflow()