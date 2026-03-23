# tools/parser_tool.py
"""
解析工具：解析招标文件

功能：
- 解析PDF提取表格
- 提取评分标准
- 提取项目信息
"""

import os
from typing import Dict, Any, Optional, List

from .base import BaseTool, ToolResult, ToolStatus, registry


class ParserTool(BaseTool):
    """招标文件解析工具"""
    
    name = "parse_tender"
    description = "解析招标文件，提取评分标准和项目信息"
    
    input_schema = {
        "required": ["file_path"],
        "properties": {
            "file_path": {"type": "string", "description": "招标文件路径"},
            "extract_tables": {"type": "boolean", "description": "是否提取表格", "default": True},
            "extract_criteria": {"type": "boolean", "description": "是否提取评分标准", "default": True}
        }
    }
    
    output_schema = {
        "properties": {
            "project_name": {"type": "string"},
            "budget": {"type": "string"},
            "scoring_criteria": {"type": "array"},
            "tables": {"type": "array"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """解析招标文件"""
        file_path = input.get("file_path", "")
        extract_tables = input.get("extract_tables", True)
        extract_criteria = input.get("extract_criteria", True)
        
        if not file_path or not os.path.exists(file_path):
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"文件不存在: {file_path}"
            )
        
        try:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent))
            
            from parser.tender_parser import TenderParserV2
            
            parser = TenderParserV2()
            analysis = parser.parse(file_path)
            
            result_data = {
                "file_name": analysis.file_name,
                "total_pages": analysis.total_pages,
                "project_name": analysis.project_name,
                "budget": analysis.budget,
            }
            
            if extract_criteria:
                result_data["scoring_criteria"] = [
                    {
                        "category": c.category,
                        "item": c.item,
                        "max_score": c.max_score,
                        "description": c.description,
                        "page": c.page
                    }
                    for c in analysis.scoring_criteria
                ]
            
            if extract_tables:
                result_data["tables_count"] = len(analysis.raw_tables)
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data=result_data,
                metadata={
                    "criteria_count": len(analysis.scoring_criteria),
                    "tables_count": len(analysis.raw_tables)
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"解析失败: {str(e)}"
            )


class ExtractScoringTableTool(BaseTool):
    """提取评分标准表"""
    
    name = "extract_scoring_table"
    description = "从招标文件中提取评分标准表"
    
    input_schema = {
        "required": ["file_path"],
        "properties": {
            "file_path": {"type": "string"},
            "page_range": {"type": "array", "description": "页码范围 [start, end]"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """提取评分表"""
        file_path = input.get("file_path", "")
        
        if not file_path or not os.path.exists(file_path):
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"文件不存在: {file_path}"
            )
        
        try:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent))
            
            from parser.table_parser import TableParser
            
            parser = TableParser()
            
            # 提取表格
            tables = parser.extract_tables(file_path)
            
            # 识别评分表
            scoring_tables = parser.detect_scoring_table(tables)
            
            # 解析评分标准
            all_criteria = []
            for table_info in scoring_tables:
                criteria = parser.parse_scoring_criteria(
                    table_info['data'], 
                    table_info['page']
                )
                all_criteria.extend([
                    {
                        "category": c.category,
                        "item": c.item,
                        "max_score": c.max_score,
                        "description": c.description[:200] if c.description else "",
                        "page": c.page
                    }
                    for c in criteria
                ])
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "criteria": all_criteria,
                    "scoring_tables_count": len(scoring_tables),
                    "total_tables_count": len(tables)
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"提取失败: {str(e)}"
            )


# 注册工具
registry.register(ParserTool())
registry.register(ExtractScoringTableTool())