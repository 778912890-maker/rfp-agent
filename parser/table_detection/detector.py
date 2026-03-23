# parser/table_detection/detector.py
"""
表格检测器：多策略分层检测

优先级：
1. PyMuPDF find_tables() - 快速、准确，适用标准PDF
2. pdfplumber - 处理复杂表格
3. Table Detection - 处理扫描版PDF
"""

import os
import re
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class StrategyType(Enum):
    """策略类型"""
    PYMUPDF = "pymupdf"
    PDFPLUMBER = "pdfplumber"
    TABLE_DETECTION = "table_detection"


@dataclass
class TableBounds:
    """表格边界"""
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float = 1.0
    
    def to_dict(self) -> Dict:
        return {
            "page": self.page,
            "bbox": [self.x0, self.y0, self.x1, self.y1],
            "confidence": self.confidence
        }


@dataclass
class DetectionResult:
    """检测结果"""
    success: bool
    tables: List[List[List[str]]]  # 表格数据
    bounds: List[TableBounds]       # 表格边界
    strategy: StrategyType          # 使用的策略
    confidence: float               # 置信度
    error: Optional[str] = None
    
    def is_reliable(self) -> bool:
        """判断结果是否可靠"""
        return self.success and self.confidence >= 0.7


class BaseStrategy(ABC):
    """策略基类"""
    
    @property
    @abstractmethod
    def strategy_type(self) -> StrategyType:
        """策略类型"""
        pass
    
    @property
    @abstractmethod
    def priority(self) -> int:
        """优先级（数字越小优先级越高）"""
        pass
    
    @abstractmethod
    def can_handle(self, file_path: str, page_num: int = None) -> bool:
        """判断是否能处理该文件"""
        pass
    
    @abstractmethod
    def detect(self, file_path: str, page_num: int = None) -> DetectionResult:
        """检测表格"""
        pass


class TableDetector:
    """
    表格检测器
    
    按优先级尝试不同策略，直到找到可靠结果
    """
    
    def __init__(self, strategies: List[BaseStrategy] = None):
        """
        初始化检测器
        
        Args:
            strategies: 策略列表（按优先级排序）
        """
        if strategies is None:
            from .strategies import PyMuPDFStrategy, PDFPlumberStrategy, TableDetectionStrategy
            strategies = [
                PyMuPDFStrategy(),
                PDFPlumberStrategy(),
                TableDetectionStrategy()
            ]
        
        # 按优先级排序
        self.strategies = sorted(strategies, key=lambda s: s.priority)
    
    def detect_tables(
        self, 
        file_path: str,
        page_num: int = None,
        min_confidence: float = 0.5
    ) -> DetectionResult:
        """
        检测表格
        
        按优先级尝试策略，返回第一个可靠结果
        
        Args:
            file_path: PDF文件路径
            page_num: 页码（None表示全部）
            min_confidence: 最低置信度
        
        Returns:
            检测结果
        """
        if not os.path.exists(file_path):
            return DetectionResult(
                success=False,
                tables=[],
                bounds=[],
                strategy=StrategyType.PYMUPDF,
                confidence=0,
                error=f"文件不存在: {file_path}"
            )
        
        # 按优先级尝试
        for strategy in self.strategies:
            if not strategy.can_handle(file_path, page_num):
                continue
            
            result = strategy.detect(file_path, page_num)
            
            # 如果结果可靠，直接返回
            if result.is_reliable():
                return result
            
            # 如果结果不可靠但有一定置信度，记录备用
            if result.confidence >= min_confidence:
                return result
        
        # 所有策略都失败
        return DetectionResult(
            success=False,
            tables=[],
            bounds=[],
            strategy=StrategyType.PYMUPDF,
            confidence=0,
            error="所有策略都无法检测到表格"
        )
    
    def detect_with_fallback(
        self,
        file_path: str,
        page_num: int = None
    ) -> Tuple[DetectionResult, List[DetectionResult]]:
        """
        检测表格（带回退详情）
        
        返回最终结果和所有尝试的结果
        """
        attempts = []
        
        for strategy in self.strategies:
            if not strategy.can_handle(file_path, page_num):
                continue
            
            result = strategy.detect(file_path, page_num)
            attempts.append(result)
            
            if result.is_reliable():
                return result, attempts
        
        # 返回最后一个结果（即使不可靠）
        if attempts:
            return attempts[-1], attempts
        
        return DetectionResult(
            success=False,
            tables=[],
            bounds=[],
            strategy=StrategyType.PYMUPDF,
            confidence=0,
            error="无可用策略"
        ), attempts


def is_scanned_pdf(file_path: str) -> bool:
    """
    判断是否是扫描版PDF
    
    扫描版特征：
    - 每页主要是图片
    - 文字提取结果很少
    """
    try:
        import fitz
        
        doc = fitz.open(file_path)
        
        text_ratio = 0
        for page in doc:
            text = page.get_text()
            # 文字密度
            if len(text.strip()) < 100:  # 每页少于100字符
                text_ratio += 1
        
        doc.close()
        
        # 超过50%的页面文字很少，判断为扫描版
        return text_ratio / max(len(doc), 1) > 0.5
        
    except:
        return False


def get_pdf_info(file_path: str) -> Dict[str, Any]:
    """获取PDF信息"""
    try:
        import fitz
        
        doc = fitz.open(file_path)
        
        info = {
            "page_count": len(doc),
            "has_text": False,
            "has_images": False,
            "text_pages": 0,
            "image_pages": 0
        }
        
        for page in doc:
            text = page.get_text().strip()
            images = page.get_images()
            
            if len(text) > 100:
                info["text_pages"] += 1
                info["has_text"] = True
            
            if images:
                info["image_pages"] += 1
                info["has_images"] = True
        
        doc.close()
        
        info["is_scanned"] = info["image_pages"] > info["text_pages"]
        
        return info
        
    except Exception as e:
        return {
            "page_count": 0,
            "error": str(e)
        }