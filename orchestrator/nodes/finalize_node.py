# orchestrator/nodes/finalize_node.py
"""
定稿节点：保存输出文件

功能：
- 生成最终草稿文件
- 生成审核报告（如果有）
- 统计信息
"""

import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orchestrator.state import RFPState, WorkflowStage
from tools import registry


def build_markdown_content(state: RFPState) -> str:
    """构建 Markdown 内容"""
    
    lines = [
        f"# {state['project_name']} 投标应答草稿",
        "",
        f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**招标文件**：{Path(state['file_path']).name}",
        f"**预算金额**：{state['budget']}万元" if state['budget'] else "",
        "",
        "---",
        "",
        "## 📋 项目概览",
        "",
        f"- **项目名称**：{state['project_name']}",
        f"- **预算金额**：{state['budget']}万元" if state['budget'] else "",
        f"- **评分项数量**：{len(state['scoring_criteria'])}项",
        "",
        "---",
        "",
        "## ⚠️ 风险提示汇总",
        ""
    ]
    
    # 收集所有风险
    all_risks: List[str] = []
    for draft in state["drafts"]:
        for risk in draft.get("risk_flags", []):
            all_risks.append(f"- **{draft['title']}**：{risk}")
    
    if all_risks:
        lines.extend(all_risks)
    else:
        lines.append("（无高风险内容）")
    
    lines.extend(["", "---", "", "## 📝 应答内容", ""])
    
    # 按类别分组
    categories: Dict[str, List] = {}
    for draft in state["drafts"]:
        cat = draft["title"].split(" - ")[0] if " - " in draft["title"] else "其他"
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(draft)
    
    # 输出各部分
    for cat, cat_drafts in categories.items():
        lines.append(f"### {cat}部分")
        lines.append("")
        
        for draft in cat_drafts:
            lines.append(f"#### {draft['title']}")
            lines.append("")
            lines.append(draft["content"])
            lines.append("")
            
            if draft.get("source_refs"):
                lines.append("**引用来源**：")
                for ref in draft["source_refs"]:
                    lines.append(f"- {ref}")
                lines.append("")
            
            lines.append("---")
            lines.append("")
    
    # 添加统计信息
    lines.extend([
        "## 📊 统计信息",
        "",
        f"- 生成章节：{len(state['drafts'])}个",
        f"- 风险标记：{len(all_risks)}处",
        f"- API调用：{state.get('api_calls', 0)}次",
        "",
        "---",
        "",
        "*本文档由RFP智能应答Agent自动生成，请人工审核后使用*"
    ])
    
    return "\n".join(lines)


def build_review_report(state: RFPState) -> str:
    """构建审核报告"""
    
    lines = [
        f"# {state['project_name']} 审核报告",
        "",
        f"**审核时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**审核模型**：deepseek-reasoner",
        "",
        "---",
        ""
    ]
    
    for review in state.get("reviews", []):
        lines.append(f"## {review['title']}")
        lines.append("")
        lines.append(review["review"])
        lines.append("")
        lines.append("---")
        lines.append("")
    
    return "\n".join(lines)


def finalize_node(state: RFPState) -> Dict[str, Any]:
    """
    定稿节点
    
    输入:
        - drafts: 应答草稿列表
        - project_name: 项目名称
    
    输出:
        - output_path: 输出文件路径
        - review_path: 审核报告路径（如果有）
        - stage: 更新为 FINALIZE
    """
    logs = state.get("logs", [])
    logs.append("[finalize_node] 开始定稿")
    
    # 构建并保存草稿
    content = build_markdown_content(state)
    
    result = registry.execute("save_draft", {
        "content": content,
        "project_name": state["project_name"],
        "output_dir": "./drafts",
        "format": "md"
    })
    
    output_path = ""
    if result.is_success:
        output_path = result.data.get("file_path", "")
        logs.append(f"[finalize_node] 草稿已保存: {output_path}")
    else:
        logs.append(f"[finalize_node] 保存失败: {result.error}")
    
    # 保存审核报告
    review_path = None
    if state.get("reviews"):
        review_content = build_review_report(state)
        review_result = registry.execute("save_draft", {
            "content": review_content,
            "project_name": state["project_name"] + "_review",
            "output_dir": "./drafts",
            "format": "md"
        })
        if review_result.is_success:
            review_path = review_result.data.get("file_path", "")
            logs.append(f"[finalize_node] 审核报告已保存: {review_path}")
    
    logs.append("[finalize_node] 定稿完成")
    
    return {
        "output_path": output_path,
        "review_path": review_path,
        "stage": WorkflowStage.FINALIZE.value,
        "logs": logs
    }