# agent/agents/__init__.py
"""
Multi-Agent Pipeline

架构：
                        ┌─────────┐
                        │ planner │
                        └────┬────┘
                             │
                    ┌────────┴────────┐
                    ↓                 ↓
              ┌──────────┐      ┌──────────┐
              │ generator│      │  scorer  │  ← 并行
              └────┬─────┘      └────┬─────┘
                   │                 │
                   └────────┬────────┘
                            ↓
                     ┌──────────┐
                     │ reviewer │
                     └────┬─────┘
                          │
              ┌───────────┴───────────┐
              ↓                       ↓
        ┌──────────┐           ┌──────────┐
        │ optimizer│           │  done    │  ← 条件边
        └────┬─────┘           └──────────┘
             │                       ↑
             └───────────────────────┘  ← 循环优化

特性：
- 每个 Agent 职责单一
- 支持并行执行
- 支持条件边和循环
- 状态通过 Context 传递
"""

from .base_agent import BaseAgent, AgentContext, AgentResult, AgentStatus
from .planner_agent import PlannerAgent
from .generator_agent import GeneratorAgent
from .reviewer_agent import ReviewerAgent
from .scoring_agent import ScoringAgent
from .optimizer_agent import OptimizerAgent
from .pipeline import AgentPipeline, PipelineResult, create_default_pipeline, run_rfp_pipeline
from .workflow import WorkflowGraph, CompiledWorkflow, create_rfp_workflow, NodeState

__all__ = [
    # 基类
    'BaseAgent',
    'AgentContext',
    'AgentResult',
    'AgentStatus',
    
    # Agent 实现
    'PlannerAgent',
    'GeneratorAgent',
    'ReviewerAgent',
    'ScoringAgent',
    'OptimizerAgent',
    
    # Pipeline 模式
    'AgentPipeline',
    'PipelineResult',
    'create_default_pipeline',
    'run_rfp_pipeline',
    
    # Workflow Graph 模式
    'WorkflowGraph',
    'CompiledWorkflow',
    'create_rfp_workflow',
    'NodeState'
]