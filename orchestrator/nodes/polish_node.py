# orchestrator/nodes/polish_node.py
"""
润色节点：统一润色整篇文档

功能：
- 检查章节连贯性
- 统一术语和表述
- 修正前后矛盾
- 优化过渡衔接
"""

import sys
from pathlib import Path
from typing import Dict, Any

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orchestrator.state import RFPState, WorkflowStage
from tools import registry


POLISH_PROMPT = """# 任务
你是一位资深投标文档编辑，请对以下投标应答草稿进行统一润色。

# 润色要点
1. **连贯性**：检查各章节之间是否衔接自然，补充过渡句
2. **一致性**：统一术语表述（如"我司"、"本公司"、"投标人"等）
3. **矛盾检查**：检查是否有前后矛盾的数据或表述
4. **语言优化**：修正重复啰嗦、表达不清的地方
5. **格式统一**：统一编号格式、标点使用

# 输出要求
直接输出润色后的完整文档，保持原有章节结构。

# 待润色文档
{content}

请开始润色："""


def polish_node(state: RFPState) -> Dict[str, Any]:
    """
    润色节点
    
    输入:
        - drafts: 应答草稿列表
        - project_name: 项目名称
    
    输出:
        - polished_content: 润色后的完整内容
        - stage: 更新为 POLISH
    """
    drafts = state["drafts"]
    project_name = state["project_name"]
    model = state.get("model", "deepseek-chat")
    
    logs = state.get("logs", [])
    logs.append("[polish_node] 开始统一润色")
    
    # 组装完整文档
    full_content = assemble_drafts(state)
    
    # 调用LLM润色
    result = registry.execute("llm_generate", {
        "prompt": POLISH_PROMPT.format(content=full_content),
        "system_prompt": "你是一位专业的投标文档编辑，擅长文档润色和优化。",
        "model": model,
        "max_tokens": 8192  # 允许更长的输出
    })
    
    if result.is_success:
        polished_content = result.data.get("content", full_content)
        logs.append("[polish_node] 润色完成")
        
        # 保存润色后的版本
        save_result = registry.execute("save_draft", {
            "content": polished_content,
            "project_name": project_name + "_润色版",
            "output_dir": "./drafts",
            "format": "md"
        })
        
        polished_path = save_result.data.get("file_path", "") if save_result.is_success else ""
        
        return {
            "polished_content": polished_content,
            "polished_path": polished_path,
            "api_calls": state.get("api_calls", 0) + 1,
            "logs": logs
        }
    else:
        logs.append(f"[polish_node] 润色失败: {result.error}")
        return {
            "polished_content": full_content,  # 使用原文
            "logs": logs,
            "error": result.error
        }


def assemble_drafts(state: RFPState) -> str:
    """组装草稿为完整文档"""
    from datetime import datetime
    
    lines = [
        f"# {state['project_name']} 投标应答草稿",
        "",
        f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**招标文件**：{Path(state['file_path']).name}",
        "",
        "---",
        ""
    ]
    
    # 按类别分组
    categories = {}
    for draft in state["drafts"]:
        cat = draft["title"].split(" - ")[0] if " - " in draft["title"] else "其他"
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(draft)
    
    # 组装各章节
    for cat, cat_drafts in categories.items():
        lines.append(f"## {cat}部分")
        lines.append("")
        
        for draft in cat_drafts:
            lines.append(f"### {draft['title']}")
            lines.append("")
            lines.append(draft["content"])
            lines.append("")
    
    return "\n".join(lines)