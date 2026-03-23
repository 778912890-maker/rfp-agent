# parser/table_detection/strategies.py
"""
表格检测策略

三种策略：
1. PyMuPDF - 标准PDF，快速准确
2. pdfplumber - 复杂表格
3. Table Detection - 扫描版PDF
"""

import os
import re
from typing import List, Optional, Dict

from .detector import (
    BaseStrategy, 
    DetectionResult, 
    TableBounds, 
    StrategyType
)


class PyMuPDFStrategy(BaseStrategy):
    """
    PyMuPDF 策略
    
    使用 PyMuPDF 的 find_tables() 方法
    - 最快
    - 适用于标准PDF
    - 准确率高
    """
    
    @property
    def strategy_type(self) -> StrategyType:
        return StrategyType.PYMUPDF
    
    @property
    def priority(self) -> int:
        return 1  # 最高优先级
    
    def can_handle(self, file_path: str, page_num: int = None) -> bool:
        """判断是否能处理"""
        if not file_path.endswith('.pdf'):
            return False
        
        # PyMuPDF 几乎可以处理所有PDF
        return True
    
    def detect(self, file_path: str, page_num: int = None) -> DetectionResult:
        """检测表格"""
        try:
            import fitz
            
            doc = fitz.open(file_path)
            all_tables = []
            all_bounds = []
            
            pages = [page_num] if page_num is not None else range(len(doc))
            
            for pn in pages:
                if pn >= len(doc):
                    continue
                    
                page = doc[pn]
                tables = page.find_tables()
                
                for table in tables.tables:
                    content = table.extract()
                    if content and len(content) >= 2:
                        # 清理数据
                        cleaned = self._clean_table(content)
                        all_tables.append(cleaned)
                        
                        # 获取边界
                        bbox = table.bbox
                        all_bounds.append(TableBounds(
                            page=pn + 1,
                            x0=bbox[0],
                            y0=bbox[1],
                            x1=bbox[2],
                            y1=bbox[3],
                            confidence=0.9
                        ))
            
            doc.close()
            
            if all_tables:
                return DetectionResult(
                    success=True,
                    tables=all_tables,
                    bounds=all_bounds,
                    strategy=self.strategy_type,
                    confidence=0.9
                )
            else:
                return DetectionResult(
                    success=False,
                    tables=[],
                    bounds=[],
                    strategy=self.strategy_type,
                    confidence=0.3,
                    error="未检测到表格"
                )
                
        except Exception as e:
            return DetectionResult(
                success=False,
                tables=[],
                bounds=[],
                strategy=self.strategy_type,
                confidence=0,
                error=str(e)
            )
    
    def _clean_table(self, table: List[List]) -> List[List[str]]:
        """清理表格数据"""
        cleaned = []
        for row in table:
            cleaned_row = []
            for cell in row:
                if cell is None:
                    cleaned_row.append('')
                else:
                    cell = str(cell).strip()
                    cell = re.sub(r'\n+', ' ', cell)
                    cleaned_row.append(cell)
            cleaned.append(cleaned_row)
        return cleaned


class PDFPlumberStrategy(BaseStrategy):
    """
    pdfplumber 策略
    
    使用 pdfplumber 提取表格
    - 适用于复杂表格
    - 处理合并单元格更好
    """
    
    @property
    def strategy_type(self) -> StrategyType:
        return StrategyType.PDFPLUMBER
    
    @property
    def priority(self) -> int:
        return 2  # 第二优先级
    
    def can_handle(self, file_path: str, page_num: int = None) -> bool:
        """判断是否能处理"""
        if not file_path.endswith('.pdf'):
            return False
        
        # 检查 pdfplumber 是否可用
        try:
            import pdfplumber
            return True
        except ImportError:
            return False
    
    def detect(self, file_path: str, page_num: int = None) -> DetectionResult:
        """检测表格"""
        try:
            import pdfplumber
            
            all_tables = []
            all_bounds = []
            
            with pdfplumber.open(file_path) as pdf:
                pages = [page_num] if page_num is not None else range(len(pdf.pages))
                
                for pn in pages:
                    if pn >= len(pdf.pages):
                        continue
                    
                    page = pdf.pages[pn]
                    tables = page.extract_tables()
                    
                    for table in tables:
                        if table and len(table) >= 2:
                            cleaned = self._clean_table(table)
                            all_tables.append(cleaned)
                            
                            # pdfplumber 不直接提供 bbox，使用页面尺寸估算
                            all_bounds.append(TableBounds(
                                page=pn + 1,
                                x0=0,
                                y0=0,
                                x1=page.width,
                                y1=page.height,
                                confidence=0.7
                            ))
            
            if all_tables:
                return DetectionResult(
                    success=True,
                    tables=all_tables,
                    bounds=all_bounds,
                    strategy=self.strategy_type,
                    confidence=0.75
                )
            else:
                return DetectionResult(
                    success=False,
                    tables=[],
                    bounds=[],
                    strategy=self.strategy_type,
                    confidence=0.2,
                    error="未检测到表格"
                )
                
        except ImportError:
            return DetectionResult(
                success=False,
                tables=[],
                bounds=[],
                strategy=self.strategy_type,
                confidence=0,
                error="pdfplumber 未安装"
            )
        except Exception as e:
            return DetectionResult(
                success=False,
                tables=[],
                bounds=[],
                strategy=self.strategy_type,
                confidence=0,
                error=str(e)
            )
    
    def _clean_table(self, table: List[List]) -> List[List[str]]:
        """清理表格数据"""
        cleaned = []
        for row in table:
            cleaned_row = []
            for cell in row:
                if cell is None:
                    cleaned_row.append('')
                else:
                    cell = str(cell).strip()
                    cell = re.sub(r'\s+', ' ', cell)
                    cleaned_row.append(cell)
            cleaned.append(cleaned_row)
        return cleaned


class TableDetectionStrategy(BaseStrategy):
    """
    表格检测策略（深度学习/规则）
    
    用于扫描版PDF：
    - 检测表格区域
    - 使用 OCR 提取文字
    - 重构表格结构
    """
    
    @property
    def strategy_type(self) -> StrategyType:
        return StrategyType.TABLE_DETECTION
    
    @property
    def priority(self) -> int:
        return 3  # 最低优先级（作为备选）
    
    def can_handle(self, file_path: str, page_num: int = None) -> bool:
        """判断是否能处理"""
        if not file_path.endswith('.pdf'):
            return False
        
        # 检查是否是扫描版PDF
        from .detector import is_scanned_pdf
        return is_scanned_pdf(file_path)
    
    def detect(self, file_path: str, page_num: int = None) -> DetectionResult:
        """检测表格（扫描版PDF）"""
        try:
            import fitz
            
            # 策略：将PDF页面转为图片，检测表格区域，OCR识别
            doc = fitz.open(file_path)
            
            all_tables = []
            all_bounds = []
            
            pages = [page_num] if page_num is not None else range(len(doc))
            
            for pn in pages:
                if pn >= len(doc):
                    continue
                
                page = doc[pn]
                
                # 1. 检测表格区域（简化版：基于线条检测）
                table_regions = self._detect_table_regions(page)
                
                # 2. 对每个区域进行OCR
                for region in table_regions:
                    # 裁剪区域
                    rect = fitz.Rect(region['x0'], region['y0'], region['x1'], region['y1'])
                    
                    # 尝试OCR
                    table_data = self._ocr_region(page, rect)
                    
                    if table_data:
                        all_tables.append(table_data)
                        all_bounds.append(TableBounds(
                            page=pn + 1,
                            x0=region['x0'],
                            y0=region['y0'],
                            x1=region['x1'],
                            y1=region['y1'],
                            confidence=region.get('confidence', 0.5)
                        ))
            
            doc.close()
            
            if all_tables:
                return DetectionResult(
                    success=True,
                    tables=all_tables,
                    bounds=all_bounds,
                    strategy=self.strategy_type,
                    confidence=0.6
                )
            else:
                return DetectionResult(
                    success=False,
                    tables=[],
                    bounds=[],
                    strategy=self.strategy_type,
                    confidence=0.1,
                    error="扫描版PDF未检测到表格"
                )
                
        except Exception as e:
            return DetectionResult(
                success=False,
                tables=[],
                bounds=[],
                strategy=self.strategy_type,
                confidence=0,
                error=str(e)
            )
    
    def _detect_table_regions(self, page) -> List[Dict]:
        """
        检测表格区域（基于图形元素）
        
        简化版：检测密集的线条/矩形区域
        """
        regions = []
        
        # 获取页面图形
        drawings = page.get_drawings()
        
        # 找出密集的线条区域
        # 简化实现：将整个页面作为一个区域
        # 实际应用中可使用 LayoutParser 或 YOLO
        
        if drawings:
            # 找边界
            x0 = min(d['rect'][0] for d in drawings)
            y0 = min(d['rect'][1] for d in drawings)
            x1 = max(d['rect'][2] for d in drawings)
            y1 = max(d['rect'][3] for d in drawings)
            
            regions.append({
                'x0': x0,
                'y0': y0,
                'x1': x1,
                'y1': y1,
                'confidence': 0.4
            })
        
        return regions
    
    def _ocr_region(self, page, rect) -> Optional[List[List[str]]]:
        """
        对区域进行OCR
        
        简化实现：尝试提取区域内文字
        实际应用中需要使用 Tesseract 或 PaddleOCR
        """
        try:
            # 从区域提取文字
            text = page.get_text("text", clip=rect)
            
            if not text.strip():
                return None
            
            # 简单处理：按行分割
            lines = text.strip().split('\n')
            
            # 尝试识别表格结构
            # 简化：假设每行是一个单元格
            table = [[line.strip()] for line in lines if line.strip()]
            
            return table if len(table) >= 2 else None
            
        except:
            return None


# ==================== 测试 ====================

def test_strategies():
    """测试策略"""
    print("=== 表格检测策略测试 ===")
    
    test_file = "../../sample_data/tenders/zhejiang_tender_2022.pdf"
    
    if not os.path.exists(test_file):
        print(f"测试文件不存在: {test_file}")
        return
    
    # 测试 PyMuPDF 策略
    print("\n1. PyMuPDF 策略:")
    strategy = PyMuPDFStrategy()
    result = strategy.detect(test_file)
    print(f"   成功: {result.success}")
    print(f"   表格数: {len(result.tables)}")
    print(f"   置信度: {result.confidence}")
    
    # 测试完整检测器
    print("\n2. 完整检测器:")
    from .detector import TableDetector
    detector = TableDetector()
    result, attempts = detector.detect_with_fallback(test_file)
    print(f"   最终策略: {result.strategy.value}")
    print(f"   尝试次数: {len(attempts)}")
    
    for i, a in enumerate(attempts):
        print(f"   [{i+1}] {a.strategy.value}: {a.confidence:.2f}")


if __name__ == "__main__":
    test_strategies()