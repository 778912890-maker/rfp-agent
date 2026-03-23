# tools/knowledge_tool.py
"""
知识库工具：检索公司知识库

功能：
- 搜索案例
- 搜索资质
- 搜索员工
"""

import os
from typing import Dict, Any, Optional, List

from .base import BaseTool, ToolResult, ToolStatus, registry


class KnowledgeTool(BaseTool):
    """知识库检索工具"""
    
    name = "knowledge_search"
    description = "从公司知识库检索相关内容"
    
    input_schema = {
        "required": ["query"],
        "properties": {
            "query": {"type": "string", "description": "检索查询"},
            "n_results": {"type": "integer", "description": "返回结果数量", "default": 5},
            "company_id": {"type": "string", "description": "公司ID"}
        }
    }
    
    output_schema = {
        "properties": {
            "results": {"type": "array", "description": "检索结果列表"}
        }
    }
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self._kb = None
    
    def _get_kb(self, company_id: str = "default"):
        """获取知识库实例"""
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).parent.parent))
        
        from company_knowledge import CompanyKnowledgeBase
        
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
        return CompanyKnowledgeBase(company_id)
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """执行检索"""
        query = input.get("query", "")
        n_results = input.get("n_results", 5)
        company_id = input.get("company_id", self.config.get("company_id", "default"))
        
        if not query:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="查询内容不能为空"
            )
        
        try:
            kb = self._get_kb(company_id)
            results = kb.search(query, n_results=n_results)
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "results": results,
                    "query": query,
                    "count": len(results)
                },
                metadata={
                    "company_id": company_id,
                    "n_results": n_results
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"检索失败: {str(e)}"
            )


class KnowledgeAddCaseTool(BaseTool):
    """添加案例到知识库"""
    
    name = "knowledge_add_case"
    description = "添加项目案例到公司知识库"
    
    input_schema = {
        "required": ["project_name", "client", "contract_amount"],
        "properties": {
            "project_name": {"type": "string"},
            "client": {"type": "string"},
            "contract_amount": {"type": "number"},
            "industry": {"type": "string"},
            "tech_stack": {"type": "array"},
            "description": {"type": "string"},
            "highlights": {"type": "array"},
            "team_size": {"type": "integer"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """添加案例"""
        try:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent))
            
            from company_knowledge import CompanyKnowledgeBase, CompanyCase
            
            company_id = input.get("company_id", "default")
            kb = CompanyKnowledgeBase(company_id)
            
            case = CompanyCase(
                project_name=input["project_name"],
                client=input["client"],
                contract_amount=input["contract_amount"],
                industry=input.get("industry", ""),
                tech_stack=input.get("tech_stack", []),
                description=input.get("description", ""),
                highlights=input.get("highlights", []),
                team_size=input.get("team_size", 0)
            )
            
            case_id = kb.add_case(case)
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={"case_id": case_id, "project_name": case.project_name}
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"添加案例失败: {str(e)}"
            )


class KnowledgeStatsTool(BaseTool):
    """获取知识库统计"""
    
    name = "knowledge_stats"
    description = "获取公司知识库统计信息"
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """获取统计"""
        try:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent))
            
            from company_knowledge import CompanyKnowledgeBase
            
            company_id = input.get("company_id", "default")
            kb = CompanyKnowledgeBase(company_id)
            stats = kb.stats()
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data=stats
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"获取统计失败: {str(e)}"
            )


# 注册工具
registry.register(KnowledgeTool())
registry.register(KnowledgeAddCaseTool())
registry.register(KnowledgeStatsTool())