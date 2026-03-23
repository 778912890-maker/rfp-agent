# agent/agents/optimizer_agent.py
"""
优化 Agent：优化应答内容

整合四个子组件：
- GapAnalyzer: 差距分析器
- StrategySelector: 策略选择器
- RewriteEngine: 重写引擎
- OptimizationLoop: 优化循环

三个优化方向：
1. 内容增强：增加案例、架构、技术细节
2. 结构优化：调整章节顺序、突出评分重点
3. 关键词优化：覆盖 RFP 关键术语
"""

from typing import Dict, List
from .base_agent import BaseAgent, AgentContext, AgentResult, AgentStatus
from .optimizer import (
    GapAnalyzer,
    StrategySelector,
    RewriteEngine,
    OptimizationLoop,
    OptimizationResult
)


class OptimizerAgent(BaseAgent):
    """
    优化 Agent
    
    输入：草稿 + 审核意见 + 得分分析
    输出：优化后的草稿
    """
    
    name = "optimizer"
    description = "优化应答内容，提升得分"
    
    def __init__(self, config: Dict = None):
        super().__init__(config)
        
        # 初始化子组件
        self.gap_analyzer = GapAnalyzer()
        self.strategy_selector = StrategySelector()
        self.rewrite_engine = RewriteEngine()
        
        # 优化配置
        self.target_percentage = config.get("target_percentage", 80.0) if config else 80.0
        self.max_iterations = config.get("max_iterations", 3) if config else 3
    
    def should_skip(self, context: AgentContext) -> bool:
        """如果没有草稿，跳过"""
        return not context.drafts
    
    def run(self, context: AgentContext) -> AgentResult:
        """执行优化"""
        actions = {
            "optimize_content": self._action_optimize_content,
            "fix_issues": self._action_fix_issues,
            "enhance_draft": self._action_enhance_draft,
            "analyze_gaps": self._action_analyze_gaps,
        }
        
        current_step = self._get_current_step(context)
        action = current_step.get("action", "optimize_content")
        handler = actions.get(action, self._action_optimize_content)
        
        return handler(context)
    
    def _get_current_step(self, context: AgentContext) -> Dict:
        """获取当前步骤"""
        for step in context.plan:
            if step.get("agent") == self.name and step.get("status") == "pending":
                return step
        return {}
    
    def _action_optimize_content(self, context: AgentContext) -> AgentResult:
        """执行完整优化循环"""
        # 创建优化循环
        loop = OptimizationLoop(
            target_score_percentage=self.target_percentage,
            max_iterations=self.max_iterations
        )
        
        # 执行优化
        result = loop.run(
            drafts=context.drafts,
            criteria=context.scoring_criteria,
            score_result=context.score_result,
            context={
                "relevant_cases": context.relevant_cases,
                "reviews": context.reviews,
                "quote_price": context.metadata.get("quote_price"),
                "budget_limit": context.metadata.get("budget_limit"),
                "lowest_price": context.metadata.get("lowest_price")
            },
            on_iteration=self._on_iteration
        )
        
        # 更新上下文
        context.optimized_drafts = result.optimized_drafts
        context.metadata["optimization_result"] = {
            "original_score": result.original_score,
            "final_score": result.final_score,
            "improvement": result.improvement,
            "iterations": result.iterations
        }
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=result.optimized_drafts,
            message=result.message,
            metrics={
                "original_score": result.original_score,
                "final_score": result.final_score,
                "improvement": result.improvement,
                "iterations": result.iterations,
                "success": result.success
            }
        )
    
    def _action_fix_issues(self, context: AgentContext) -> AgentResult:
        """修复问题"""
        # 分析差距
        gaps = self.gap_analyzer.analyze(
            context.drafts,
            context.scoring_criteria,
            context.score_result
        )
        
        if not gaps:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.COMPLETED,
                message="无差距需要修复"
            )
        
        # 选择策略
        plan = self.strategy_selector.select_best(gaps)
        
        if not plan:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.COMPLETED,
                message="无可用优化策略"
            )
        
        # 执行重写
        optimized = self.rewrite_engine.rewrite(
            content=context.drafts[0].get("content", "") if context.drafts else "",
            strategy=plan.strategy,
            context={"gap": gaps[0], "criterion": gaps[0].metadata.get("criterion", {})}
        )
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output={"rewritten": optimized.rewritten},
            message=f"已执行 {plan.strategy.value} 优化"
        )
    
    def _action_enhance_draft(self, context: AgentContext) -> AgentResult:
        """增强草稿"""
        from .optimizer.strategy_selector import OptimizationStrategy
        
        optimized = []
        
        for draft in context.drafts:
            result = self.rewrite_engine.rewrite(
                content=draft.get("content", ""),
                strategy=OptimizationStrategy.ADD_TECH_DETAIL,
                context={"criterion": {"item": draft.get("title", "")}}
            )
            
            optimized.append({
                **draft,
                "content": result.rewritten,
                "enhanced": True
            })
        
        context.optimized_drafts = optimized
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=optimized,
            message=f"已增强 {len(optimized)} 个章节"
        )
    
    def _action_analyze_gaps(self, context: AgentContext) -> AgentResult:
        """仅分析差距（不执行优化）"""
        gaps = self.gap_analyzer.analyze(
            context.drafts,
            context.scoring_criteria,
            context.score_result,
            context.relevant_cases
        )
        
        summary = self.gap_analyzer.summarize(gaps)
        priority_gaps = self.gap_analyzer.get_priority_gaps(gaps, 5)
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output={
                "gaps": [
                    {
                        "item": g.criterion_item,
                        "type": g.gap_type.value,
                        "gap_score": g.gap_score,
                        "suggestion": g.suggestion
                    }
                    for g in priority_gaps
                ],
                "summary": summary
            },
            message=f"发现 {len(gaps)} 个差距，总分差 {summary['total_gap_score']:.1f}"
        )
    
    def _on_iteration(self, iteration: int, info: Dict):
        """迭代回调"""
        logger.info(f"[Optimizer] 迭代 {iteration}: 得分 {info['score']:.1f}, 改进 {info['improvement']:+.1f}")