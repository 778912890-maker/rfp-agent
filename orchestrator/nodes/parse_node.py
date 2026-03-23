# orchestrator/nodes/parse_node.py
"""
解析节点：解析招标文件

功能：
- 提取评分标准
- 提取项目信息
- 识别表格
"""

import sys
from pathlib import Path
from typing import Dict, Any

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orchestrator.state import RFPState, WorkflowStage
from tools import registry


def parse_node(state: RFPState) -> Dict[str, Any]:
    """
    解析招标文件节点
    
    输入:
        - file_path: 招标文件路径
    
    输出:
        - project_name: 项目名称
        - budget: 预算金额
        - total_pages: 总页数
        - scoring_criteria: 评分标准列表
        - stage: 更新为 PARSE
    """
    file_path = state["file_path"]
    max_items = state["max_items"]
    
    # 添加日志
    logs = state.get("logs", [])
    logs.append(f"[parse_node] 开始解析: {file_path}")
    
    # 调用解析工具
    result = registry.execute("parse_tender", {
        "file_path": file_path,
        "extract_tables": True,
        "extract_criteria": True
    })
    
    if not result.is_success:
        return {
            "stage": WorkflowStage.ERROR.value,
            "error": result.error,
            "logs": logs + [f"[parse_node] 解析失败: {result.error}"]
        }
    
    data = result.data
    criteria = data.get("scoring_criteria", [])[:max_items]
    
    logs.append(f"[parse_node] 解析完成: {data.get('project_name', 'N/A')}")
    logs.append(f"[parse_node] 评分标准: {len(criteria)} 条")
    
    return {
        "project_name": data.get("project_name", ""),
        "budget": data.get("budget", ""),
        "total_pages": data.get("total_pages", 0),
        "scoring_criteria": criteria,
        "stage": WorkflowStage.PARSE.value,
        "logs": logs
    }