# agents/retriever.py
"""
知识检索 Agent

从知识库中检索相关内容：
- 历史案例
- 技术方案
- 公司资质
"""

from typing import Dict, Any, List, Optional
from .base import BaseAgent, AgentResult
from core.cache import search_knowledge_cached


class RetrieverAgent(BaseAgent):
    """
    知识检索 Agent
    
    职责：
    1. 根据评分项构建查询
    2. 从知识库检索相关内容
    3. 排序和过滤结果
    """
    
    name = "Retriever"
    description = "从知识库检索相关内容"
    version = "1.0.0"
    
    def __init__(self, company_id: str = "default", top_k: int = 5):
        super().__init__()
        self.company_id = company_id
        self.top_k = top_k
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """执行知识检索"""
        
        scoring_criteria = state.get("scoring_criteria", [])
        
        if not scoring_criteria:
            return AgentResult(
                success=True,
                data={"search_results": {}},
                warnings=["没有评分标准，跳过检索"]
            )
        
        self.log(f"开始检索 {len(scoring_criteria)} 个评分项")
        
        search_results = {}
        total_found = 0
        
        for item in scoring_criteria:
            item_name = item.get("item", "")
            query = self._build_query(item)
            
            # 使用缓存的检索
            results = search_knowledge_cached(
                query,
                self.company_id,
                self.top_k
            )
            
            search_results[item_name] = results
            total_found += len(results)
        
        self.log(f"检索完成，共找到 {total_found} 条相关内容")
        
        return AgentResult(
            success=True,
            data={
                "search_results": search_results,
                "total_retrieved": total_found,
            },
            logs=[f"✅ 检索完成: {len(scoring_criteria)} 项, {total_found} 条结果"]
        )
    
    def _build_query(self, item: Dict) -> str:
        """构建检索查询"""
        parts = []
        
        # 评分项名称
        if item.get("item"):
            parts.append(item["item"])
        
        # 描述中的关键词
        if item.get("keywords"):
            parts.extend(item["keywords"][:3])
        
        # 类别
        category = item.get("category", "")
        if category and category != "其他":
            parts.append(category)
        
        return " ".join(parts)


class SmartRetriever(BaseAgent):
    """
    智能检索器
    
    使用更智能的策略进行检索：
    - 查询扩展
    - 多轮检索
    - 结果合并
    """
    
    name = "SmartRetriever"
    description = "智能知识检索"
    
    def __init__(
        self,
        company_id: str = "default",
        top_k: int = 5,
        expand_query: bool = True
    ):
        super().__init__()
        self.company_id = company_id
        self.top_k = top_k
        self.expand_query = expand_query
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """执行智能检索"""
        
        query = state.get("query", "")
        
        if not query:
            return AgentResult(
                success=False,
                errors=["缺少查询内容"]
            )
        
        # 查询扩展
        expanded_queries = self._expand_query(query) if self.expand_query else [query]
        
        self.log(f"执行 {len(expanded_queries)} 个扩展查询")
        
        all_results = []
        for q in expanded_queries:
            results = search_knowledge_cached(q, self.company_id, self.top_k)
            all_results.extend(results)
        
        # 去重和排序
        deduped = self._deduplicate(all_results)
        ranked = self._rank_results(deduped, query)
        
        return AgentResult(
            success=True,
            data={
                "results": ranked[:self.top_k],
                "total_found": len(ranked),
            },
            logs=[f"找到 {len(ranked)} 条相关内容"]
        )
    
    def _expand_query(self, query: str) -> List[str]:
        """查询扩展"""
        expanded = [query]
        
        # 同义词扩展
        synonyms = {
            "方案": ["解决方案", "实施方案", "技术方案"],
            "经验": ["案例", "项目经历", "业绩"],
            "服务": ["售后服务", "技术支持", "运维服务"],
        }
        
        for key, values in synonyms.items():
            if key in query:
                for v in values[:2]:
                    expanded.append(query.replace(key, v))
        
        return expanded[:5]
    
    def _deduplicate(self, results: List[Dict]) -> List[Dict]:
        """去重"""
        seen = set()
        unique = []
        
        for r in results:
            text = r.get("text", "")[:100]
            if text not in seen:
                seen.add(text)
                unique.append(r)
        
        return unique
    
    def _rank_results(self, results: List[Dict], query: str) -> List[Dict]:
        """排序结果"""
        # 按距离排序（距离越小越相关）
        return sorted(results, key=lambda x: x.get("distance", 1.0))