# tools/__init__.py
"""
工具层：标准化工具接口

所有工具继承 BaseTool，统一接口，便于编排层调用
"""

from .base import BaseTool, ToolResult, ToolStatus, ToolRegistry, registry
from .knowledge_tool import KnowledgeTool, KnowledgeAddCaseTool, KnowledgeStatsTool
from .parser_tool import ParserTool, ExtractScoringTableTool
from .llm_tool import LLMGenerateTool, LLMReviewTool
from .file_tool import SaveDraftTool, ReadFileTool, GenerateTemplateTool, ListDraftsTool
from .scoring_tool import ScoringTool, DeductionDetectTool, ScoreReportTool, RuleManageTool

__all__ = [
    'BaseTool',
    'ToolResult', 
    'ToolStatus',
    'ToolRegistry',
    'registry',
    'KnowledgeTool',
    'KnowledgeAddCaseTool',
    'KnowledgeStatsTool',
    'ParserTool',
    'ExtractScoringTableTool',
    'LLMGenerateTool',
    'LLMReviewTool',
    'SaveDraftTool',
    'ReadFileTool',
    'GenerateTemplateTool',
    'ListDraftsTool',
    'ScoringTool',
    'DeductionDetectTool',
    'ScoreReportTool',
    'RuleManageTool'
]