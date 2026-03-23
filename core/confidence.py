# core/confidence.py
"""
置信度评分模块

借鉴微软 RFP Accelerator 的 Confidence Score 设计
帮助用户了解 AI 生成内容的可信度，低置信度部分需要人工复核
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum


class ConfidenceLevel(str, Enum):
    """置信度等级"""
    HIGH = "high"        # >= 0.8
    MEDIUM = "medium"    # 0.6 - 0.8
    LOW = "low"          # < 0.6


@dataclass
class ConfidenceScore:
    """
    置信度评分
    
    用于评估 AI 生成内容的可信度
    """
    overall: float                              # 总体置信度 0-1
    knowledge_match: float                      # 知识库匹配度
    completeness: float                         # 完整性
    compliance: float                           # 合规性
    
    # 低置信度部分
    low_confidence_sections: List[str] = field(default_factory=list)
    
    # 详细说明
    details: Dict[str, str] = field(default_factory=dict)
    
    @property
    def level(self) -> ConfidenceLevel:
        """获取置信度等级"""
        if self.overall >= 0.8:
            return ConfidenceLevel.HIGH
        elif self.overall >= 0.6:
            return ConfidenceLevel.MEDIUM
        else:
            return ConfidenceLevel.LOW
    
    def to_display(self) -> str:
        """UI 显示"""
        level_emoji = {
            ConfidenceLevel.HIGH: "🟢",
            ConfidenceLevel.MEDIUM: "🟡",
            ConfidenceLevel.LOW: "🔴",
        }
        level_text = {
            ConfidenceLevel.HIGH: "高",
            ConfidenceLevel.MEDIUM: "中",
            ConfidenceLevel.LOW: "需人工复核",
        }
        emoji = level_emoji[self.level]
        text = level_text[self.level]
        return f"{emoji} 置信度: {self.overall:.0%} ({text})"
    
    def get_review_checklist(self) -> List[str]:
        """生成人工复核清单"""
        checklist = []
        
        # 低置信度部分
        for section in self.low_confidence_sections:
            checklist.append(f"□ {section} - 需人工复核")
        
        # 根据各项得分添加建议
        if self.knowledge_match < 0.6:
            checklist.append("□ 知识库匹配度较低，建议补充相关案例")
        
        if self.completeness < 0.8:
            checklist.append("□ 部分必答项未响应，请检查完整性")
        
        if self.compliance < 0.8:
            checklist.append("□ 存在合规风险，请仔细检查")
        
        return checklist
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "overall": self.overall,
            "level": self.level.value,
            "knowledge_match": self.knowledge_match,
            "completeness": self.completeness,
            "compliance": self.compliance,
            "low_confidence_sections": self.low_confidence_sections,
            "details": self.details,
        }


def calculate_confidence(
    state: Dict[str, Any],
    disqualification_report: Optional[Any] = None
) -> ConfidenceScore:
    """
    计算置信度
    
    Args:
        state: 工作流状态
        disqualification_report: 废标检测报告（可选）
    
    Returns:
        ConfidenceScore 对象
    """
    scores = []
    details = {}
    low_confidence_sections = []
    
    # 1. 知识库匹配度
    knowledge_match = _calculate_knowledge_match(state)
    scores.append(knowledge_match)
    details["knowledge_match"] = f"知识库匹配度: {knowledge_match:.0%}"
    
    # 2. 完整性（是否所有必答项都有响应）
    completeness = _calculate_completeness(state)
    scores.append(completeness)
    details["completeness"] = f"响应完整性: {completeness:.0%}"
    
    # 3. 合规性（废标检测通过率）
    compliance = _calculate_compliance(state, disqualification_report)
    scores.append(compliance)
    details["compliance"] = f"合规性: {compliance:.0%}"
    
    # 4. 内容质量（如果有草稿）
    content_quality = _calculate_content_quality(state)
    if content_quality is not None:
        scores.append(content_quality)
        details["content_quality"] = f"内容质量: {content_quality:.0%}"
    
    # 总体置信度（加权平均）
    weights = [0.3, 0.25, 0.25, 0.2] if len(scores) == 4 else [0.35, 0.3, 0.35]
    overall = sum(s * w for s, w in zip(scores, weights[:len(scores)]))
    
    # 找出低置信度部分
    for draft in state.get("drafts", []):
        section_title = draft.get("title", "未知章节")
        section_confidence = draft.get("confidence", 1.0)
        
        if isinstance(section_confidence, (int, float)) and section_confidence < 0.6:
            low_confidence_sections.append(section_title)
        
        # 检查是否有风险标记
        if draft.get("risk_flags"):
            low_confidence_sections.append(f"{section_title} (有风险标记)")
    
    return ConfidenceScore(
        overall=overall,
        knowledge_match=knowledge_match,
        completeness=completeness,
        compliance=compliance,
        low_confidence_sections=low_confidence_sections,
        details=details,
    )


def _calculate_knowledge_match(state: Dict[str, Any]) -> float:
    """计算知识库匹配度"""
    search_results = state.get("search_results", {})
    
    if not search_results:
        return 0.5  # 没有检索结果，默认中等
    
    # 计算平均距离（距离越小越好）
    distances = []
    for results in search_results.values():
        for r in results:
            distance = r.get("distance", 1.0)
            if isinstance(distance, (int, float)):
                distances.append(distance)
    
    if not distances:
        return 0.5
    
    avg_distance = sum(distances) / len(distances)
    
    # 距离转换为匹配度（假设距离 0-1，越小越好）
    # 距离 0 = 100% 匹配，距离 1 = 0% 匹配
    match_score = 1 - min(avg_distance, 1.0)
    
    return match_score


def _calculate_completeness(state: Dict[str, Any]) -> float:
    """计算响应完整性"""
    scoring_criteria = state.get("scoring_criteria", [])
    drafts = state.get("drafts", [])
    
    if not scoring_criteria:
        return 1.0  # 没有评分标准，默认完整
    
    required_count = len(scoring_criteria)
    responded_count = len(drafts)
    
    # 计算完整性
    completeness = responded_count / required_count
    
    return min(completeness, 1.0)


def _calculate_compliance(
    state: Dict[str, Any],
    disqualification_report: Optional[Any]
) -> float:
    """计算合规性"""
    
    # 如果有废标检测报告
    if disqualification_report is not None:
        if hasattr(disqualification_report, "is_qualified"):
            if disqualification_report.is_qualified:
                return 1.0
            else:
                # 根据问题数量降低分数
                critical_count = len(getattr(disqualification_report, "critical_issues", []))
                warning_count = len(getattr(disqualification_report, "warnings", []))
                
                # 每个致命问题扣 0.2，每个警告扣 0.05
                score = 1.0 - (critical_count * 0.2) - (warning_count * 0.05)
                return max(score, 0.0)
    
    # 检查草稿中的风险标记
    drafts = state.get("drafts", [])
    risk_count = 0
    
    for draft in drafts:
        risk_flags = draft.get("risk_flags", [])
        if risk_flags:
            risk_count += len(risk_flags)
    
    if risk_count == 0:
        return 1.0
    else:
        # 每个风险标记扣 0.1
        return max(1.0 - risk_count * 0.1, 0.0)


def _calculate_content_quality(state: Dict[str, Any]) -> Optional[float]:
    """计算内容质量"""
    drafts = state.get("drafts", [])
    
    if not drafts:
        return None
    
    # 检查每个草稿的内容长度和来源引用
    quality_scores = []
    
    for draft in drafts:
        content = draft.get("content", "")
        source_refs = draft.get("source_refs", [])
        
        # 内容长度评分（至少 100 字符）
        length_score = min(len(content) / 100, 1.0)
        
        # 来源引用评分（有引用加分）
        ref_score = 0.8 if source_refs else 0.5
        
        # 综合评分
        section_quality = (length_score * 0.5 + ref_score * 0.5)
        quality_scores.append(section_quality)
    
    return sum(quality_scores) / len(quality_scores)


# 便捷函数
def get_confidence_badge(score: float) -> str:
    """获取置信度徽章"""
    if score >= 0.8:
        return "🟢 高"
    elif score >= 0.6:
        return "🟡 中"
    else:
        return "🔴 低"