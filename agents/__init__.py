# agents/__init__.py
"""
Agent 模块

多 Agent 分工协作架构，借鉴：
- Autonomous RFP Agent 的多 Agent 设计
- AI-Powered RFP Analyzer 的 Agent 分工
"""

from .base import BaseAgent, AgentResult
from .extractor import ExtractorAgent
from .retriever import RetrieverAgent
from .generator import GeneratorAgent
from .checker import CheckerAgent
from .reviewer import ReviewerAgent
from .orchestrator import AgentOrchestrator, create_standard_workflow, create_quick_workflow

__all__ = [
    # 基类
    "BaseAgent",
    "AgentResult",
    # Agent 实现
    "ExtractorAgent",
    "RetrieverAgent",
    "GeneratorAgent",
    "CheckerAgent",
    "ReviewerAgent",
    # 编排器
    "AgentOrchestrator",
    # 工作流工厂函数
    "create_standard_workflow",
    "create_quick_workflow",
]