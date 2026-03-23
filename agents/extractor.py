# agents/extractor.py
"""
需求提取 Agent

从招标文件中提取：
- 评分标准
- 资质要求
- 技术要求
- 商务要求
"""

from typing import Dict, Any, List
from .base import BaseAgent, AgentResult
from core.cache import parse_document_cached


class ExtractorAgent(BaseAgent):
    """
    需求提取 Agent
    
    职责：
    1. 解析招标文件
    2. 提取评分标准表
    3. 识别资质要求
    4. 提取技术/商务要求
    """
    
    name = "Extractor"
    description = "从招标文件中提取需求、评分标准、资质要求"
    version = "1.0.0"
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """执行需求提取"""
        
        # 验证输入
        missing = self.validate_input(state, ["file_content", "file_type"])
        if missing:
            return AgentResult(
                success=False,
                errors=[f"缺少必需参数: {missing}"]
            )
        
        file_content = state["file_content"]
        file_type = state["file_type"]
        file_name = state.get("file_name", "unknown")
        
        self.log(f"解析文件: {file_name}")
        
        # 使用缓存的文档解析
        parse_result = parse_document_cached(file_content, file_type, file_name)
        
        if parse_result.get("error"):
            return AgentResult(
                success=False,
                errors=[f"文档解析失败: {parse_result['error']}"]
            )
        
        # 提取结果
        scoring_criteria = parse_result.get("scoring_criteria", [])
        qualifications = parse_result.get("qualification_requirements", [])
        technical_reqs = parse_result.get("technical_requirements", [])
        
        self.log(f"提取到 {len(scoring_criteria)} 个评分项")
        self.log(f"提取到 {len(qualifications)} 个资质要求")
        
        # 构建返回数据
        data = {
            "project_name": parse_result.get("project_name", ""),
            "budget": parse_result.get("budget", ""),
            "deadline": parse_result.get("deadline", ""),
            "total_pages": parse_result.get("total_pages", 0),
            "scoring_criteria": scoring_criteria,
            "qualification_requirements": qualifications,
            "technical_requirements": technical_reqs,
        }
        
        return AgentResult(
            success=True,
            data=data,
            logs=[
                f"✅ 文档解析完成",
                f"📊 评分项: {len(scoring_criteria)}",
                f"📋 资质要求: {len(qualifications)}",
                f"⚙️ 技术要求: {len(technical_reqs)}",
            ]
        )


class CriteriaExtractor(BaseAgent):
    """
    评分标准提取器
    
    专门处理评分标准表的提取和规范化
    """
    
    name = "CriteriaExtractor"
    description = "提取并规范化评分标准"
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """提取评分标准"""
        
        # 从解析结果中提取评分标准
        parse_result = state.get("parse_result", {})
        raw_criteria = parse_result.get("scoring_criteria", [])
        
        # 规范化评分标准
        normalized = []
        for item in raw_criteria:
            normalized_item = {
                "category": self._normalize_category(item.get("category", "其他")),
                "item": item.get("item", ""),
                "max_score": int(item.get("max_score", 0)),
                "description": item.get("description", ""),
                "keywords": self._extract_keywords(item.get("description", "")),
                "is_mandatory": self._check_mandatory(item),
            }
            normalized.append(normalized_item)
        
        # 按分值排序
        normalized.sort(key=lambda x: x["max_score"], reverse=True)
        
        return AgentResult(
            success=True,
            data={"normalized_criteria": normalized},
            logs=[f"规范化 {len(normalized)} 个评分项"]
        )
    
    def _normalize_category(self, category: str) -> str:
        """规范化类别"""
        category_map = {
            "报价": "报价",
            "商务": "商务",
            "技术": "技术",
            "服务": "服务",
            "资信": "资信",
            "其他": "其他",
        }
        
        for key, value in category_map.items():
            if key in category:
                return value
        
        return "其他"
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        # 简单的关键词提取（实际可以用 NLP）
        keywords = []
        
        # 常见关键词
        important_words = [
            "实施方案", "技术方案", "人员配置", "项目经验",
            "售后服务", "质量保证", "进度计划", "安全措施"
        ]
        
        for word in important_words:
            if word in text:
                keywords.append(word)
        
        return keywords
    
    def _check_mandatory(self, item: Dict) -> bool:
        """检查是否为必答项"""
        description = item.get("description", "")
        mandatory_markers = ["必须", "强制", "★", "☆", "应答"]
        
        return any(marker in description for marker in mandatory_markers)