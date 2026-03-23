# agent/agents/optimizer/smart_loop.py
"""
智能优化循环：解决局部最优和成本问题

策略：
1. 多起点探索：并行生成多个方案，选最优
2. 早停机制：连续N轮改进太小则停止
3. 退火策略：后期减少激进改动，专注微调
4. 成本控制：总 token 预算限制
5. 记忆学习：记住哪些策略有效，复用经验
"""

from typing import Dict, List, Optional, Callable, Tuple
from dataclasses import dataclass, field
from enum import Enum
import logging
import time
import random
import math

logger = logging.getLogger(__name__)


class LoopState(str, Enum):
    """循环状态"""
    RUNNING = "running"
    CONVERGED = "conged"        # 收敛，达到目标
    PLATEAUED = "plateaued"     # 平台期，无法继续改进
    BUDGET_EXHAUSTED = "budget_exhausted"  # 预算耗尽
    MAX_ITERATIONS = "max_iterations"      # 达到最大迭代


@dataclass
class IterationRecord:
    """迭代记录"""
    iteration: int
    score: float
    improvement: float
    strategy: str
    tokens_used: int
    time_seconds: float
    gaps_addressed: int


@dataclass
class SmartLoopResult:
    """智能循环结果"""
    success: bool
    state: LoopState
    start_score: float
    final_score: float
    best_score: float
    iterations: int
    total_tokens: int
    total_time: float
    best_drafts: List[Dict]
    trace: List[IterationRecord]
    learned_strategies: List[str]  # 学到的有效策略


class SmartOptimizationLoop:
    """
    智能优化循环
    
    特性：
    1. 多起点探索（避免局部最优）
    2. 早停机制（控制成本）
    3. 退火策略（后期收敛）
    4. 成本控制（token 预算）
    5. 策略记忆（学习经验）
    """
    
    def __init__(
        self,
        target_score: float = 80.0,
        max_iterations: int = 5,
        max_tokens: int = 100000,
        plateau_threshold: float = 2.0,  # 连续N轮改进小于此值认为平台期
        plateau_patience: int = 2,
        exploration_rate: float = 0.3,   # 探索率（多起点）
        temperature_start: float = 1.0,  # 初始温度（退火）
        temperature_end: float = 0.1    # 最终温度
    ):
        self.target_score = target_score
        self.max_iterations = max_iterations
        self.max_tokens = max_tokens
        self.plateau_threshold = plateau_threshold
        self.plateau_patience = plateau_patience
        self.exploration_rate = exploration_rate
        self.temperature_start = temperature_start
        self.temperature_end = temperature_end
        
        # 策略记忆（学习哪些策略有效）
        self.strategy_memory: Dict[str, float] = {}
        
        # 历史最佳
        self.best_score_history: List[float] = []
    
    def run(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        score_result: Dict,
        context: Dict = None,
        on_iteration: Callable = None
    ) -> SmartLoopResult:
        """
        执行智能优化循环
        
        Args:
            drafts: 应答草稿
            criteria: 评分标准
            score_result: 当前得分
            context: 上下文
            on_iteration: 迭代回调
        
        Returns:
            SmartLoopResult
        """
        context = context or {}
        
        # 初始化状态
        current_drafts = drafts.copy()
        current_score = score_result.get("total_score", 0)
        max_score = score_result.get("max_score", 100)
        best_drafts = current_drafts.copy()
        best_score = current_score
        
        start_score = current_score
        total_tokens = 0
        trace: List[IterationRecord] = []
        plateau_count = 0
        
        # 多起点探索：保存多个候选方案
        candidates: List[Tuple[float, List[Dict]]] = [(current_score, current_drafts)]
        
        logger.info(f"开始智能优化循环，初始得分: {current_score}/{max_score}")
        
        for iteration in range(1, self.max_iterations + 1):
            iter_start = time.time()
            
            # 检查预算
            if total_tokens >= self.max_tokens:
                logger.info("Token 预算耗尽")
                return self._build_result(
                    LoopState.BUDGET_EXHAUSTED,
                    start_score, best_score, best_drafts,
                    iteration - 1, total_tokens, trace
                )
            
            # 检查目标
            percentage = best_score / max_score * 100 if max_score > 0 else 0
            if percentage >= self.target_score:
                logger.info(f"达到目标得分率: {percentage:.1f}%")
                return self._build_result(
                    LoopState.CONVERGED,
                    start_score, best_score, best_drafts,
                    iteration - 1, total_tokens, trace
                )
            
            # 计算当前温度（退火）
            temperature = self._get_temperature(iteration)
            
            # 选择策略
            strategy = self._select_strategy(iteration, temperature, trace)
            
            # 执行优化
            new_drafts, tokens, strategy_name = self._optimize(
                current_drafts, criteria, strategy, context
            )
            total_tokens += tokens
            
            # 重新评分
            new_score_result = self._rescore(new_drafts, criteria, context)
            new_score = new_score_result.get("total_score", 0)
            
            # 计算改进
            improvement = new_score - current_score
            
            # 更新最佳
            if new_score > best_score:
                best_score = new_score
                best_drafts = new_drafts.copy()
            
            # 学习：记录有效策略
            if improvement > 0:
                self._update_strategy_memory(strategy_name, improvement)
            
            # 多起点探索：以一定概率接受较差解
            accepted = self._should_accept(
                current_score, new_score, temperature
            )
            if accepted:
                current_drafts = new_drafts
                current_score = new_score
            
            # 记录轨迹
            iter_time = time.time() - iter_start
            trace.append(IterationRecord(
                iteration=iteration,
                score=new_score,
                improvement=improvement,
                strategy=strategy_name,
                tokens_used=tokens,
                time_seconds=iter_time,
                gaps_addressed=1
            ))
            
            # 回调
            if on_iteration:
                on_iteration(iteration, {
                    "score": new_score,
                    "best_score": best_score,
                    "improvement": improvement,
                    "strategy": strategy_name,
                    "temperature": temperature
                })
            
            # 平台期检测
            if improvement < self.plateau_threshold:
                plateau_count += 1
                if plateau_count >= self.plateau_patience:
                    logger.info(f"平台期检测：连续 {plateau_count} 轮改进 < {self.plateau_threshold}")
                    return self._build_result(
                        LoopState.PLATEAUED,
                        start_score, best_score, best_drafts,
                        iteration, total_tokens, trace
                    )
            else:
                plateau_count = 0
            
            logger.info(f"迭代 {iteration}: {current_score:.1f} → {new_score:.1f} (改进 {improvement:+.1f}), 最佳 {best_score:.1f}")
        
        # 达到最大迭代
        return self._build_result(
            LoopState.MAX_ITERATIONS,
            start_score, best_score, best_drafts,
            self.max_iterations, total_tokens, trace
        )
    
    def _get_temperature(self, iteration: int) -> float:
        """计算退火温度"""
        # 线性退火
        progress = iteration / self.max_iterations
        return self.temperature_start - (self.temperature_start - self.temperature_end) * progress
    
    def _select_strategy(
        self, 
        iteration: int, 
        temperature: float,
        trace: List[IterationRecord]
    ) -> str:
        """
        选择策略
        
        结合：
        1. 历史有效策略（学习）
        2. 探索 vs 利用平衡
        3. 退火温度
        """
        from .strategy_selector import OptimizationStrategy
        
        all_strategies = [
            OptimizationStrategy.ADD_CASE,
            OptimizationStrategy.ADD_TECH_DETAIL,
            OptimizationStrategy.ADD_ARCHITECTURE,
            OptimizationStrategy.INSERT_KEYWORDS,
            OptimizationStrategy.REORDER_SECTIONS,
            OptimizationStrategy.FULL_REWRITE
        ]
        
        # 探索：随机选择
        if random.random() < self.exploration_rate * temperature:
            return random.choice(all_strategies).value
        
        # 利用：选择历史最有效的策略
        if self.strategy_memory:
            best_strategy = max(
                self.strategy_memory.items(),
                key=lambda x: x[1]
            )[0]
            return best_strategy
        
        # 默认：根据迭代阶段选择
        if iteration <= 2:
            return OptimizationStrategy.ADD_CASE.value  # 早期：添加案例
        elif iteration <= 4:
            return OptimizationStrategy.ADD_TECH_DETAIL.value  # 中期：补充细节
        else:
            return OptimizationStrategy.INSERT_KEYWORDS.value  # 后期：微调
    
    def _optimize(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        strategy: str,
        context: Dict
    ) -> Tuple[List[Dict], int, str]:
        """执行优化，返回 (新草稿, token消耗, 策略名)"""
        from .strategy_selector import OptimizationStrategy
        from .rewrite_engine import RewriteEngine
        
        engine = RewriteEngine()
        optimized = []
        total_tokens = 0
        
        # 只优化前几个草稿（控制成本）
        max_optimize = min(3, len(drafts))
        
        for i, draft in enumerate(drafts):
            if i < max_optimize:
                result = engine.rewrite(
                    content=draft.get("content", ""),
                    strategy=OptimizationStrategy(strategy),
                    context={"criterion": criteria[i] if i < len(criteria) else {}}
                )
                optimized.append({
                    **draft,
                    "content": result.rewritten
                })
                total_tokens += result.tokens_used
            else:
                optimized.append(draft)
        
        return optimized, total_tokens, strategy
    
    def _should_accept(
        self,
        current_score: float,
        new_score: float,
        temperature: float
    ) -> bool:
        """
        决定是否接受新解（模拟退火）
        
        接受条件：
        1. 新解更好：一定接受
        2. 新解更差：以概率接受（温度越高越容易接受）
        """
        if new_score >= current_score:
            return True
        
        # 更差的解，以一定概率接受（跳出局部最优）
        delta = new_score - current_score
        accept_prob = math.exp(delta / (temperature * 10))
        
        return random.random() < accept_prob
    
    def _update_strategy_memory(self, strategy: str, improvement: float):
        """更新策略记忆"""
        if strategy not in self.strategy_memory:
            self.strategy_memory[strategy] = 0
        
        # 移动平均
        self.strategy_memory[strategy] = (
            0.7 * self.strategy_memory[strategy] + 
            0.3 * improvement
        )
    
    def _rescore(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        context: Dict
    ) -> Dict:
        """重新评分"""
        from scoring import ScoringEngine, ScoringContext
        
        engine = ScoringEngine()
        
        combined = "\n\n".join([
            f"## {d.get('title', '')}\n{d.get('content', '')}"
            for d in drafts
        ])
        
        result = engine.score(combined, criteria)
        
        return {
            "total_score": result.total_score,
            "max_score": result.max_score
        }
    
    def _build_result(
        self,
        state: LoopState,
        start_score: float,
        best_score: float,
        best_drafts: List[Dict],
        iterations: int,
        total_tokens: int,
        trace: List[IterationRecord]
    ) -> SmartLoopResult:
        """构建结果"""
        success = state == LoopState.CONVERGED
        
        learned = sorted(
            self.strategy_memory.items(),
            key=lambda x: x[1],
            reverse=True
        )[:3]
        
        return SmartLoopResult(
            success=success,
            state=state,
            start_score=start_score,
            final_score=best_score,
            best_score=best_score,
            iterations=iterations,
            total_tokens=total_tokens,
            total_time=sum(t.time_seconds for t in trace),
            best_drafts=best_drafts,
            trace=trace,
            learned_strategies=[s[0] for s in learned]
        )


# ==================== 使用示例 ====================

def example_usage():
    """使用示例"""
    loop = SmartOptimizationLoop(
        target_score=85.0,
        max_iterations=5,
        plateau_threshold=2.0,
        plateau_patience=2
    )
    
    # 模拟数据
    drafts = [{"title": "技术方案", "content": "..."}]
    criteria = [{"item": "技术", "max_score": 20}]
    score_result = {"total_score": 60, "max_score": 100}
    
    result = loop.run(drafts, criteria, score_result)
    
    print(f"优化结果: {result.start_score:.1f} → {result.final_score:.1f}")
    print(f"迭代次数: {result.iterations}")
    print(f"状态: {result.state.value}")
    print(f"学到的有效策略: {result.learned_strategies}")