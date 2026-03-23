# agents/generator.py
"""
内容生成 Agent

生成应答内容：
- 基于检索结果生成
- 支持多种生成策略
- 可配置模型和参数
"""

from typing import Dict, Any, List, Optional
from .base import BaseAgent, AgentResult
from core.config import get_llm_config
import json


class GeneratorAgent(BaseAgent):
    """
    内容生成 Agent
    
    职责：
    1. 根据评分项和检索结果生成应答
    2. 控制生成质量和长度
    3. 标记置信度和风险
    """
    
    name = "Generator"
    description = "生成应答内容"
    version = "1.0.0"
    
    def __init__(
        self,
        model: str = "deepseek-chat",
        max_length: int = 1000,
        enable_review: bool = False
    ):
        super().__init__()
        self.model = model
        self.max_length = max_length
        self.enable_review = enable_review
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """执行内容生成"""
        
        scoring_criteria = state.get("scoring_criteria", [])
        search_results = state.get("search_results", {})
        
        if not scoring_criteria:
            return AgentResult(
                success=False,
                errors=["没有评分标准，无法生成"]
            )
        
        self.log(f"开始生成 {len(scoring_criteria)} 个评分项的应答")
        
        drafts = []
        total_tokens = 0
        
        for item in scoring_criteria:
            item_name = item.get("item", "未知项")
            item_results = search_results.get(item_name, [])
            
            # 生成单个应答
            draft, tokens = self._generate_section(item, item_results)
            drafts.append(draft)
            total_tokens += tokens
        
        self.log(f"生成完成，共 {len(drafts)} 个章节")
        
        return AgentResult(
            success=True,
            data={
                "drafts": drafts,
            },
            logs=[f"✅ 生成 {len(drafts)} 个章节"],
            tokens_used=total_tokens,
        )
    
    def _generate_section(
        self,
        item: Dict,
        search_results: List[Dict]
    ) -> tuple:
        """生成单个章节"""
        
        item_name = item.get("item", "")
        category = item.get("category", "")
        max_score = item.get("max_score", 0)
        description = item.get("description", "")
        
        # 构建上下文
        context = self._build_context(search_results)
        
        # 构建 prompt
        prompt = f"""请根据以下信息，生成投标应答内容。

【评分项】{item_name}
【类别】{category}
【分值】{max_score}分
【评分标准】{description}

【参考案例】
{context}

要求：
1. 内容要针对评分标准，突出优势
2. 语言专业、简洁
3. 字数控制在 {self.max_length} 字以内
4. 如果参考案例不相关，请根据专业知识回答

请直接输出应答内容，不要添加标题或额外说明。
"""
        
        # 调用 LLM
        content, tokens = self._call_llm(prompt)
        
        # 构建草稿对象
        draft = {
            "title": item_name,
            "category": category,
            "content": content,
            "max_score": max_score,
            "source_refs": [r.get("source_file", "") for r in search_results[:3]],
            "risk_flags": [],
            "confidence": self._calculate_confidence(search_results, content),
        }
        
        return draft, tokens
    
    def _build_context(self, search_results: List[Dict]) -> str:
        """构建上下文"""
        if not search_results:
            return "（无相关案例）"
        
        context_parts = []
        for i, r in enumerate(search_results[:3], 1):
            text = r.get("text", "")[:500]
            source = r.get("source_file", "未知来源")
            context_parts.append(f"[案例{i}] {text[:200]}...")
        
        return "\n\n".join(context_parts)
    
    def _call_llm(self, prompt: str) -> tuple:
        """调用 LLM"""
        try:
            # 延迟导入避免循环依赖
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent))
            from llm_gateway import llm_gateway
            
            response = llm_gateway.chat(prompt, model=self.model)
            
            # 估算 token（简化）
            tokens = len(prompt) // 4 + len(response) // 4
            
            return response, tokens
            
        except Exception as e:
            self.log(f"LLM 调用失败: {e}", level="error")
            return "（生成失败，请手动填写）", 0
    
    def _calculate_confidence(self, search_results: List[Dict], content: str) -> float:
        """计算置信度"""
        confidence = 0.5
        
        # 有检索结果加分
        if search_results:
            confidence += 0.2
        
        # 内容长度适中加分
        if 100 < len(content) < 1000:
            confidence += 0.1
        
        # 内容包含关键词加分
        keywords = ["经验", "方案", "服务", "质量", "保障"]
        keyword_count = sum(1 for kw in keywords if kw in content)
        confidence += min(keyword_count * 0.05, 0.2)
        
        return min(confidence, 1.0)


class BatchGenerator(BaseAgent):
    """
    批量生成器
    
    一次性生成所有应答（更高效）
    """
    
    name = "BatchGenerator"
    description = "批量生成应答内容"
    
    def __init__(self, model: str = "deepseek-chat"):
        super().__init__()
        self.model = model
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """批量生成"""
        
        scoring_criteria = state.get("scoring_criteria", [])
        search_results = state.get("search_results", {})
        
        if not scoring_criteria:
            return AgentResult(success=False, errors=["没有评分标准"])
        
        # 构建批量 prompt
        prompt = self._build_batch_prompt(scoring_criteria, search_results)
        
        # 调用 LLM
        content, tokens = self._call_llm(prompt)
        
        # 解析结果
        drafts = self._parse_response(content, scoring_criteria)
        
        return AgentResult(
            success=True,
            data={"drafts": drafts},
            tokens_used=tokens,
            logs=[f"批量生成 {len(drafts)} 个章节"]
        )
    
    def _build_batch_prompt(self, criteria: List[Dict], results: Dict) -> str:
        """构建批量 prompt"""
        items_text = "\n".join([
            f"- {c.get('item', '')} ({c.get('max_score', 0)}分)"
            for c in criteria[:10]
        ])
        
        return f"""请为以下评分项生成投标应答内容。

评分项列表：
{items_text}

要求：
1. 每个评分项生成一段应答（50-150字）
2. 针对评分标准，突出优势
3. 按以下格式输出：

【评分项名称】
应答内容...

【下一个评分项】
应答内容...
"""
    
    def _call_llm(self, prompt: str) -> tuple:
        """调用 LLM"""
        try:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent))
            from llm_gateway import llm_gateway
            
            response = llm_gateway.chat(prompt, model=self.model)
            tokens = len(prompt) // 4 + len(response) // 4
            
            return response, tokens
        except Exception as e:
            self.log(f"LLM 调用失败: {e}", level="error")
            return "", 0
    
    def _parse_response(self, content: str, criteria: List[Dict]) -> List[Dict]:
        """解析响应"""
        drafts = []
        
        # 简单解析（按【】分割）
        import re
        sections = re.split(r'【([^】]+)】', content)
        
        for i in range(1, len(sections), 2):
            if i + 1 < len(sections):
                title = sections[i].strip()
                text = sections[i + 1].strip()
                
                drafts.append({
                    "title": title,
                    "content": text,
                    "source_refs": [],
                    "risk_flags": [],
                    "confidence": 0.7,
                })
        
        return drafts