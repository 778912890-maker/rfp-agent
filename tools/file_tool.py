# tools/file_tool.py
"""
文件工具：文件操作

功能：
- 保存草稿
- 读取文件
- 生成Excel模板
"""

import os
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional

from .base import BaseTool, ToolResult, ToolStatus, registry


class SaveDraftTool(BaseTool):
    """保存草稿工具"""
    
    name = "save_draft"
    description = "保存应答草稿到文件"
    
    input_schema = {
        "required": ["content", "project_name"],
        "properties": {
            "content": {"type": "string", "description": "草稿内容"},
            "project_name": {"type": "string", "description": "项目名称"},
            "output_dir": {"type": "string", "description": "输出目录"},
            "format": {"type": "string", "description": "文件格式", "default": "md"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """保存草稿"""
        content = input.get("content", "")
        project_name = input.get("project_name", "draft")
        output_dir = input.get("output_dir", "./drafts")
        format = input.get("format", "md")
        
        if not content:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="草稿内容不能为空"
            )
        
        try:
            # 创建目录
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
            
            # 生成文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_name = "".join(c for c in project_name[:20] if c.isalnum() or c in "._- ")
            filename = f"{safe_name}_{timestamp}.{format}"
            filepath = output_path / filename
            
            # 写入文件
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(content)
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "file_path": str(filepath),
                    "file_name": filename,
                    "size_bytes": filepath.stat().st_size
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"保存失败: {str(e)}"
            )


class ReadFileTool(BaseTool):
    """读取文件工具"""
    
    name = "read_file"
    description = "读取文件内容"
    
    input_schema = {
        "required": ["file_path"],
        "properties": {
            "file_path": {"type": "string", "description": "文件路径"},
            "encoding": {"type": "string", "default": "utf-8"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """读取文件"""
        file_path = input.get("file_path", "")
        encoding = input.get("encoding", "utf-8")
        
        if not file_path:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="文件路径不能为空"
            )
        
        if not os.path.exists(file_path):
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"文件不存在: {file_path}"
            )
        
        try:
            with open(file_path, "r", encoding=encoding) as f:
                content = f.read()
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "content": content,
                    "file_path": file_path,
                    "size_bytes": len(content.encode(encoding))
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"读取失败: {str(e)}"
            )


class GenerateTemplateTool(BaseTool):
    """生成Excel模板工具"""
    
    name = "generate_template"
    description = "生成案例导入Excel模板"
    
    input_schema = {
        "properties": {
            "template_type": {"type": "string", "default": "case"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """生成模板"""
        template_type = input.get("template_type", "case")
        
        try:
            import xlsxwriter
            from io import BytesIO
            
            buffer = BytesIO()
            wb = xlsxwriter.Workbook(buffer, {'in_memory': True})
            ws = wb.add_worksheet('案例导入')
            
            # 样式
            header_format = wb.add_format({
                'bold': True,
                'bg_color': '#3B82F6',
                'font_color': 'white',
                'border': 1,
                'align': 'center'
            })
            cell_format = wb.add_format({'border': 1})
            
            # 表头
            headers = ["项目名称", "客户名称", "合同金额(万元)", "行业", "开始日期", 
                       "结束日期", "技术栈", "项目描述", "项目亮点", "团队规模"]
            
            for col, header in enumerate(headers):
                ws.write(0, col, header, header_format)
            
            # 示例数据
            sample_data = [
                ["智慧城市大数据平台", "某市政府", 500, "政府", "2023-01-01", "2023-12-31",
                 "Hadoop,Spark", "建设城市级大数据平台", "PB级处理", 15]
            ]
            
            for row_idx, row_data in enumerate(sample_data, 1):
                for col_idx, value in enumerate(row_data):
                    ws.write(row_idx, col_idx, value, cell_format)
            
            # 列宽
            ws.set_column('A:A', 20)
            ws.set_column('B:B', 15)
            ws.set_column('C:J', 12)
            
            wb.close()
            buffer.seek(0)
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "file_bytes": buffer.getvalue(),
                    "file_name": "案例导入模板.xlsx",
                    "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"生成失败: {str(e)}"
            )


class ListDraftsTool(BaseTool):
    """列出草稿文件"""
    
    name = "list_drafts"
    description = "列出所有已生成的草稿文件"
    
    input_schema = {
        "properties": {
            "draft_dir": {"type": "string", "default": "./drafts"},
            "limit": {"type": "integer", "default": 10}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """列出草稿"""
        draft_dir = input.get("draft_dir", "./drafts")
        limit = input.get("limit", 10)
        
        try:
            draft_path = Path(draft_dir)
            if not draft_path.exists():
                return ToolResult(
                    status=ToolStatus.SUCCESS,
                    data={"drafts": [], "count": 0}
                )
            
            files = sorted(
                draft_path.glob("*.md"),
                key=lambda x: x.stat().st_mtime,
                reverse=True
            )[:limit]
            
            drafts = []
            for f in files:
                drafts.append({
                    "file_name": f.name,
                    "file_path": str(f),
                    "size_kb": f.stat().st_size / 1024,
                    "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat()
                })
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={"drafts": drafts, "count": len(drafts)}
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"列出失败: {str(e)}"
            )


# 注册工具
registry.register(SaveDraftTool())
registry.register(ReadFileTool())
registry.register(GenerateTemplateTool())
registry.register(ListDraftsTool())