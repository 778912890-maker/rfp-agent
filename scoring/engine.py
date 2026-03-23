# scoring/engine.py
"""
评分引擎 - 配置驱动的评分核心

功能:
- 预测得分
- 检测扣分风险
- 支持多种评分模式（checklist/formula/llm）
"""

import re
import json
import logging
import os
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

from .models import (
    ScoringResult,
    CriterionScore,
    ChecklistResult,
    DeductionRisk,
    DeductionRule,
    ScoringRule,
    RuleType,
    Severity,
    ScoreReport
)
from .rule_loader import RuleLoader

logger = logging.getLogger(__name__)


@dataclass
class ScoringContext:
    """评分上下文"""
    quote_price: Optional[float] = None       # 我方报价
    budget_limit: Optional[float] = None      # 预算上限
    lowest_price: Optional[float] = None      # 最低报价（竞争对手）
    project_name: Optional[str] = None
    additional_info: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.additional_info is None:
            self.additional_info = {}


class ScoringEngine:
    """评分引擎"""
    
    def __init__(
        self, 
        config_path: Optional[str] = None,
        llm_api_key: Optional[str] = None,
        llm_base_url: str = "https://api.deepseek.com"
    ):
        """
        初始化评分引擎
        
        Args:
            config_path: 规则配置文件路径
            llm_api_key: LLM API Key（用于 llm 类型评分）
            llm_base_url: LLM API 地址
        """
        self.loader = RuleLoader(config_path)
        self.llm_api_key = llm_api_key or os.getenv("LLM_API_KEY", "")
        self.llm_base_url = llm_base_url
        
        # 默认评分 Prompt
        self.llm_scoring_prompt = """# 任务
根据以下评分标准，对投标应答内容进行评分。

# 评分标准
- 评分项: {criterion_name}
- 满分: {max_score} 分
- 评分依据: {description}

# 应答内容
{content}

# 评分要求
1. 分析应答内容是否满足评分标准的要求
2. 给出具体得分（0-{max_score}分）
3. 说明得分理由
4. 指出可以改进的地方

# 输出格式（严格JSON）
{{
    "score": <得分数字>,
    "reasoning": "<得分理由>",
    "improvements": ["<改进建议1>", "<改进建议2>"],
    "confidence": "high/medium/low"
}}"""
    
    @property
    def rules(self):
        """获取规则配置"""
        return self.loader.config
    
    # ==================== 主入口 ====================
    
    def score(
        self,
        response_content: str,
        criteria: List[Dict],
        context: Optional[ScoringContext] = None
    ) -> ScoringResult:
        """
        评分主入口
        
        Args:
            response_content: 应答内容
            criteria: 评分标准列表 [{"item": "xxx", "max_score": 20, "description": "..."}]
            context: 评分上下文
        
        Returns:
            ScoringResult: 评分结果
        """
        context = context or ScoringContext()
        
        # 1. 检测扣分风险
        deduction_risks = self.detect_deductions(response_content, context)
        
        # 2. 逐项评分
        criteria_scores = []
        for criterion in criteria:
            score_result = self._score_criterion(criterion, response_content, context)
            criteria_scores.append(score_result)
        
        # 3. 汇总
        total_score = sum(cs.score for cs in criteria_scores)
        max_score = sum(cs.max_score for cs in criteria_scores)
        percentage = round(total_score / max_score * 100, 1) if max_score > 0 else 0
        
        # 4. 计算得分区间
        score_range = self._calculate_score_range(criteria_scores, deduction_risks)
        
        # 5. 确定置信度
        confidence = self._determine_confidence(criteria_scores)
        
        # 6. 生成优先行动项
        priority_actions = self._generate_priority_actions(criteria_scores, deduction_risks)
        
        return ScoringResult(
            total_score=round(total_score, 1),
            max_score=max_score,
            percentage=percentage,
            score_range=score_range,
            confidence=confidence,
            criteria_scores=criteria_scores,
            deduction_risks=deduction_risks,
            priority_actions=priority_actions,
            assumptions=["假设评分标准已正确解析", "假设竞争对手报价相近"]
        )
    
    def detect_deductions(
        self, 
        content: str, 
        context: Optional[ScoringContext] = None
    ) -> List[DeductionRisk]:
        """
        检测扣分风险
        
        Args:
            content: 应答内容
            context: 评分上下文
        
        Returns:
            风险列表
        """
        risks = []
        context = context or ScoringContext()
        
        for rule in self.loader.deduction_rules:
            risk = self._check_deduction_rule(rule, content, context)
            if risk:
                risks.append(risk)
        
        # 按严重程度排序
        severity_order = {Severity.CRITICAL: 0, Severity.HIGH: 1, Severity.MEDIUM: 2, Severity.LOW: 3}
        risks.sort(key=lambda r: severity_order.get(r.severity, 4))
        
        return risks
    
    # ==================== 单项评分 ====================
    
    def _score_criterion(
        self, 
        criterion: Dict, 
        content: str,
        context: ScoringContext
    ) -> CriterionScore:
        """对单项标准评分"""
        criterion_name = criterion.get('item', '未命名')
        max_score = criterion.get('max_score', 10)
        description = criterion.get('description', '')
        
        # 匹配评分规则
        rule = self._match_scoring_rule(criterion)
        
        # 根据规则类型评分
        if rule and rule.type == RuleType.CHECKLIST:
            score, details, confidence = self._score_checklist(rule, content, max_score)
        elif rule and rule.type == RuleType.FORMULA:
            score, details, confidence = self._score_formula(rule, context, max_score)
        else:
            # 默认使用 LLM
            score, details, confidence = self._score_llm(criterion, content)
        
        percentage = round(score / max_score * 100, 1) if max_score > 0 else 0
        
        return CriterionScore(
            criterion_id=criterion.get('id', criterion_name),
            criterion_name=criterion_name,
            rule_id=rule.id if rule else "default",
            rule_type=rule.type if rule else RuleType.LLM,
            score=round(score, 1),
            max_score=max_score,
            percentage=percentage,
            confidence=confidence,
            details=details,
            reasoning=description
        )
    
    def _match_scoring_rule(self, criterion: Dict) -> Optional[ScoringRule]:
        """匹配评分规则"""
        criterion_name = criterion.get('item', '').lower()
        criterion_id = criterion.get('id', '').lower()
        
        for rule in self.loader.scoring_rules:
            if rule.id.lower() in criterion_id or rule.id.lower() in criterion_name:
                return rule
            if rule.name.lower() in criterion_name:
                return rule
        
        return None
    
    def _score_checklist(
        self, 
        rule: ScoringRule, 
        content: str,
        max_score: float
    ) -> tuple:
        """清单式评分"""
        details = []
        matched_weight = 0
        total_weight = 0
        
        for item in rule.criteria:
            total_weight += item.weight
            
            # 检查关键词匹配
            matched = False
            evidence = None
            for keyword in item.keywords:
                if keyword in content:
                    matched = True
                    evidence = keyword
                    break
            
            # 如果没有关键词但有内容，简单检查
            if not matched and not item.keywords:
                matched = len(content) > 100  # 简单判断有内容
            
            if matched:
                matched_weight += item.weight
            
            details.append(ChecklistResult(
                item=item.item,
                matched=matched,
                weight=item.weight,
                score_contribution=item.weight if matched else 0,
                evidence=evidence
            ))
        
        # 计算得分
        if total_weight > 0:
            score = (matched_weight / total_weight) * max_score
        else:
            score = 0
        
        # 确定置信度
        confidence = "high" if matched_weight == total_weight else "medium"
        
        return score, details, confidence
    
    def _score_formula(
        self, 
        rule: ScoringRule, 
        context: ScoringContext,
        max_score: float
    ) -> tuple:
        """公式评分"""
        formula = rule.formula
        
        if not formula:
            return 0, [], "low"
        
        try:
            # 替换变量
            variables = {
                "报价": context.quote_price or 0,
                "最低价": context.lowest_price or context.quote_price or 0,
                "满分": max_score
            }
            
            for var, value in variables.items():
                formula = formula.replace(var, str(value))
            
            # 安全计算（允许数字、基本运算和常用函数）
            allowed_chars = set("0123456789.+-*/()abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ, ")
            if all(c in allowed_chars for c in formula):
                # 安全的数学函数
                safe_dict = {"max": max, "min": min, "abs": abs}
                score = eval(formula, {"__builtins__": {}}, safe_dict)
                score = max(0, min(score, max_score))  # 限制范围
                return score, [], "high"
            else:
                logger.warning(f"公式包含非法字符: {formula}")
                return 0, [], "low"
                
        except Exception as e:
            logger.warning(f"公式计算失败: {e}")
            return 0, [], "low"
    
    def _score_llm(
        self, 
        criterion: Dict, 
        content: str
    ) -> tuple:
        """LLM评分"""
        if not self.llm_api_key:
            logger.warning("未配置 LLM API Key，无法进行智能评分")
            # 回退到简单估算
            return self._score_simple(criterion, content)
        
        try:
            import requests
            
            prompt = self.llm_scoring_prompt.format(
                criterion_name=criterion.get('item', ''),
                max_score=criterion.get('max_score', 10),
                description=criterion.get('description', '无'),
                content=content[:3000]  # 限制长度
            )
            
            headers = {
                "Authorization": f"Bearer {self.llm_api_key}",
                "Content-Type": "application/json"
            }
            
            data = {
                "model": "deepseek-chat",
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.3,
                "max_tokens": 500
            }
            
            response = requests.post(
                f"{self.llm_base_url}/v1/chat/completions",
                headers=headers,
                json=data,
                timeout=30
            )
            response.raise_for_status()
            
            result = response.json()
            content = result["choices"][0]["message"]["content"]
            
            # 解析 JSON
            # 尝试提取 JSON
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                parsed = json.loads(json_match.group())
                return (
                    float(parsed.get('score', 0)),
                    [],
                    parsed.get('confidence', 'medium')
                )
            
        except Exception as e:
            logger.warning(f"LLM评分失败: {e}")
        
        # 回退到简单估算
        return self._score_simple(criterion, content)
    
    def _score_simple(self, criterion: Dict, content: str) -> tuple:
        """简单评分（回退方案）"""
        max_score = criterion.get('max_score', 10)
        
        # 简单规则：有内容就得一半分
        if len(content) > 500:
            return max_score * 0.6, [], "low"
        elif len(content) > 200:
            return max_score * 0.4, [], "low"
        else:
            return max_score * 0.2, [], "low"
    
    # ==================== 扣分检测 ====================
    
    def _check_deduction_rule(
        self, 
        rule: DeductionRule, 
        content: str,
        context: ScoringContext
    ) -> Optional[DeductionRisk]:
        """检查单个扣分规则"""
        matched_text = None
        
        # 模式匹配
        for pattern in rule.patterns:
            match = re.search(pattern, content)
            if match:
                matched_text = match.group()
                break
        
        # 条件检查
        if rule.condition and not matched_text:
            matched_text = self._check_condition(rule.condition, context)
        
        if matched_text:
            return DeductionRisk(
                rule_id=rule.id,
                name=rule.name,
                severity=rule.severity,
                deduction=rule.deduction,
                action=rule.action,
                matched_text=matched_text
            )
        
        return None
    
    def _check_condition(self, condition: str, context: ScoringContext) -> Optional[str]:
        """检查条件表达式"""
        # 简单的条件判断
        if "报价 > 预算" in condition and context.quote_price and context.budget_limit:
            if context.quote_price > context.budget_limit:
                return f"报价 {context.quote_price} 超过预算 {context.budget_limit}"
        
        if "报价 > 最低价" in condition and context.quote_price and context.lowest_price:
            if context.quote_price > context.lowest_price:
                return f"报价 {context.quote_price} 高于最低价 {context.lowest_price}"
        
        return None
    
    # ==================== 辅助方法 ====================
    
    def _calculate_score_range(
        self, 
        criteria_scores: List[CriterionScore],
        deduction_risks: List[DeductionRisk]
    ) -> List[float]:
        """计算得分区间"""
        current_score = sum(cs.score for cs in criteria_scores)
        
        # 最大可能扣分
        max_deduction = sum(
            r.deduction for r in deduction_risks 
            if r.deduction is not None
        )
        
        # 废标风险
        has_disqualification = any(
            r.severity == Severity.CRITICAL for r in deduction_risks
        )
        
        if has_disqualification:
            return [0, current_score]
        else:
            return [
                max(0, current_score - max_deduction),
                current_score
            ]
    
    def _determine_confidence(self, criteria_scores: List[CriterionScore]) -> str:
        """确定整体置信度"""
        if not criteria_scores:
            return "low"
        
        confidences = [cs.confidence for cs in criteria_scores]
        
        if all(c == "high" for c in confidences):
            return "high"
        elif any(c == "low" for c in confidences):
            return "low"
        else:
            return "medium"
    
    def _generate_priority_actions(
        self,
        criteria_scores: List[CriterionScore],
        deduction_risks: List[DeductionRisk]
    ) -> List[str]:
        """生成优先行动项"""
        actions = []
        
        # 先处理废标风险
        for risk in deduction_risks:
            if risk.severity == Severity.CRITICAL:
                actions.append(f"【紧急】{risk.action}")
        
        # 处理高风险
        for risk in deduction_risks:
            if risk.severity == Severity.HIGH:
                actions.append(f"【高优】{risk.action}")
        
        # 处理低分项
        for cs in criteria_scores:
            if cs.percentage < 60:
                actions.append(f"【改进】{cs.criterion_name} 得分偏低，需优化")
        
        return actions[:10]  # 最多10条
    
    # ==================== 报告生成 ====================
    
    def generate_report(
        self, 
        result: ScoringResult,
        project_name: Optional[str] = None
    ) -> ScoreReport:
        """生成评分报告"""
        from datetime import datetime
        
        # 生成摘要
        summary_parts = []
        if result.percentage >= 80:
            summary_parts.append(f"预估得分 {result.percentage:.1f}%，处于优势区间。")
        elif result.percentage >= 60:
            summary_parts.append(f"预估得分 {result.percentage:.1f}%，有改进空间。")
        else:
            summary_parts.append(f"预估得分 {result.percentage:.1f}%，需重点改进。")
        
        if result.deduction_risks:
            critical = sum(1 for r in result.deduction_risks if r.severity == Severity.CRITICAL)
            if critical > 0:
                summary_parts.append(f"存在 {critical} 个废标风险，必须立即处理！")
        
        summary = " ".join(summary_parts)
        
        return ScoreReport(
            project_name=project_name,
            generated_at=datetime.now().isoformat(),
            result=result,
            summary=summary,
            action_items=result.priority_actions,
            priority_order=result.priority_actions[:5]
        )