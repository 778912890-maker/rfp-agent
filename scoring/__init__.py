# scoring/__init__.py
"""
评分模块

完整流程：
1. 数据结构化（表格解析）
2. 语义明确化（规则标准化）
3. 人工校验

功能：
- 定量评分
- 扣分风险检测
- 废标检测
- 形式合规检查
- 规则标准化（NLP + 规则映射 + LLM）
"""

from .models import (
    Severity,
    RuleType,
    DeductionRule,
    ScoringRule,
    ChecklistItem,
    DeductionRisk,
    ChecklistResult,
    CriterionScore,
    ScoringResult,
    ScoreReport,
    RuleConfig,
    CategoryWeight
)

from .rule_loader import RuleLoader
from .engine import ScoringEngine, ScoringContext
from .disqualification_detector import (
    DisqualificationDetector,
    DisqualificationReport,
    DisqualificationIssue,
    DisqualificationType,
    quick_disqualification_check
)
from .form_compliance import (
    FormComplianceChecker,
    FormComplianceReport,
    FormIssue,
    FormIssueType,
    quick_form_check,
    generate_bid_checklist
)
from .rule_normalizer import (
    RuleNormalizer,
    NormalizedCriterion,
    AmbiguityDetector,
    RuleMapper,
    LLMNormalizer,
    AmbiguityType,
    normalize_scoring_rules
)
from .integrated_normalizer import (
    IntegratedNormalizer,
    IntegratedResult,
    normalize_pdf_scoring_rules
)

__all__ = [
    # 模型
    'Severity',
    'RuleType',
    'DeductionRule',
    'ScoringRule',
    'ChecklistItem',
    'DeductionRisk',
    'ChecklistResult',
    'CriterionScore',
    'ScoringResult',
    'ScoreReport',
    'RuleConfig',
    'CategoryWeight',
    
    # 核心类
    'RuleLoader',
    'ScoringEngine',
    'ScoringContext',
    
    # 废标检测
    'DisqualificationDetector',
    'DisqualificationReport',
    'DisqualificationIssue',
    'DisqualificationType',
    'quick_disqualification_check',
    
    # 形式合规
    'FormComplianceChecker',
    'FormComplianceReport',
    'FormIssue',
    'FormIssueType',
    'quick_form_check',
    'generate_bid_checklist',
    
    # 规则标准化
    'RuleNormalizer',
    'NormalizedCriterion',
    'AmbiguityDetector',
    'RuleMapper',
    'LLMNormalizer',
    'AmbiguityType',
    'normalize_scoring_rules',
    
    # 整合流程
    'IntegratedNormalizer',
    'IntegratedResult',
    'normalize_pdf_scoring_rules'
]

__version__ = '1.0.0'