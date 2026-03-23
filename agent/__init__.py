# agent/__init__.py
"""
Agent 层：智能代理

职责：
- 意图识别：理解用户想做什么
- 对话管理：管理多轮对话状态
- 执行引擎：调度工具和工作流
- 状态管理：维护会话状态
"""

from .agent import RFPAgent
from .intent import IntentRecognizer, Intent
from .dialog import DialogManager, Session
from .executor import Executor

__all__ = [
    'RFPAgent',
    'IntentRecognizer',
    'Intent',
    'DialogManager',
    'Session',
    'Executor'
]