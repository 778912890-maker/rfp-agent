# agent/intent.py
"""
意图识别：理解用户想做什么

支持的意图：
- GENERATE_DRAFT：生成应答草稿
- ADD_CASE：添加案例
- SEARCH_KNOWLEDGE：检索知识库
- GET_STATS：获取统计信息
- HELP：帮助信息
"""

import re
from enum import Enum
from typing import Dict, Any, Optional, List
from dataclasses import dataclass


class Intent(Enum):
    """意图类型"""
    GENERATE_DRAFT = "generate_draft"      # 生成应答草稿
    ADD_CASE = "add_case"                  # 添加案例
    SEARCH_KNOWLEDGE = "search_knowledge"  # 检索知识库
    GET_STATS = "get_stats"                # 获取统计
    LIST_CASES = "list_cases"              # 列出案例
    GENERATE_TEMPLATE = "generate_template" # 生成模板
    HELP = "help"                          # 帮助
    UNKNOWN = "unknown"                    # 未知意图


@dataclass
class RecognizedIntent:
    """识别出的意图"""
    intent: Intent
    confidence: float
    entities: Dict[str, Any]
    raw_text: str


class IntentRecognizer:
    """
    意图识别器
    
    基于规则的关键词匹配，快速识别用户意图
    """
    
    # 意图关键词映射
    INTENT_KEYWORDS = {
        Intent.GENERATE_DRAFT: [
            "生成", "应答", "草稿", "处理", "招标文件", "上传",
            "帮我写", "投标", "评分"
        ],
        Intent.ADD_CASE: [
            "添加案例", "导入案例", "新增案例", "录入案例",
            "添加项目", "导入项目"
        ],
        Intent.SEARCH_KNOWLEDGE: [
            "搜索", "查找", "检索", "有没有", "是否存在",
            "做过", "案例", "资质"
        ],
        Intent.GET_STATS: [
            "统计", "状态", "多少", "数量", "概览", "信息"
        ],
        Intent.LIST_CASES: [
            "列出案例", "案例列表", "所有案例", "查看案例"
        ],
        Intent.GENERATE_TEMPLATE: [
            "模板", "下载模板", "导入模板"
        ],
        Intent.HELP: [
            "帮助", "怎么用", "如何使用", "功能", "能做什么"
        ]
    }
    
    # 实体提取模式
    ENTITY_PATTERNS = {
        "file_path": r"[\w/\-\.]+\.(pdf|PDF)",
        "project_name": r"项目[名称：:]*\s*([^\n,，。]+)",
        "amount": r"(\d+(?:\.\d+)?)\s*万?元",
        "company_id": r"公司[：:]*\s*(\w+)"
    }
    
    def recognize(self, text: str, context: Optional[Dict] = None) -> RecognizedIntent:
        """
        识别意图
        
        Args:
            text: 用户输入文本
            context: 上下文信息
        
        Returns:
            识别出的意图
        """
        text_lower = text.lower()
        
        # 计算每个意图的匹配分数
        scores: Dict[Intent, float] = {}
        
        for intent, keywords in self.INTENT_KEYWORDS.items():
            score = 0
            matched_keywords = []
            
            for kw in keywords:
                if kw in text_lower:
                    score += 1
                    matched_keywords.append(kw)
            
            # 归一化分数
            if len(keywords) > 0:
                scores[intent] = score / len(keywords)
        
        # 选择最高分的意图
        if not scores:
            return RecognizedIntent(
                intent=Intent.UNKNOWN,
                confidence=0.0,
                entities={},
                raw_text=text
            )
        
        best_intent = max(scores, key=scores.get)
        confidence = scores[best_intent]
        
        # 提取实体
        entities = self._extract_entities(text)
        
        # 从上下文补充信息
        if context:
            entities.update(self._extract_from_context(context))
        
        return RecognizedIntent(
            intent=best_intent,
            confidence=confidence,
            entities=entities,
            raw_text=text
        )
    
    def _extract_entities(self, text: str) -> Dict[str, Any]:
        """提取实体"""
        entities = {}
        
        for entity_name, pattern in self.ENTITY_PATTERNS.items():
            match = re.search(pattern, text)
            if match:
                entities[entity_name] = match.group(1) if match.lastindex else match.group(0)
        
        return entities
    
    def _extract_from_context(self, context: Dict) -> Dict[str, Any]:
        """从上下文提取信息"""
        entities = {}
        
        # 如果上下文中有上传的文件
        if "uploaded_file" in context:
            entities["file_path"] = context["uploaded_file"]
        
        # 如果上下文中有公司ID
        if "company_id" in context:
            entities["company_id"] = context["company_id"]
        
        return entities
    
    def get_intent_description(self, intent: Intent) -> str:
        """获取意图描述"""
        descriptions = {
            Intent.GENERATE_DRAFT: "生成应答草稿 - 上传招标文件，自动生成应答",
            Intent.ADD_CASE: "添加案例 - 录入新的项目案例到知识库",
            Intent.SEARCH_KNOWLEDGE: "检索知识库 - 搜索相关案例和资质",
            Intent.GET_STATS: "获取统计 - 查看知识库统计信息",
            Intent.LIST_CASES: "列出案例 - 查看所有已录入的案例",
            Intent.GENERATE_TEMPLATE: "生成模板 - 下载案例导入模板",
            Intent.HELP: "帮助 - 查看使用说明",
            Intent.UNKNOWN: "未知意图 - 请尝试其他表述"
        }
        return descriptions.get(intent, "未知意图")


# ==================== 测试 ====================

def test_intent_recognition():
    """测试意图识别"""
    recognizer = IntentRecognizer()
    
    test_cases = [
        "帮我处理这个招标文件",
        "添加一个新案例",
        "我们做过智慧城市项目吗？",
        "看看统计信息",
        "下载导入模板",
        "这个功能怎么用？"
    ]
    
    print("=== 意图识别测试 ===")
    for text in test_cases:
        result = recognizer.recognize(text)
        print(f"\n输入: {text}")
        print(f"意图: {result.intent.value}")
        print(f"置信度: {result.confidence:.2f}")


if __name__ == "__main__":
    test_intent_recognition()