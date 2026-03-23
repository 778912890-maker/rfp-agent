# agent/agents/optimizer/gap_analyzer.py
"""
差距分析器：识别得分差距点

职责：
- 分析当前得分与满分的差距
- 识别具体的差距类型
- 生成改进建议
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from enum import Enum
import re


class GapType(str, Enum):
    """差距类型"""
    MISSING_CONTENT = "missing"      # 缺少内容
    INSUFFICIENT_DETAIL = "insufficient"  # 细节不足
    WEAK_EVIDENCE = "weak_evidence"  # 证据薄弱
    MISSING_KEYWORDS = "keywords"    # 缺少关键词
    POOR_STRUCTURE = "structure"     # 结构问题
    LOW_RELEVANCE = "relevance"      # 相关性低


@dataclass
class Gap:
    """差距项"""
    id: str
    criterion_item: str       # 评分项
    gap_type: GapType         # 差距类型
    current_score: float      # 当前得分
    max_score: float          # 满分
    gap_score: float          # 差距分值
    description: str          # 差距描述
    suggestion: str           # 改进建议
    priority: int = 0         # 优先级（越大越优先）
    metadata: Dict = field(default_factory=dict)


class GapAnalyzer:
    """
    差距分析器
    
    输入：草稿 + 评分标准 + 得分结果
    输出：差距列表 + 优先级排序
    """
    
    def __init__(self):
        # 关键词检测模式
        self.keyword_patterns = {
            "技术": ["架构", "系统", "功能", "性能", "接口", "安全"],
            "案例": ["案例", "项目", "经验", "业绩", "成功案例"],
            "资质": ["资质", "证书", "认证", "ISO", "CMMI"],
            "服务": ["服务", "售后", "培训", "运维", "响应"],
        }
    
    def analyze(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        score_result: Dict,
        relevant_cases: List[Dict] = None
    ) -> List[Gap]:
        """
        分析差距
        
        Args:
            drafts: 应答草稿列表
            criteria: 评分标准列表
            score_result: 评分结果
            relevant_cases: 相关案例
        
        Returns:
            差距列表（按优先级排序）
        """
        gaps = []
        gap_id = 0
        
        # 1. 分析每个评分项的差距
        for criterion in criteria:
            item = criterion.get("item", "")
            max_score = criterion.get("max_score", 0)
            
            # 查找对应草稿
            draft = self._find_draft(drafts, item)
            
            if not draft:
                # 缺失内容
                gap_id += 1
                gaps.append(Gap(
                    id=f"gap_{gap_id}",
                    criterion_item=item,
                    gap_type=GapType.MISSING_CONTENT,
                    current_score=0,
                    max_score=max_score,
                    gap_score=max_score,
                    description=f"缺少评分项「{item}」的应答内容",
                    suggestion=f"补充「{item}」相关的应答内容",
                    priority=max_score * 2,  # 缺失优先级最高
                    metadata={"criterion": criterion}
                ))
                continue
            
            # 分析内容质量
            content = draft.get("content", "")
            content_gaps = self._analyze_content_gap(
                content, 
                criterion, 
                relevant_cases
            )
            
            for gap_info in content_gaps:
                gap_id += 1
                gaps.append(Gap(
                    id=f"gap_{gap_id}",
                    criterion_item=item,
                    gap_type=gap_info["type"],
                    current_score=gap_info["current_score"],
                    max_score=max_score,
                    gap_score=max_score - gap_info["current_score"],
                    description=gap_info["description"],
                    suggestion=gap_info["suggestion"],
                    priority=gap_info["priority"],
                    metadata={"draft": draft, "criterion": criterion}
                ))
        
        # 2. 按优先级排序
        gaps.sort(key=lambda g: g.priority, reverse=True)
        
        return gaps
    
    def _find_draft(self, drafts: List[Dict], item: str) -> Optional[Dict]:
        """查找对应草稿"""
        for draft in drafts:
            title = draft.get("title", "")
            if item in title or title in item:
                return draft
        return None
    
    def _analyze_content_gap(
        self,
        content: str,
        criterion: Dict,
        relevant_cases: List[Dict] = None
    ) -> List[Dict]:
        """分析内容差距"""
        gaps = []
        item = criterion.get("item", "")
        max_score = criterion.get("max_score", 0)
        
        # 1. 检查内容长度
        content_length = len(content)
        if content_length < 200:
            # 内容太短
            estimated_score = max_score * 0.3
            gaps.append({
                "type": GapType.INSUFFICIENT_DETAIL,
                "current_score": estimated_score,
                "description": f"内容过短（{content_length}字），细节不足",
                "suggestion": "扩展内容，增加技术细节和实施说明",
                "priority": (max_score - estimated_score) * 1.5
            })
        elif content_length < 500:
            estimated_score = max_score * 0.6
            gaps.append({
                "type": GapType.INSUFFICIENT_DETAIL,
                "current_score": estimated_score,
                "description": f"内容较简短，可补充更多细节",
                "suggestion": "增加案例、数据支撑、技术架构说明",
                "priority": (max_score - estimated_score) * 1.0
            })
        else:
            estimated_score = max_score * 0.8
        
        # 2. 检查关键词覆盖
        category = criterion.get("category", "")
        required_keywords = self.keyword_patterns.get(category, [])
        
        missing_keywords = []
        for kw in required_keywords:
            if kw not in content:
                missing_keywords.append(kw)
        
        if missing_keywords:
            gaps.append({
                "type": GapType.MISSING_KEYWORDS,
                "current_score": estimated_score * 0.9,
                "description": f"缺少关键词：{', '.join(missing_keywords)}",
                "suggestion": f"补充关键词：{', '.join(missing_keywords[:3])}",
                "priority": len(missing_keywords) * 2
            })
        
        # 3. 检查案例引用
        if category in ["技术", "案例", "资质"]:
            has_case = any(
                kw in content 
                for kw in ["案例", "项目", "经验", "成功实施"]
            )
            if not has_case and relevant_cases:
                gaps.append({
                    "type": GapType.WEAK_EVIDENCE,
                    "current_score": estimated_score * 0.85,
                    "description": "缺少案例支撑",
                    "suggestion": "引用相关成功案例，增强说服力",
                    "priority": max_score * 0.5
                })
        
        # 4. 检查结构
        has_structure = any(
            kw in content 
            for kw in ["一、", "1.", "（一）", "首先", "其次"]
        )
        if not has_structure and content_length > 300:
            gaps.append({
                "type": GapType.POOR_STRUCTURE,
                "current_score": estimated_score * 0.9,
                "description": "内容结构不清晰",
                "suggestion": "增加章节标题，使用编号列表组织内容",
                "priority": 3
            })
        
        # 如果没有发现明显差距，给予基础分
        if not gaps:
            gaps.append({
                "type": GapType.LOW_RELEVANCE,
                "current_score": max_score * 0.85,
                "description": "内容可以进一步优化增强",
                "suggestion": "增加具体数据、量化指标、技术亮点",
                "priority": max_score * 0.2
            })
        
        return gaps
    
    def get_priority_gaps(self, gaps: List[Gap], top_n: int = 5) -> List[Gap]:
        """获取优先级最高的差距"""
        return sorted(gaps, key=lambda g: g.priority, reverse=True)[:top_n]
    
    def summarize(self, gaps: List[Gap]) -> Dict:
        """汇总差距统计"""
        if not gaps:
            return {"total_gaps": 0, "total_gap_score": 0}
        
        by_type = {}
        for gap in gaps:
            gap_type = gap.gap_type.value
            if gap_type not in by_type:
                by_type[gap_type] = {"count": 0, "total_gap": 0}
            by_type[gap_type]["count"] += 1
            by_type[gap_type]["total_gap"] += gap.gap_score
        
        return {
            "total_gaps": len(gaps),
            "total_gap_score": sum(g.gap_score for g in gaps),
            "by_type": by_type,
            "top_priority": [
                {"item": g.criterion_item, "gap": g.gap_score, "type": g.gap_type.value}
                for g in self.get_priority_gaps(gaps, 3)
            ]
        }