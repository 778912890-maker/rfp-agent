# agent/agents/optimizer/__init__.py
"""
优化器模块

组件：
- GapAnalyzer: 差距分析器
- StrategySelector: 策略选择器
- RewriteEngine: 重写引擎
- OptimizationLoop: 基础优化循环
- SmartOptimizationLoop: 智能优化循环（退火+学习）
- AsyncOptimizationLoop: 异步优化循环（不阻塞UI）
- MultiPathExplorer: 多路径探索（并行选优）

优化方向：
1. 内容增强：增加案例、架构、技术细节
2. 结构优化：调整章节顺序、突出评分重点
3. 关键词优化：覆盖 RFP 关键术语

推荐用法：
- 简单场景：quick_optimize()
- 不阻塞UI：AsyncOptimizationLoop + st_async_optimize()
- 追求最优：MultiPathExplorer
"""

from .gap_analyzer import GapAnalyzer, Gap, GapType
from .strategy_selector import StrategySelector, OptimizationStrategy, OptimizationDirection, StrategyPlan
from .rewrite_engine import RewriteEngine, RewriteResult
from .optimization_loop import OptimizationLoop, OptimizationResult
from .smart_loop import SmartOptimizationLoop, SmartLoopResult, LoopState
from .async_loop import AsyncOptimizationLoop, AsyncOptimizationState, st_async_optimize
from .multi_path import MultiPathExplorer, MultiPathResult, PathResult, quick_optimize

__all__ = [
    # 差距分析
    'GapAnalyzer',
    'Gap',
    'GapType',
    
    # 策略选择
    'StrategySelector',
    'OptimizationStrategy',
    'OptimizationDirection',
    'StrategyPlan',
    
    # 重写引擎
    'RewriteEngine',
    'RewriteResult',
    
    # 优化循环
    'OptimizationLoop',
    'OptimizationResult',
    
    # 智能循环
    'SmartOptimizationLoop',
    'SmartLoopResult',
    'LoopState',
    
    # 异步循环（推荐UI场景）
    'AsyncOptimizationLoop',
    'AsyncOptimizationState',
    'st_async_optimize',
    
    # 多路径探索
    'MultiPathExplorer',
    'MultiPathResult',
    'PathResult',
    'quick_optimize'
]