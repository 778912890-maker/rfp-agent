# orchestrator/nodes/review_node.py
"""
审核节点：使用专家模型审核应答

功能：
- 审核应答内容
- 识别风险点
- 提出改进建议
"""

import sys
from pathlib import Path
from typing import Dict, Any, List

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orchestrator.state import RFPState, WorkflowStage
from tools import registry


def review_node(state: RFPState) -> Dict[str, Any]:
    """
    审核节点
    
    输入:
        - drafts: 应答草稿列表
        - scoring_criteria: 评分标准
    
    输出:
        - reviews: 审核结果列表
        - stage: 更新为 REVIEW
    """
    drafts = state["drafts"]
    criteria = state["scoring_criteria"]
    
    logs = state.get("logs", [])
    logs.append(f"[review_node] 开始专家审核")
    
    reviews: List[Dict[str, Any]] = []
    api_calls = state.get("api_calls", 0)
    
    # 只审核前几个（节省成本）
    max_reviews = min(3, len(drafts))
    
    for i in range(max_reviews):
        draft = drafts[i]
        c = criteria[i] if i < len(criteria) else {}
        
        logs.append(f"[review_node] 审核第 {i + 1}/{max_reviews} 项")
        
        result = registry.execute("llm_review", {
            "content": draft["content"],
            "context": f"评分项: {c.get('item', '')}, 分值: {c.get('max_score', 0)}分"
        })
        
        if result.is_success:
            reviews.append({
                "title": draft["title"],
                "review": result.data.get("review", ""),
                "model": result.data.get("model", "deepseek-reasoner")
            })
            api_calls += 1
        else:
            reviews.append({
                "title": draft["title"],
                "review": f"审核失败: {result.error}",
                "model": "error"
            })
    
    logs.append(f"[review_node] 审核完成: {len(reviews)} 项")
    
    return {
        "reviews": reviews,
        "api_calls": api_calls,
        "stage": WorkflowStage.REVIEW.value,
        "logs": logs
    }