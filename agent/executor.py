# agent/executor.py
"""
执行引擎：调度工具和工作流

职责：
- 根据意图执行对应操作
- 调用工具层
- 调用编排层工作流
- 返回执行结果
"""

import sys
from pathlib import Path
from typing import Dict, Any, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from agent.intent import Intent, RecognizedIntent
from agent.dialog import Session
from tools import registry
from orchestrator import RFPWorkflow


class Executor:
    """
    执行引擎
    
    根据识别出的意图，执行对应的操作
    """
    
    def __init__(self):
        self.workflow = RFPWorkflow()
    
    def execute(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """
        执行意图
        
        Args:
            intent: 识别出的意图
            session: 当前会话
        
        Returns:
            执行结果
        """
        handler = self._get_handler(intent.intent)
        
        if not handler:
            return {
                "success": False,
                "message": f"暂不支持该意图: {intent.intent.value}",
                "data": None
            }
        
        return handler(intent, session)
    
    def _get_handler(self, intent: Intent):
        """获取意图处理器"""
        handlers = {
            Intent.GENERATE_DRAFT: self._handle_generate_draft,
            Intent.ADD_CASE: self._handle_add_case,
            Intent.SEARCH_KNOWLEDGE: self._handle_search_knowledge,
            Intent.GET_STATS: self._handle_get_stats,
            Intent.LIST_CASES: self._handle_list_cases,
            Intent.GENERATE_TEMPLATE: self._handle_generate_template,
            Intent.HELP: self._handle_help,
        }
        return handlers.get(intent)
    
    def _handle_generate_draft(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """处理生成草稿意图"""
        file_path = intent.entities.get("file_path") or session.get_context("uploaded_file")
        
        if not file_path:
            return {
                "success": False,
                "message": "请先上传招标文件",
                "data": None
            }
        
        # 获取配置
        company_id = session.company_id
        enable_review = session.get_context("enable_review", False)
        max_items = session.get_context("max_items", 10)
        model = session.get_context("model", "deepseek-chat")
        
        # 执行工作流
        try:
            result = self.workflow.run(
                file_path=file_path,
                company_id=company_id,
                enable_review=enable_review,
                max_items=max_items,
                model=model
            )
            
            if result.get("error"):
                return {
                    "success": False,
                    "message": f"处理失败: {result['error']}",
                    "data": result
                }
            
            return {
                "success": True,
                "message": f"已生成 {len(result.get('drafts', []))} 个应答章节",
                "data": {
                    "project_name": result.get("project_name"),
                    "output_path": result.get("output_path"),
                    "review_path": result.get("review_path"),
                    "criteria_count": len(result.get("scoring_criteria", [])),
                    "draft_count": len(result.get("drafts", [])),
                    "api_calls": result.get("api_calls", 0)
                }
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"执行失败: {str(e)}",
                "data": None
            }
    
    def _handle_add_case(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """处理添加案例意图"""
        entities = intent.entities
        
        # 检查必需字段
        required = ["project_name", "client", "amount"]
        missing = [f for f in required if not entities.get(f)]
        
        if missing:
            return {
                "success": False,
                "message": f"请提供完整的案例信息，缺少: {', '.join(missing)}",
                "data": None
            }
        
        # 调用工具添加案例
        result = registry.execute("knowledge_add_case", {
            "project_name": entities["project_name"],
            "client": entities["client"],
            "contract_amount": float(entities["amount"]),
            "industry": entities.get("industry", ""),
            "description": entities.get("description", ""),
            "company_id": session.company_id
        })
        
        if result.is_success:
            return {
                "success": True,
                "message": f"案例已添加: {entities['project_name']}",
                "data": result.data
            }
        else:
            return {
                "success": False,
                "message": f"添加失败: {result.error}",
                "data": None
            }
    
    def _handle_search_knowledge(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """处理检索知识库意图"""
        # 从意图或上下文获取查询
        query = intent.entities.get("query") or intent.raw_text
        
        result = registry.execute("knowledge_search", {
            "query": query,
            "n_results": 5,
            "company_id": session.company_id
        })
        
        if result.is_success:
            results = result.data.get("results", [])
            
            if not results:
                return {
                    "success": True,
                    "message": "未找到相关内容",
                    "data": []
                }
            
            return {
                "success": True,
                "message": f"找到 {len(results)} 条相关内容",
                "data": results
            }
        else:
            return {
                "success": False,
                "message": f"检索失败: {result.error}",
                "data": None
            }
    
    def _handle_get_stats(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """处理获取统计意图"""
        result = registry.execute("knowledge_stats", {
            "company_id": session.company_id
        })
        
        if result.is_success:
            return {
                "success": True,
                "message": "知识库统计",
                "data": result.data
            }
        else:
            return {
                "success": False,
                "message": f"获取统计失败: {result.error}",
                "data": None
            }
    
    def _handle_list_cases(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """处理列出案例意图"""
        # TODO: 实现 list_cases 工具
        return {
            "success": True,
            "message": "案例列表功能开发中",
            "data": []
        }
    
    def _handle_generate_template(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """处理生成模板意图"""
        result = registry.execute("generate_template", {})
        
        if result.is_success:
            return {
                "success": True,
                "message": "模板已生成",
                "data": {
                    "file_name": result.data.get("file_name"),
                    "file_bytes": result.data.get("file_bytes")
                }
            }
        else:
            return {
                "success": False,
                "message": f"生成模板失败: {result.error}",
                "data": None
            }
    
    def _handle_help(
        self, 
        intent: RecognizedIntent, 
        session: Session
    ) -> Dict[str, Any]:
        """处理帮助意图"""
        help_text = """
# RFP智能应答Agent 使用帮助

## 支持的操作

### 1. 生成应答草稿
- 上传招标文件
- 系统自动解析评分标准
- 生成应答草稿

### 2. 管理案例
- 添加项目案例到知识库
- 导入Excel批量添加
- 检索相关案例

### 3. 查看统计
- 知识库统计信息
- API调用统计

## 使用示例

- "帮我处理这个招标文件"
- "我们做过智慧城市项目吗？"
- "添加案例：项目名称=智慧交通，客户=某市交通局，金额=500万元"
- "看看统计信息"

## 提示
- 添加更多案例可以提高应答质量
- 可启用专家审核获得更专业的建议
        """.strip()
        
        return {
            "success": True,
            "message": help_text,
            "data": None
        }