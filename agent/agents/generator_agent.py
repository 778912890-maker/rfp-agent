# agent/agents/generator_agent.py
"""
生成 Agent：生成应答内容

职责：
- 解析招标文件
- 检索知识库
- 生成应答草稿
"""

import os
from typing import Dict, List
from .base_agent import BaseAgent, AgentContext, AgentResult, AgentStatus


class GeneratorAgent(BaseAgent):
    """
    生成 Agent
    
    输入：招标文件 + 知识库
    输出：应答草稿
    """
    
    name = "generator"
    description = "解析招标文件，生成应答内容"
    
    def run(self, context: AgentContext) -> AgentResult:
        """执行生成"""
        actions = {
            "parse_tender": self._action_parse_tender,
            "retrieve_knowledge": self._action_retrieve_knowledge,
            "generate_draft": self._action_generate_draft,
            "search_knowledge": self._action_search_knowledge,
        }
        
        # 获取当前步骤
        current_step = self._get_current_step(context)
        
        if not current_step:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                message="未找到执行步骤"
            )
        
        action = current_step.get("action", "generate_draft")
        handler = actions.get(action, self._action_generate_draft)
        
        return handler(context)
    
    def _get_current_step(self, context: AgentContext) -> Dict:
        """获取当前待执行的步骤"""
        for step in context.plan:
            if step.get("agent") == self.name and step.get("status") == "pending":
                return step
        return {}
    
    def _action_parse_tender(self, context: AgentContext) -> AgentResult:
        """解析招标文件"""
        file_path = context.file_path
        
        if not file_path or not os.path.exists(file_path):
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                message="文件不存在",
                errors=["file_path 为空或文件不存在"]
            )
        
        # 调用解析器
        from parser.tender_parser import TenderParserV2
        
        parser = TenderParserV2()
        analysis = parser.parse(file_path)
        
        # 更新上下文
        context.tender_info = {
            "file_name": analysis.file_name,
            "total_pages": analysis.total_pages,
            "project_name": analysis.project_name,
            "budget": analysis.budget
        }
        
        context.scoring_criteria = [
            {
                "id": f"crit_{i}",
                "category": c.category,
                "item": c.item,
                "max_score": c.max_score,
                "description": c.description
            }
            for i, c in enumerate(analysis.scoring_criteria)
        ]
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=context.tender_info,
            message=f"解析完成：{analysis.total_pages}页，{len(context.scoring_criteria)}条评分标准",
            metrics={
                "total_pages": analysis.total_pages,
                "criteria_count": len(context.scoring_criteria)
            }
        )
    
    def _action_retrieve_knowledge(self, context: AgentContext) -> AgentResult:
        """检索知识库"""
        from knowledge_base import ETLPipeline
        
        # 根据评分标准构建查询
        queries = []
        for criteria in context.scoring_criteria:
            queries.append(criteria.get("item", ""))
        
        # 检索
        pipeline = ETLPipeline(persist_dir="./chroma_db")
        
        all_results = []
        for query in queries[:5]:  # 最多检索5个
            results = pipeline.query(query, n_results=3)
            all_results.extend(results)
        
        # 去重
        seen = set()
        unique_results = []
        for r in all_results:
            chunk_id = r.get("chunk_id", "")
            if chunk_id not in seen:
                seen.add(chunk_id)
                unique_results.append({
                    "text": r.get("text", "")[:500],
                    "source": r.get("metadata", {}).get("source_file", ""),
                    "relevance": 1 - r.get("distance", 0)
                })
        
        context.relevant_cases = unique_results
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=unique_results,
            message=f"检索到 {len(unique_results)} 条相关内容",
            metrics={"results_count": len(unique_results)}
        )
    
    def _action_generate_draft(self, context: AgentContext) -> AgentResult:
        """生成应答草稿"""
        from tools import registry
        
        # 检查前置条件
        if not context.scoring_criteria:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                message="缺少评分标准，请先解析招标文件",
                errors=["scoring_criteria 为空"]
            )
        
        drafts = []
        api_calls = 0
        
        for criteria in context.scoring_criteria[:context.config.get("max_items", 10)]:
            # 构建知识库上下文
            kb_context = self._build_kb_context(context.relevant_cases, criteria)
            
            # 调用 LLM 生成
            result = registry.execute("llm_generate", {
                "prompt": self._build_prompt(criteria, kb_context),
                "model": context.config.get("model", "deepseek-chat"),
                "temperature": 0.7
            })
            
            if result.is_success:
                drafts.append({
                    "title": criteria.get("item", ""),
                    "category": criteria.get("category", ""),
                    "content": result.data.get("content", ""),
                    "max_score": criteria.get("max_score", 0)
                })
                api_calls += 1
            else:
                context.add_error(f"生成失败 [{criteria.get('item')}]: {result.error}")
        
        context.drafts = drafts
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=drafts,
            message=f"生成 {len(drafts)} 个应答章节",
            metrics={
                "drafts_count": len(drafts),
                "api_calls": api_calls
            }
        )
    
    def _action_search_knowledge(self, context: AgentContext) -> AgentResult:
        """搜索知识库"""
        from knowledge_base import ETLPipeline
        
        query = context.user_request
        
        pipeline = ETLPipeline(persist_dir="./chroma_db")
        results = pipeline.query(query, n_results=5)
        
        context.relevant_cases = [
            {
                "text": r.get("text", "")[:500],
                "source": r.get("metadata", {}).get("source_file", ""),
                "relevance": 1 - r.get("distance", 0)
            }
            for r in results
        ]
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=context.relevant_cases,
            message=f"找到 {len(results)} 条相关内容"
        )
    
    def _build_kb_context(self, cases: List[Dict], criteria: Dict) -> str:
        """构建知识库上下文"""
        if not cases:
            return ""
        
        # 筛选与当前评分项相关的案例
        relevant = []
        criteria_keywords = set(criteria.get("item", "").split())
        
        for case in cases[:5]:
            case_text = case.get("text", "")
            # 简单匹配
            if any(kw in case_text for kw in criteria_keywords):
                relevant.append(case_text[:300])
        
        return "\n\n".join(relevant) if relevant else cases[0].get("text", "")[:500]
    
    def _build_prompt(self, criteria: Dict, kb_context: str) -> str:
        """构建生成提示词"""
        return f"""# 任务
根据以下评分标准，撰写投标应答内容。

# 评分标准
- 评分项：{criteria.get('item', '')}
- 分值：{criteria.get('max_score', 0)} 分
- 评分依据：{criteria.get('description', '无')}

# 参考案例
{kb_context if kb_context else '无相关案例'}

# 要求
1. 内容要有针对性，突出我方优势
2. 包含具体的技术方案或实施细节
3. 语言专业、逻辑清晰
4. 字数控制在 500-800 字

# 输出
直接输出应答内容，不要有多余的格式。"""