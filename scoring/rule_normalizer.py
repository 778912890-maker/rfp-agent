# scoring/rule_normalizer.py
"""
评分规则标准化器（Rule Normalizer）

解决问题：评分规则语义模糊
- "技术方案合理" - 什么叫合理？
- "服务承诺完善" - 完善的标准是什么？
- "报价具有竞争力" - 多少才算有竞争力？

方案：NLP + 规则映射 + LLM推理

流程：
1. 数据结构化（表格解析）
2. 语义明确化（本模块）
3. 人工校验
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
import re
import logging

logger = logging.getLogger(__name__)


class AmbiguityType(str, Enum):
    """模糊类型"""
    VAGUE_ADJECTIVE = "vague_adjective"    # 模糊形容词
    VAGUE_QUANTITY = "vague_quantity"      # 模糊数量
    MISSING_CRITERIA = "missing_criteria"  # 缺失标准
    SUBJECTIVE = "subjective"              # 主观判断
    CONTEXT_DEPENDENT = "context_dependent"  # 上下文依赖


@dataclass
class NormalizedCriterion:
    """标准化后的评分标准"""
    original: str                    # 原始表述
    normalized: str                  # 标准化表述
    category: str                    # 类别
    max_score: int                   # 分值
    
    # 标准化后的明确指标
    metrics: List[Dict] = field(default_factory=list)
    
    # 检查点（可验证的要点）
    checkpoints: List[str] = field(default_factory=list)
    
    # 模糊标记
    ambiguity_type: Optional[AmbiguityType] = None
    ambiguity_resolved: bool = False
    
    # LLM 推理结果
    llm_interpretation: str = ""
    
    # 置信度
    confidence: float = 1.0
    
    def to_dict(self) -> Dict:
        return {
            "original": self.original,
            "normalized": self.normalized,
            "category": self.category,
            "max_score": self.max_score,
            "metrics": self.metrics,
            "checkpoints": self.checkpoints,
            "ambiguity_resolved": self.ambiguity_resolved,
            "confidence": self.confidence
        }


# ==================== 模糊词识别 ====================

class AmbiguityDetector:
    """
    模糊词检测器
    
    识别评分规则中的模糊表述
    """
    
    # 模糊形容词
    VAGUE_ADJECTIVES = [
        "合理", "完善", "全面", "充分", "适当", "良好", "优秀",
        "科学", "先进", "可行", "完整", "规范", "清晰",
        "丰富", "详细", "具体", "准确", "及时"
    ]
    
    # 模糊数量词
    VAGUE_QUANTITIES = [
        "一定", "部分", "较多", "少量", "充分", "适当",
        "相关", "必要", "主要", "基本"
    ]
    
    # 主观判断词
    SUBJECTIVE_WORDS = [
        "竞争力", "创新性", "合理性", "可行性", "优越性",
        "先进性", "适用性", "可靠性", "安全性"
    ]
    
    # 需要量化的词
    QUANTIFIABLE_WORDS = {
        "竞争力": {"unit": "报价排名", "method": "排名越前得分越高"},
        "创新性": {"unit": "创新点数量", "method": "每个创新点得X分"},
        "完整性": {"unit": "必答项覆盖率", "method": "覆盖比例"},
        "合理性": {"unit": "专家评分", "method": "需要细化标准"},
    }
    
    def detect(self, text: str) -> Tuple[bool, Optional[AmbiguityType], List[str]]:
        """
        检测模糊表述
        
        Returns:
            (是否模糊, 模糊类型, 模糊词列表)
        """
        ambiguous_words = []
        
        # 检测模糊形容词
        for word in self.VAGUE_ADJECTIVES:
            if word in text:
                ambiguous_words.append(word)
        
        if ambiguous_words:
            return True, AmbiguityType.VAGUE_ADJECTIVE, ambiguous_words
        
        # 检测模糊数量词
        for word in self.VAGUE_QUANTITIES:
            if word in text:
                ambiguous_words.append(word)
        
        if ambiguous_words:
            return True, AmbiguityType.VAGUE_QUANTITY, ambiguous_words
        
        # 检测主观判断词
        for word in self.SUBJECTIVE_WORDS:
            if word in text:
                ambiguous_words.append(word)
        
        if ambiguous_words:
            return True, AmbiguityType.SUBJECTIVE, ambiguous_words
        
        return False, None, []


# ==================== 规则映射 ====================

class RuleMapper:
    """
    规则映射器
    
    将模糊表述映射到标准评分规则
    """
    
    # 标准化规则库
    NORMALIZATION_RULES = {
        # 技术方案类
        "技术方案合理": {
            "normalized": "技术方案评分",
            "metrics": [
                {"name": "架构清晰", "weight": 0.3},
                {"name": "功能完整", "weight": 0.3},
                {"name": "技术可行", "weight": 0.2},
                {"name": "实施计划", "weight": 0.2}
            ],
            "checkpoints": [
                "包含系统架构图",
                "列出所有功能模块",
                "说明技术选型理由",
                "提供实施时间表"
            ]
        },
        
        "技术方案完整": {
            "normalized": "技术方案完整性评分",
            "metrics": [
                {"name": "需求响应", "weight": 0.4},
                {"name": "方案设计", "weight": 0.3},
                {"name": "实施计划", "weight": 0.3}
            ],
            "checkpoints": [
                "逐条响应技术要求",
                "包含详细设计方案",
                "提供项目实施计划"
            ]
        },
        
        # 报价类
        "报价具有竞争力": {
            "normalized": "报价评分",
            "metrics": [
                {"name": "报价排名", "weight": 0.6, "formula": "最低价得满分，其他按比例"},
                {"name": "报价合理性", "weight": 0.4}
            ],
            "checkpoints": [
                "报价在预算范围内",
                "报价明细完整",
                "价格与市场水平相当"
            ]
        },
        
        # 服务类
        "服务承诺完善": {
            "normalized": "服务承诺评分",
            "metrics": [
                {"name": "售后服务", "weight": 0.4},
                {"name": "培训计划", "weight": 0.3},
                {"name": "响应承诺", "weight": 0.3}
            ],
            "checkpoints": [
                "明确售后服务内容",
                "提供培训计划",
                "承诺响应时间"
            ]
        },
        
        # 资质类
        "资质齐全": {
            "normalized": "资质评分",
            "metrics": [
                {"name": "必需资质", "weight": 0.6},
                {"name": "加分资质", "weight": 0.4}
            ],
            "checkpoints": [
                "满足招标文件要求的资质",
                "提供资质证书扫描件",
                "资质在有效期内"
            ]
        },
        
        # 案例类
        "业绩丰富": {
            "normalized": "业绩评分",
            "metrics": [
                {"name": "案例数量", "weight": 0.4},
                {"name": "案例相关性", "weight": 0.4},
                {"name": "案例金额", "weight": 0.2}
            ],
            "checkpoints": [
                "提供符合要求的案例",
                "案例有合同证明",
                "案例有验收证明"
            ]
        }
    }
    
    # 关键词到规则的映射
    KEYWORD_MAPPING = {
        "技术方案": "技术方案完整",
        "技术": "技术方案合理",
        "报价": "报价具有竞争力",
        "价格": "报价具有竞争力",
        "服务": "服务承诺完善",
        "售后": "服务承诺完善",
        "资质": "资质齐全",
        "业绩": "业绩丰富",
        "案例": "业绩丰富"
    }
    
    def map_rule(self, original: str) -> Optional[Dict]:
        """
        将原始表述映射到标准化规则
        
        Args:
            original: 原始评分项表述
        
        Returns:
            标准化规则，如果没找到返回 None
        """
        # 1. 精确匹配
        if original in self.NORMALIZATION_RULES:
            return self.NORMALIZATION_RULES[original]
        
        # 2. 关键词匹配
        for keyword, rule_key in self.KEYWORD_MAPPING.items():
            if keyword in original:
                return self.NORMALIZATION_RULES.get(rule_key)
        
        return None


# ==================== LLM 推理 ====================

class LLMNormalizer:
    """
    LLM 标准化器
    
    使用 LLM 对无法映射的模糊规则进行推理
    """
    
    NORMALIZATION_PROMPT = """# 任务
你是一个投标评分专家。请将以下模糊的评分标准转换为明确、可量化的评分标准。

# 原始评分标准
- 评分项：{item}
- 分值：{score} 分
- 原始描述：{description}

# 要求
1. 识别模糊表述（如"合理"、"完善"、"竞争力"等）
2. 将模糊表述转换为可量化的指标
3. 提供具体的检查点（checkpoints）
4. 保持专业性和可操作性

# 输出格式（严格JSON）
{{
    "normalized_name": "标准化后的评分项名称",
    "ambiguity_words": ["模糊词1", "模糊词2"],
    "metrics": [
        {{"name": "指标1", "weight": 0.4, "description": "如何评分"}},
        {{"name": "指标2", "weight": 0.3, "description": "如何评分"}}
    ],
    "checkpoints": [
        "检查点1：具体要求",
        "检查点2：具体要求"
    ],
    "scoring_method": "具体评分方法说明"
}}"""

    def __init__(self, llm_client=None):
        self.llm_client = llm_client
    
    def normalize(self, item: str, score: int, description: str = "") -> Dict:
        """
        使用 LLM 标准化评分规则
        
        Args:
            item: 评分项
            score: 分值
            description: 描述
        
        Returns:
            标准化结果
        """
        import json
        
        # 尝试使用 LLM
        if self.llm_client:
            try:
                prompt = self.NORMALIZATION_PROMPT.format(
                    item=item,
                    score=score,
                    description=description or "无"
                )
                
                response = self.llm_client.generate(prompt)
                
                # 解析 JSON
                json_match = re.search(r'\{[\s\S]*\}', response)
                if json_match:
                    return json.loads(json_match.group())
            
            except Exception as e:
                logger.warning(f"LLM 推理失败: {e}")
        
        # 回退：基于规则的简化标准化
        return self._fallback_normalize(item, score, description)
    
    def _fallback_normalize(self, item: str, score: int, description: str) -> Dict:
        """回退方案：基于简单规则"""
        # 提取关键词
        keywords = re.findall(r'[\u4e00-\u9fff]{2,}', item)
        
        return {
            "normalized_name": item,
            "ambiguity_words": [],
            "metrics": [
                {"name": "完整性", "weight": 0.5, "description": "内容是否完整"},
                {"name": "相关性", "weight": 0.3, "description": "是否响应要求"},
                {"name": "专业性", "weight": 0.2, "description": "表述是否专业"}
            ],
            "checkpoints": [
                f"包含 {item} 相关内容",
                "内容有具体说明",
                "表述清晰专业"
            ],
            "scoring_method": "按完整度和专业度评分"
        }


# ==================== 主标准化器 ====================

class RuleNormalizer:
    """
    评分规则标准化器
    
    流程：
    1. NLP 解析（模糊词检测）
    2. 规则映射（匹配已知规则）
    3. LLM 推理（处理未知规则）
    """
    
    def __init__(self, llm_client=None):
        self.ambiguity_detector = AmbiguityDetector()
        self.rule_mapper = RuleMapper()
        self.llm_normalizer = LLMNormalizer(llm_client)
    
    def normalize(
        self, 
        criteria: List[Dict],
        use_llm: bool = True
    ) -> List[NormalizedCriterion]:
        """
        标准化评分标准列表
        
        Args:
            criteria: 原始评分标准列表
            use_llm: 是否使用 LLM
        
        Returns:
            标准化后的列表
        """
        normalized = []
        
        for c in criteria:
            item = c.get('item', '')
            score = c.get('max_score', 0)
            description = c.get('description', '')
            category = c.get('category', '其他')
            
            result = self._normalize_single(item, score, description, category, use_llm)
            normalized.append(result)
        
        return normalized
    
    def _normalize_single(
        self,
        item: str,
        score: int,
        description: str,
        category: str,
        use_llm: bool
    ) -> NormalizedCriterion:
        """标准化单个评分项"""
        
        # 步骤1: 检测模糊
        is_ambiguous, ambiguity_type, ambiguous_words = self.ambiguity_detector.detect(item)
        
        # 步骤2: 尝试规则映射
        mapped_rule = self.rule_mapper.map_rule(item)
        
        if mapped_rule:
            # 映射成功
            return NormalizedCriterion(
                original=item,
                normalized=mapped_rule['normalized'],
                category=category,
                max_score=score,
                metrics=mapped_rule.get('metrics', []),
                checkpoints=mapped_rule.get('checkpoints', []),
                ambiguity_type=ambiguity_type,
                ambiguity_resolved=True,
                confidence=0.9
            )
        
        # 步骤3: LLM 推理
        if use_llm and is_ambiguous:
            llm_result = self.llm_normalizer.normalize(item, score, description)
            
            return NormalizedCriterion(
                original=item,
                normalized=llm_result.get('normalized_name', item),
                category=category,
                max_score=score,
                metrics=llm_result.get('metrics', []),
                checkpoints=llm_result.get('checkpoints', []),
                ambiguity_type=ambiguity_type,
                ambiguity_resolved=bool(llm_result.get('metrics')),
                llm_interpretation=llm_result.get('scoring_method', ''),
                confidence=0.7
            )
        
        # 无法标准化
        return NormalizedCriterion(
            original=item,
            normalized=item,
            category=category,
            max_score=score,
            ambiguity_type=ambiguity_type,
            ambiguity_resolved=False,
            confidence=0.5
        )
    
    def get_normalization_summary(self, results: List[NormalizedCriterion]) -> Dict:
        """获取标准化摘要"""
        total = len(results)
        resolved = sum(1 for r in results if r.ambiguity_resolved)
        unresolved = sum(1 for r in results if r.ambiguity_type and not r.ambiguity_resolved)
        
        return {
            "total": total,
            "resolved": resolved,
            "unresolved": unresolved,
            "success_rate": resolved / total if total > 0 else 0,
            "needs_manual_review": [
                r.original for r in results 
                if r.ambiguity_type and not r.ambiguity_resolved
            ]
        }


# ==================== 便捷函数 ====================

def normalize_scoring_rules(
    criteria: List[Dict],
    llm_client=None
) -> Tuple[List[NormalizedCriterion], Dict]:
    """
    标准化评分规则（一站式）
    
    用法:
        criteria = [
            {"item": "技术方案合理", "max_score": 20},
            {"item": "报价具有竞争力", "max_score": 30}
        ]
        
        normalized, summary = normalize_scoring_rules(criteria)
        
        for c in normalized:
            print(f"{c.original} → {c.normalized}")
            print(f"  指标: {[m['name'] for m in c.metrics]}")
            print(f"  检查点: {c.checkpoints}")
    """
    normalizer = RuleNormalizer(llm_client)
    results = normalizer.normalize(criteria)
    summary = normalizer.get_normalization_summary(results)
    
    return results, summary