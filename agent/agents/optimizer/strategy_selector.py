# agent/agents/optimizer/strategy_selector.py
"""
策略选择器：决定用什么优化策略

优化方向：
1. 内容增强：增加案例、架构、技术细节
2. 结构优化：调整章节顺序、突出评分重点
3. 关键词优化：覆盖 RFP 关键术语
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from enum import Enum

from .gap_analyzer import Gap, GapType


class OptimizationDirection(str, Enum):
    """优化方向"""
    CONTENT_ENHANCE = "content"      # 内容增强
    STRUCTURE_OPTIMIZE = "structure"  # 结构优化
    KEYWORD_OPTIMIZE = "keyword"      # 关键词优化


class OptimizationStrategy(str, Enum):
    """优化策略"""
    # 内容增强策略
    ADD_CASE = "add_case"              # 添加案例
    ADD_ARCHITECTURE = "add_arch"      # 添加架构图描述
    ADD_TECH_DETAIL = "add_tech"       # 添加技术细节
    ADD_DATA = "add_data"              # 添加数据支撑
    ADD_QUOTE = "add_quote"            # 添加报价明细
    
    # 结构优化策略
    REORDER_SECTIONS = "reorder"       # 重排章节
    HIGHLIGHT_KEY = "highlight"        # 突出评分重点
    ADD_SUBHEADINGS = "subheadings"    # 添加小标题
    
    # 关键词优化策略
    INSERT_KEYWORDS = "insert_kw"      # 插入关键词
    REWRITE_TERMS = "rewrite_terms"    # 改用 RFP 术语
    
    # 综合策略
    FULL_REWRITE = "full_rewrite"      # 完全重写
    ITERATIVE_REFINE = "iterative"     # 迭代优化


@dataclass
class StrategyPlan:
    """策略计划"""
    strategy: OptimizationStrategy
    direction: OptimizationDirection
    target_gaps: List[Gap]
    priority: float
    description: str
    estimated_improvement: float  # 预计提升分数


class StrategySelector:
    """
    策略选择器
    
    根据差距类型选择最优优化策略
    """
    
    def __init__(self):
        # 差距类型 -> 推荐策略映射
        self.gap_strategy_map = {
            GapType.MISSING_CONTENT: [
                OptimizationStrategy.FULL_REWRITE,
                OptimizationStrategy.ADD_TECH_DETAIL
            ],
            GapType.INSUFFICIENT_DETAIL: [
                OptimizationStrategy.ADD_CASE,
                OptimizationStrategy.ADD_TECH_DETAIL,
                OptimizationStrategy.ADD_DATA
            ],
            GapType.WEAK_EVIDENCE: [
                OptimizationStrategy.ADD_CASE,
                OptimizationStrategy.ADD_DATA
            ],
            GapType.MISSING_KEYWORDS: [
                OptimizationStrategy.INSERT_KEYWORDS,
                OptimizationStrategy.REWRITE_TERMS
            ],
            GapType.POOR_STRUCTURE: [
                OptimizationStrategy.REORDER_SECTIONS,
                OptimizationStrategy.ADD_SUBHEADINGS
            ],
            GapType.LOW_RELEVANCE: [
                OptimizationStrategy.ITERATIVE_REFINE,
                OptimizationStrategy.FULL_REWRITE
            ]
        }
        
        # 策略效果预估（分数提升百分比）
        self.strategy_effectiveness = {
            OptimizationStrategy.ADD_CASE: 0.15,
            OptimizationStrategy.ADD_ARCHITECTURE: 0.10,
            OptimizationStrategy.ADD_TECH_DETAIL: 0.12,
            OptimizationStrategy.ADD_DATA: 0.08,
            OptimizationStrategy.ADD_QUOTE: 0.05,
            OptimizationStrategy.REORDER_SECTIONS: 0.05,
            OptimizationStrategy.HIGHLIGHT_KEY: 0.08,
            OptimizationStrategy.ADD_SUBHEADINGS: 0.03,
            OptimizationStrategy.INSERT_KEYWORDS: 0.06,
            OptimizationStrategy.REWRITE_TERMS: 0.04,
            OptimizationStrategy.FULL_REWRITE: 0.20,
            OptimizationStrategy.ITERATIVE_REFINE: 0.10,
        }
    
    def select(
        self,
        gaps: List[Gap],
        context: Dict = None
    ) -> List[StrategyPlan]:
        """
        选择优化策略
        
        Args:
            gaps: 差距列表
            context: 上下文信息
        
        Returns:
            策略计划列表（按优先级排序）
        """
        plans = []
        
        # 按差距类型分组
        gaps_by_type = {}
        for gap in gaps:
            gap_type = gap.gap_type
            if gap_type not in gaps_by_type:
                gaps_by_type[gap_type] = []
            gaps_by_type[gap_type].append(gap)
        
        # 为每种差距类型选择策略
        for gap_type, type_gaps in gaps_by_type.items():
            strategies = self.gap_strategy_map.get(gap_type, [])
            
            for strategy in strategies:
                direction = self._get_direction(strategy)
                effectiveness = self.strategy_effectiveness.get(strategy, 0.05)
                
                # 计算预计提升
                total_gap_score = sum(g.gap_score for g in type_gaps)
                estimated_improvement = total_gap_score * effectiveness
                
                # 计算优先级
                priority = self._calculate_priority(
                    strategy, 
                    type_gaps, 
                    estimated_improvement
                )
                
                plans.append(StrategyPlan(
                    strategy=strategy,
                    direction=direction,
                    target_gaps=type_gaps,
                    priority=priority,
                    description=self._describe_plan(strategy, type_gaps),
                    estimated_improvement=estimated_improvement
                ))
        
        # 去重并排序
        seen_strategies = set()
        unique_plans = []
        for plan in sorted(plans, key=lambda p: p.priority, reverse=True):
            if plan.strategy not in seen_strategies:
                seen_strategies.add(plan.strategy)
                unique_plans.append(plan)
        
        return unique_plans
    
    def select_best(self, gaps: List[Gap]) -> StrategyPlan:
        """选择最优策略"""
        plans = self.select(gaps)
        return plans[0] if plans else None
    
    def get_strategies_by_direction(
        self, 
        direction: OptimizationDirection
    ) -> List[OptimizationStrategy]:
        """获取指定方向的所有策略"""
        direction_map = {
            OptimizationDirection.CONTENT_ENHANCE: [
                OptimizationStrategy.ADD_CASE,
                OptimizationStrategy.ADD_ARCHITECTURE,
                OptimizationStrategy.ADD_TECH_DETAIL,
                OptimizationStrategy.ADD_DATA,
                OptimizationStrategy.ADD_QUOTE
            ],
            OptimizationDirection.STRUCTURE_OPTIMIZE: [
                OptimizationStrategy.REORDER_SECTIONS,
                OptimizationStrategy.HIGHLIGHT_KEY,
                OptimizationStrategy.ADD_SUBHEADINGS
            ],
            OptimizationDirection.KEYWORD_OPTIMIZE: [
                OptimizationStrategy.INSERT_KEYWORDS,
                OptimizationStrategy.REWRITE_TERMS
            ]
        }
        return direction_map.get(direction, [])
    
    def _get_direction(self, strategy: OptimizationStrategy) -> OptimizationDirection:
        """获取策略对应的优化方向"""
        content_strategies = {
            OptimizationStrategy.ADD_CASE,
            OptimizationStrategy.ADD_ARCHITECTURE,
            OptimizationStrategy.ADD_TECH_DETAIL,
            OptimizationStrategy.ADD_DATA,
            OptimizationStrategy.ADD_QUOTE
        }
        
        structure_strategies = {
            OptimizationStrategy.REORDER_SECTIONS,
            OptimizationStrategy.HIGHLIGHT_KEY,
            OptimizationStrategy.ADD_SUBHEADINGS
        }
        
        if strategy in content_strategies:
            return OptimizationDirection.CONTENT_ENHANCE
        elif strategy in structure_strategies:
            return OptimizationDirection.STRUCTURE_OPTIMIZE
        else:
            return OptimizationDirection.KEYWORD_OPTIMIZE
    
    def _calculate_priority(
        self,
        strategy: OptimizationStrategy,
        gaps: List[Gap],
        estimated_improvement: float
    ) -> float:
        """计算策略优先级"""
        # 基础分：预计提升
        base_score = estimated_improvement
        
        # 加分：策略效果
        effectiveness = self.strategy_effectiveness.get(strategy, 0.05)
        effectiveness_score = effectiveness * 50
        
        # 加分：影响范围
        gap_count = len(gaps)
        range_score = min(gap_count * 5, 20)
        
        return base_score + effectiveness_score + range_score
    
    def _describe_plan(self, strategy: OptimizationStrategy, gaps: List[Gap]) -> str:
        """描述策略计划"""
        gap_items = [g.criterion_item for g in gaps[:3]]
        gap_str = "、".join(gap_items) if gap_items else "多个评分项"
        
        descriptions = {
            OptimizationStrategy.ADD_CASE: f"为「{gap_str}」添加成功案例支撑",
            OptimizationStrategy.ADD_ARCHITECTURE: f"为「{gap_str}」补充技术架构说明",
            OptimizationStrategy.ADD_TECH_DETAIL: f"为「{gap_str}」增加技术细节",
            OptimizationStrategy.ADD_DATA: f"为「{gap_str}」添加数据支撑",
            OptimizationStrategy.ADD_QUOTE: "补充报价明细表",
            OptimizationStrategy.REORDER_SECTIONS: "调整章节顺序，突出评分重点",
            OptimizationStrategy.HIGHLIGHT_KEY: "标注评分关键点",
            OptimizationStrategy.ADD_SUBHEADINGS: "增加小标题，改善结构",
            OptimizationStrategy.INSERT_KEYWORDS: "插入 RFP 关键术语",
            OptimizationStrategy.REWRITE_TERMS: "改用 RFP 标准术语",
            OptimizationStrategy.FULL_REWRITE: f"完全重写「{gap_str}」",
            OptimizationStrategy.ITERATIVE_REFINE: "迭代优化内容"
        }
        
        return descriptions.get(strategy, f"执行 {strategy.value} 优化")