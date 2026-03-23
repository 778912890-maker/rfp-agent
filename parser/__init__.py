# parser/__init__.py
"""
解析模块：PDF文档解析与结构化提取
"""

from .tender_parser import TenderParserV2
from .table_parser import TableParser

__all__ = ['TenderParserV2', 'TableParser']