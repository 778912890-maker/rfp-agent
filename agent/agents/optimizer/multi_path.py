# agent/agents/optimizer/multi_path.py
"""
多路径探索：并行运行多条优化路径

策略：
1. 路径A：内容增强（加案例、技术细节）
2. 路径B：结构优化（调顺序、突出重点）
3. 路径C：关键词优化（覆盖术语）

选择得分最高的路径作为最终结果
"""

import concurrent.futures
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
import logging
import time

logger = logging.getLogger(__name__)


@dataclass
class PathResult:
    """路径结果"""
    path_name: str
    strategy: str
    final_score: float
    improvement: float
    drafts: List[Dict]
    iterations: int
    time_seconds: float


@dataclass
class MultiPathResult:
    """多路径探索结果"""
    best_path: str
    best_score: float
    start_score: float
    all_paths: List[PathResult]
    best_drafts: List[Dict]


class MultiPathExplorer:
    """
    多路径探索器
    
    并行运行多条优化路径，选择最优结果
    """
    
    # 预定义路径
    PATHS = {
        "content": {
            "name": "内容增强",
            "strategies": ["add_case", "add_tech_detail", "add_data"],
            "description": "增加案例、技术细节、数据支撑"
        },
        "structure": {
            "name": "结构优化",
            "strategies": ["reorder_sections", "highlight_key", "add_subheadings"],
            "description": "调整章节顺序、突出评分重点"
        },
        "keyword": {
            "name": "关键词优化",
            "strategies": ["insert_keywords", "rewrite_terms"],
            "description": "覆盖 RFP 关键术语"
        }
    }
    
    def __init__(
        self,
        max_workers: int = 3,
        max_iterations_per_path: int = 2,
        convergence_threshold: float = 3.0
    ):
        self.max_workers = max_workers
        self.max_iterations = max_iterations_per_path
        self.convergence_threshold = convergence_threshold
    
    def explore(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        score_result: Dict,
        context: Dict = None,
        paths: List[str] = None
    ) -> MultiPathResult:
        """
        执行多路径探索
        
        Args:
            drafts: 应答草稿
            criteria: 评分标准
            score_result: 当前得分
            context: 上下文
            paths: 要探索的路径列表，默认全部
        
        Returns:
            MultiPathResult: 探索结果
        """
        paths = paths or list(self.PATHS.keys())
        start_score = score_result.get("total_score", 0)
        
        logger.info(f"开始多路径探索，路径: {paths}")
        
        results: List[PathResult] = []
        
        # 并行执行各路径
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {}
            
            for path_key in paths:
                if path_key not in self.PATHS:
                    continue
                
                future = executor.submit(
                    self._run_path,
                    path_key,
                    drafts.copy(),
                    criteria,
                    score_result,
                    context
                )
                futures[future] = path_key
            
            for future in concurrent.futures.as_completed(futures):
                path_key = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    logger.info(
                        f"路径 [{result.path_name}] 完成: "
                        f"{result.improvement:+.1f}分, 耗时 {result.time_seconds:.1f}s"
                    )
                except Exception as e:
                    logger.error(f"路径 [{path_key}] 失败: {e}")
        
        # 选择最优路径
        if not results:
            return MultiPathResult(
                best_path="none",
                best_score=start_score,
                start_score=start_score,
                all_paths=[],
                best_drafts=drafts
            )
        
        best = max(results, key=lambda r: r.final_score)
        
        return MultiPathResult(
            best_path=best.path_name,
            best_score=best.final_score,
            start_score=start_score,
            all_paths=results,
            best_drafts=best.drafts
        )
    
    def _run_path(
        self,
        path_key: str,
        drafts: List[Dict],
        criteria: List[Dict],
        score_result: Dict,
        context: Dict
    ) -> PathResult:
        """运行单条路径"""
        from .strategy_selector import OptimizationStrategy
        from .rewrite_engine import RewriteEngine
        
        path_config = self.PATHS[path_key]
        path_name = path_config["name"]
        strategies = path_config["strategies"]
        
        start_time = time.time()
        current_drafts = drafts
        current_score = score_result.get("total_score", 0)
        max_score = score_result.get("max_score", 100)
        
        engine = RewriteEngine()
        iterations = 0
        
        for strategy_name in strategies:
            iterations += 1
            if iterations > self.max_iterations:
                break
            
            # 执行策略
            try:
                strategy = OptimizationStrategy(strategy_name)
            except ValueError:
                continue
            
            # 应用到所有草稿
            optimized = []
            for draft in current_drafts:
                result = engine.rewrite(
                    content=draft.get("content", ""),
                    strategy=strategy,
                    context=context or {}
                )
                optimized.append({**draft, "content": result.rewritten})
            
            # 评分
            new_score = self._rescore(optimized, criteria)
            improvement = new_score - current_score
            
            # 检查收敛
            if improvement < self.convergence_threshold:
                logger.info(f"路径 [{path_name}] 收敛于迭代 {iterations}")
                break
            
            current_drafts = optimized
            current_score = new_score
        
        return PathResult(
            path_name=path_name,
            strategy=strategies[0] if strategies else "unknown",
            final_score=current_score,
            improvement=current_score - score_result.get("total_score", 0),
            drafts=current_drafts,
            iterations=iterations,
            time_seconds=time.time() - start_time
        )
    
    def _rescore(self, drafts: List[Dict], criteria: List[Dict]) -> float:
        """重新评分"""
        from scoring import ScoringEngine
        engine = ScoringEngine()
        
        combined = "\n\n".join([d.get("content", "") for d in drafts])
        result = engine.score(combined, criteria)
        return result.total_score
    
    def get_path_description(self, path_key: str) -> str:
        """获取路径描述"""
        if path_key in self.PATHS:
            return self.PATHS[path_key]["description"]
        return ""


# ==================== 快速优化（推荐）====================

def quick_optimize(
    drafts: List[Dict],
    criteria: List[Dict],
    score_result: Dict,
    max_iterations: int = 3,
    convergence_threshold: float = 3.0
) -> Dict:
    """
    快速优化（整合牢大的建议）
    
    特性：
    1. 最大迭代 3 次
    2. 快速收敛：单次 < 3 分停止
    3. 多路径探索
    4. 选择最优
    
    Returns:
        优化结果
    """
    from .gap_analyzer import GapAnalyzer
    from .strategy_selector import StrategySelector
    from .rewrite_engine import RewriteEngine
    
    gap_analyzer = GapAnalyzer()
    strategy_selector = StrategySelector()
    engine = RewriteEngine()
    
    current_drafts = drafts.copy()
    current_score = score_result.get("total_score", 0)
    start_score = current_score
    
    trace = []
    
    for iteration in range(1, max_iterations + 1):
        # 分析差距
        gaps = gap_analyzer.analyze(
            current_drafts, criteria,
            {"total_score": current_score, "max_score": score_result.get("max_score", 100)}
        )
        
        if not gaps:
            break
        
        # 选择策略
        plan = strategy_selector.select_best(gaps)
        if not plan:
            break
        
        # 执行
        optimized = []
        for draft in current_drafts:
            result = engine.rewrite(
                content=draft.get("content", ""),
                strategy=plan.strategy,
                context={}
            )
            optimized.append({**draft, "content": result.rewritten})
        
        # 评分
        new_score = engine._rescore(optimized, criteria) if hasattr(engine, '_rescore') else current_score
        from scoring import ScoringEngine
        se = ScoringEngine()
        combined = "\n\n".join([d.get("content", "") for d in optimized])
        sr = se.score(combined, criteria)
        new_score = sr.total_score
        
        improvement = new_score - current_score
        
        trace.append({
            "iteration": iteration,
            "strategy": plan.strategy.value,
            "score_before": current_score,
            "score_after": new_score,
            "improvement": improvement
        })
        
        # 快速收敛检测
        if improvement < convergence_threshold:
            logger.info(f"快速收敛: 提升 {improvement:.1f} < {convergence_threshold}")
            break
        
        current_drafts = optimized
        current_score = new_score
    
    return {
        "success": True,
        "start_score": start_score,
        "final_score": current_score,
        "improvement": current_score - start_score,
        "iterations": len(trace),
        "optimized_drafts": current_drafts,
        "trace": trace
    }