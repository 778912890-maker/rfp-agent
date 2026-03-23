# orchestrator/nodes/generate_node.py
"""
生成节点：调用LLM生成应答

功能：
- 生成单个评分项的应答
- 批量生成所有应答
"""

import sys
import os
from pathlib import Path
from typing import Dict, Any, List

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orchestrator.state import RFPState, WorkflowStage, DraftSectionItem
from tools import registry


# 系统提示词
SYSTEM_PROMPT_DRAFT = """# 角色定位
你是一位资深售前专家，拥有15年以上的政府/企业软件项目投标经验。

# 输出规范
1. 使用正式公文语言
2. 使用编号列表组织内容
3. 数据引用准确，避免模糊表述
4. 标注需要人工确认的内容（用 ⚠️ 标记）

# 应答结构
每个应答应包含：
1. 需求理解：简述对招标需求的理解
2. 应答内容：针对具体需求逐条响应
3. 支撑材料：引用知识库内容作为佐证
4. 风险提示：标注需要人工确认的内容"""


def generate_single_draft(
    criteria: Dict,
    search_results: List[Dict],
    model: str
) -> DraftSectionItem:
    """生成单个评分项的应答"""
    
    # 构建提示
    prompt = f"""# 评分项信息
类别：{criteria['category']}
评分项：{criteria['item']}
最高分值：{criteria['max_score']}分
评分说明：{criteria['description']}

# 知识库检索结果
{format_search_results(search_results)}

# 任务
请根据以上信息，撰写针对该评分项的应答内容。要求：
1. 突出我司优势，争取最高分
2. 引用知识库内容作为支撑
3. 如涉及具体数字、工期、人员配置等承诺，请用 ⚠️ 标注"""
    
    result = registry.execute("llm_generate", {
        "prompt": prompt,
        "system_prompt": SYSTEM_PROMPT_DRAFT,
        "model": model
    })
    
    if result.is_success:
        content = result.data.get("content", "")
    else:
        content = f"[生成失败: {result.error}]"
    
    # 提取引用来源
    source_refs = [r.get("metadata", {}).get("source_file", "") for r in search_results if r.get("metadata")]
    
    # 识别风险标记
    risk_flags = []
    if "⚠️" in content or "承诺" in content:
        risk_flags.append("包含需要人工确认的内容")
    
    return DraftSectionItem(
        title=f"{criteria['category']} - {criteria['item']}",
        content=content,
        source_refs=source_refs,
        risk_flags=risk_flags
    )


def format_search_results(results: List[Dict]) -> str:
    """格式化检索结果"""
    if not results:
        return "（无相关检索结果）"
    
    lines = []
    for i, r in enumerate(results, 1):
        source = r.get("metadata", {}).get("source_file", "未知来源")
        text = r.get("text", "")[:200]
        distance = r.get("distance", 0)
        lines.append(f"[{i}] 来源：{source}")
        lines.append(f"    相关度：{(1-distance):.2%}")
        lines.append(f"    内容：{text}...")
    
    return "\n".join(lines)


def generate_node(state: RFPState) -> Dict[str, Any]:
    """
    生成单个应答节点（用于迭代生成）
    
    输入:
        - current_draft_index: 当前索引
        - scoring_criteria: 评分标准
        - search_results: 检索结果
        - model: LLM模型
    
    输出:
        - drafts: 更新的草稿列表
        - current_draft_index: 递增索引
    """
    index = state["current_draft_index"]
    criteria = state["scoring_criteria"]
    search_results = state["search_results"]
    model = state["model"]
    drafts = state.get("drafts", [])
    
    logs = state.get("logs", [])
    
    if index >= len(criteria):
        # 所有评分项已处理完成
        return {
            "stage": WorkflowStage.GENERATE.value,
            "logs": logs + ["[generate_node] 所有评分项已生成完成"]
        }
    
    c = criteria[index]
    logs.append(f"[generate_node] 生成第 {index + 1}/{len(criteria)} 项: {c['item']}")
    
    # 生成应答
    draft = generate_single_draft(
        c,
        search_results.get(c["item"], []),
        model
    )
    
    drafts.append(draft)
    
    return {
        "drafts": drafts,
        "current_draft_index": index + 1,
        "api_calls": state.get("api_calls", 0) + 1,
        "logs": logs
    }


def generate_all_node(state: RFPState) -> Dict[str, Any]:
    """
    批量生成所有应答节点
    
    一次性生成所有评分项的应答
    """
    criteria = state["scoring_criteria"]
    search_results = state["search_results"]
    model = state["model"]
    
    logs = state.get("logs", [])
    logs.append(f"[generate_all_node] 开始批量生成 {len(criteria)} 个评分项的应答")
    
    drafts: List[DraftSectionItem] = []
    api_calls = 0
    
    for i, c in enumerate(criteria):
        logs.append(f"[generate_all_node] 生成第 {i + 1}/{len(criteria)} 项: {c['item']}")
        
        draft = generate_single_draft(
            c,
            search_results.get(c["item"], []),
            model
        )
        drafts.append(draft)
        api_calls += 1
    
    logs.append(f"[generate_all_node] 批量生成完成")
    
    return {
        "drafts": drafts,
        "current_draft_index": len(criteria),
        "api_calls": state.get("api_calls", 0) + api_calls,
        "stage": WorkflowStage.GENERATE.value,
        "logs": logs
    }