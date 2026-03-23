# agent/agents/optimizer/optimization_loop.py
"""
优化循环：迭代优化直到达标

控制：
- 最大迭代次数
- 目标得分
- 终止条件
"""

from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
import logging
import time

from .gap_analyzer import GapAnalyzer, Gap
from .strategy_selector import StrategySelector, StrategyPlan, OptimizationStrategy
from .rewrite_engine import RewriteEngine

logger = logging.getLogger(__name__)


@dataclass
class OptimizationResult:
    """优化结果"""
    success: bool
    original_score: float
    final_score: float
    improvement: float
    iterations: int
    optimized_drafts: List[Dict]
    trace: List[Dict] = field(default_factory=list)
    message: str = ""


class OptimizationLoop:
    """
    优化循环
    
    迭代优化直到：
    1. 达到目标得分
    2. 达到最大迭代次数
    3. 无法继续改进
    """
    
    def __init__(
        self,
        target_score_percentage: float = 80.0,
        max_iterations: int = 3,
        min_improvement: float = 2.0
    ):
        """
        初始化
        
        Args:
            target_score_percentage: 目标得分率（%）
            max_iterations: 最大迭代次数
            min_improvement: 最小改进阈值（低于此值停止）
        """
        self.target_score_percentage = target_score_percentage
        self.max_iterations = max_iterations
        self.min_improvement = min_improvement
        
        self.gap_analyzer = GapAnalyzer()
        self.strategy_selector = StrategySelector()
        self.rewrite_engine = RewriteEngine()
    
    def run(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        score_result: Dict,
        context: Dict = None,
        on_iteration: Callable = None
    ) -> OptimizationResult:
        """
        执行优化循环
        
        Args:
            drafts: 应答草稿
            criteria: 评分标准
            score_result: 当前得分结果
            context: 额外上下文
            on_iteration: 每次迭代回调
        
        Returns:
            OptimizationResult: 优化结果
        """
        context = context or {}
        
        # 初始状态
        current_score = score_result.get("total_score", 0)
        max_score = score_result.get("max_score", 100)
        original_score = current_score
        current_drafts = drafts.copy()
        
        trace = []
        iterations = 0
        
        logger.info(f"开始优化循环，当前得分: {current_score}/{max_score}")
        
        while iterations < self.max_iterations:
            iterations += 1
            iteration_start = time.time()
            
            logger.info(f"=== 迭代 {iterations} ===")
            
            # 1. 分析差距
            gaps = self.gap_analyzer.analyze(
                current_drafts,
                criteria,
                {"total_score": current_score, "max_score": max_score},
                context.get("relevant_cases", [])
            )
            
            if not gaps:
                logger.info("无差距，优化完成")
                break
            
            # 2. 选择策略
            plans = self.strategy_selector.select(gaps)
            
            if not plans:
                logger.info("无可用策略，优化结束")
                break
            
            # 取最优策略
            best_plan = plans[0]
            logger.info(f"选择策略: {best_plan.strategy.value}, 预计提升: {best_plan.estimated_improvement:.1f}")
            
            # 3. 执行重写
            optimized_drafts = self._apply_strategy(
                current_drafts,
                best_plan,
                context
            )
            
            # 4. 重新评分
            new_score_result = self._rescore(optimized_drafts, criteria, context)
            new_score = new_score_result.get("total_score", 0)
            
            # 计算改进
            improvement = new_score - current_score
            
            iteration_time = time.time() - iteration_start
            
            # 记录轨迹
            trace.append({
                "iteration": iterations,
                "strategy": best_plan.strategy.value,
                "direction": best_plan.direction.value,
                "score_before": current_score,
                "score_after": new_score,
                "improvement": improvement,
                "gaps_addressed": len(best_plan.target_gaps),
                "time_seconds": iteration_time
            })
            
            logger.info(f"迭代 {iterations} 完成，得分: {current_score} → {new_score}，改进: {improvement:+.1f}")
            
            # 回调
            if on_iteration:
                on_iteration(iterations, {
                    "score": new_score,
                    "improvement": improvement,
                    "strategy": best_plan.strategy.value
                })
            
            # 检查终止条件
            percentage = new_score / max_score * 100 if max_score > 0 else 0
            
            # 条件1：达到目标
            if percentage >= self.target_score_percentage:
                logger.info(f"达到目标得分率: {percentage:.1f}%")
                current_score = new_score
                current_drafts = optimized_drafts
                break
            
            # 条件2：改进太小
            if improvement < self.min_improvement:
                logger.info(f"改进太小 ({improvement:.1f})，停止优化")
                break
            
            # 更新状态
            current_score = new_score
            current_drafts = optimized_drafts
        
        # 生成结果
        total_improvement = current_score - original_score
        final_percentage = current_score / max_score * 100 if max_score > 0 else 0
        
        success = final_percentage >= self.target_score_percentage
        
        return OptimizationResult(
            success=success,
            original_score=original_score,
            final_score=current_score,
            improvement=total_improvement,
            iterations=iterations,
            optimized_drafts=current_drafts,
            trace=trace,
            message=f"优化完成：{original_score:.1f} → {current_score:.1f}（+{total_improvement:.1f}分，{iterations}轮）"
        )
    
    def _apply_strategy(
        self,
        drafts: List[Dict],
        plan: StrategyPlan,
        context: Dict
    ) -> List[Dict]:
        """应用优化策略"""
        optimized = []
        
        for draft in drafts:
            # 检查是否在目标范围内
            is_target = any(
                gap.criterion_item in draft.get("title", "")
                for gap in plan.target_gaps
            )
            
            if is_target:
                # 执行重写
                result = self.rewrite_engine.rewrite(
                    content=draft.get("content", ""),
                    strategy=plan.strategy,
                    context={
                        **context,
                        "draft": draft,
                        "criterion": plan.target_gaps[0].metadata.get("criterion", {}),
                        "gap": plan.target_gaps[0] if plan.target_gaps else None
                    }
                )
                
                optimized.append({
                    **draft,
                    "content": result.rewritten,
                    "optimized": True,
                    "optimization_strategy": plan.strategy.value
                })
            else:
                optimized.append(draft)
        
        return optimized
    
    def _rescore(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        context: Dict
    ) -> Dict:
        """重新评分"""
        from scoring import ScoringEngine, ScoringContext
        
        engine = ScoringEngine()
        
        # 合并内容
        combined = "\n\n".join([
            f"## {d.get('title', '')}\n{d.get('content', '')}"
            for d in drafts
        ])
        
        score_context = ScoringContext(
            quote_price=context.get("quote_price"),
            budget_limit=context.get("budget_limit"),
            lowest_price=context.get("lowest_price")
        )
        
        result = engine.score(combined, criteria, score_context)
        
        return {
            "total_score": result.total_score,
            "max_score": result.max_score,
            "percentage": result.percentage
        }


# ==================== 便捷函数 ====================

def optimize_drafts(
    drafts: List[Dict],
    criteria: List[Dict],
    score_result: Dict,
    target_percentage: float = 80.0,
    max_iterations: int = 3
) -> OptimizationResult:
    """
    优化草稿
    
    Args:
        drafts: 应答草稿
        criteria: 评分标准
        score_result: 当前得分
        target_percentage: 目标得分率
        max_iterations: 最大迭代次数
    
    Returns:
        OptimizationResult
    """
    loop = OptimizationLoop(
        target_score_percentage=target_percentage,
        max_iterations=max_iterations
    )
    
    return loop.run(drafts, criteria, score_result)