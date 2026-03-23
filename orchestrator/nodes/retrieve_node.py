# orchestrator/nodes/retrieve_node.py
"""
检索节点：从知识库检索相关内容

功能：
- 针对每个评分项检索相关案例
- 汇总检索结果
"""

import sys
from pathlib import Path
from typing import Dict, Any, List

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orchestrator.state import RFPState, WorkflowStage, SearchResultItem
from tools import registry


def retrieve_node(state: RFPState) -> Dict[str, Any]:
    """
    检索知识库节点
    
    输入:
        - scoring_criteria: 评分标准列表
        - company_id: 公司ID
    
    输出:
        - search_results: 检索结果字典
        - stage: 更新为 RETRIEVE
    """
    criteria = state["scoring_criteria"]
    company_id = state["company_id"]
    
    logs = state.get("logs", [])
    logs.append(f"[retrieve_node] 开始检索知识库")
    
    search_results: Dict[str, List[SearchResultItem]] = {}
    
    for c in criteria:
        query = f"{c['item']} {c['category']}"
        
        result = registry.execute("knowledge_search", {
            "query": query,
            "n_results": 3,
            "company_id": company_id
        })
        
        if result.is_success:
            search_results[c["item"]] = result.data.get("results", [])
        else:
            search_results[c["item"]] = []
    
    logs.append(f"[retrieve_node] 检索完成: {len(search_results)} 个评分项")
    
    return {
        "search_results": search_results,
        "stage": WorkflowStage.RETRIEVE.value,
        "logs": logs
    }