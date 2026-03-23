# scoring/models.py
"""
评分模块数据模型
"""

from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class Severity(str, Enum):
    """风险严重程度"""
    CRITICAL = "critical"  # 废标风险
    HIGH = "high"          # 必扣分项
    MEDIUM = "medium"      # 可能扣分
    LOW = "low"            # 风险提示


class RuleType(str, Enum):
    """评分规则类型"""
    CHECKLIST = "checklist"  # 清单式评分
    FORMULA = "formula"      # 公式计算
    LLM = "llm"              # LLM评估
    HYBRID = "hybrid"        # 混合模式


# ===================== 规则配置模型 =====================

class DeductionRule(BaseModel):
    """扣分规则"""
    id: str
    name: str
    severity: Severity
    patterns: List[str] = Field(default_factory=list)
    condition: Optional[str] = None
    deduction: Optional[float] = None  # None 表示废标
    action: str
    enabled: bool = True


class ChecklistItem(BaseModel):
    """清单项"""
    item: str
    weight: float = 1.0
    required: bool = False
    keywords: List[str] = Field(default_factory=list)


class ScoringRule(BaseModel):
    """评分规则"""
    id: str
    name: str
    type: RuleType
    max_score: Optional[float] = None
    criteria: List[ChecklistItem] = Field(default_factory=list)
    formula: Optional[str] = None
    fallback: str = "llm"
    enabled: bool = True


class CategoryWeight(BaseModel):
    """分类权重配置"""
    technical: float = 0.5
    commercial: float = 0.3
    qualification: float = 0.2
    
    def validate_total(self) -> bool:
        return abs(sum([self.technical, self.commercial, self.qualification]) - 1.0) < 0.01


class RuleConfig(BaseModel):
    """规则配置总集"""
    version: str = "1.0"
    category_weights: CategoryWeight = Field(default_factory=CategoryWeight)
    deduction_rules: List[DeductionRule] = Field(default_factory=list)
    scoring_rules: List[ScoringRule] = Field(default_factory=list)


# ===================== 评分结果模型 =====================

class DeductionRisk(BaseModel):
    """扣分风险"""
    rule_id: str
    name: str
    severity: Severity
    deduction: Optional[float]
    action: str
    matched_text: Optional[str] = None


class ChecklistResult(BaseModel):
    """清单项评分结果"""
    item: str
    matched: bool
    weight: float
    score_contribution: float
    evidence: Optional[str] = None


class CriterionScore(BaseModel):
    """单项评分结果"""
    criterion_id: str
    criterion_name: str
    rule_id: str
    rule_type: RuleType
    score: float
    max_score: float
    percentage: float
    confidence: str = "medium"  # high, medium, low
    details: List[ChecklistResult] = Field(default_factory=list)
    reasoning: Optional[str] = None
    risks: List[DeductionRisk] = Field(default_factory=list)


class ScoringResult(BaseModel):
    """总体评分结果"""
    total_score: float
    max_score: float
    percentage: float
    score_range: List[float] = Field(default_factory=list)  # [最低, 最高]
    confidence: str
    criteria_scores: List[CriterionScore] = Field(default_factory=list)
    deduction_risks: List[DeductionRisk] = Field(default_factory=list)
    priority_actions: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)


class ScoreReport(BaseModel):
    """评分报告"""
    project_name: Optional[str] = None
    generated_at: str
    result: ScoringResult
    summary: str
    action_items: List[str]
    priority_order: List[str]
    
    def to_markdown(self) -> str:
        """生成 Markdown 报告"""
        lines = [
            f"# 评分报告",
            f"",
            f"**项目**: {self.project_name or '未指定'}",
            f"**生成时间**: {self.generated_at}",
            f"",
            f"## 概览",
            f"",
            f"- **预估得分**: {self.result.total_score:.1f} / {self.result.max_score:.1f}",
            f"- **得分率**: {self.result.percentage:.1f}%",
            f"- **置信度**: {self.result.confidence}",
            f"- **得分区间**: {self.result.score_range[0]:.1f} ~ {self.result.score_range[1]:.1f}",
            f"",
            f"## 摘要",
            f"",
            self.summary,
            f"",
            f"## 优先行动项",
            f"",
        ]
        
        for i, action in enumerate(self.action_items, 1):
            lines.append(f"{i}. {action}")
        
        lines.extend([
            f"",
            f"## 详细评分",
            f"",
        ])
        
        for cs in self.result.criteria_scores:
            lines.extend([
                f"### {cs.criterion_name}",
                f"- 得分: {cs.score:.1f} / {cs.max_score:.1f}",
                f"- 规则类型: {cs.rule_type.value}",
                f"- 置信度: {cs.confidence}",
            ])
            if cs.reasoning:
                lines.append(f"- 评分依据: {cs.reasoning}")
            
            if cs.details:
                lines.append(f"")
                lines.append(f"| 检查项 | 匹配 | 权重 |")
                lines.append(f"|--------|------|------|")
                for d in cs.details:
                    lines.append(f"| {d.item} | {'✅' if d.matched else '❌'} | {d.weight:.1f} |")
        
        if self.result.deduction_risks:
            lines.extend([
                f"",
                f"## 扣分风险",
                f"",
            ])
            for risk in self.result.deduction_risks:
                deduction_str = f"{risk.deduction}分" if risk.deduction else "废标"
                lines.append(f"- **{risk.name}** [{risk.severity.value}]")
                lines.append(f"  - 扣分: {deduction_str}")
                lines.append(f"  - 建议: {risk.action}")
        
        return "\n".join(lines)