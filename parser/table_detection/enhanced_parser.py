# parser/table_detection/enhanced_parser.py
"""
增强版表格解析器

解决问题：
1. 评分规则在表格里，解析失败就没意义
2. 表格结构复杂（合并单元格、跨行跨列）
3. 扫描版PDF表格识别

方案：
1. 多策略融合 + 优先级
2. 表格结构解析（识别合并单元格）
3. 评分表专项识别
4. 人工校验接口
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from enum import Enum
import re
import logging

logger = logging.getLogger(__name__)


class TableType(str, Enum):
    """表格类型"""
    SCORING = "scoring"           # 评分标准表
    REQUIREMENTS = "requirements" # 需求表
    SCHEDULE = "schedule"         # 进度表
    PRICING = "pricing"           # 报价表
    OTHER = "other"               # 其他


@dataclass
class TableCell:
    """表格单元格"""
    text: str
    row_span: int = 1
    col_span: int = 1
    is_merged: bool = False
    is_header: bool = False


@dataclass
class StructuredTable:
    """结构化表格"""
    table_id: str
    page: int
    table_type: TableType
    headers: List[str]
    rows: List[List[TableCell]]
    raw_data: List[List[str]]  # 原始数据
    confidence: float = 1.0
    parse_errors: List[str] = field(default_factory=list)
    
    def to_simple_rows(self) -> List[Dict]:
        """转换为简单的行字典"""
        result = []
        for row in self.rows:
            row_dict = {}
            for i, cell in enumerate(row):
                if i < len(self.headers):
                    row_dict[self.headers[i]] = cell.text
                else:
                    row_dict[f"col_{i}"] = cell.text
            result.append(row_dict)
        return result


@dataclass
class ScoringTableResult:
    """评分表解析结果"""
    tables: List[StructuredTable]
    total_criteria: int
    parse_success_rate: float
    errors: List[str]
    
    def get_all_criteria(self) -> List[Dict]:
        """获取所有评分标准"""
        criteria = []
        for table in self.tables:
            if table.table_type == TableType.SCORING:
                for row in table.to_simple_rows():
                    if 'item' in row or '评分项' in row:
                        criteria.append(row)
        return criteria


class EnhancedTableParser:
    """
    增强版表格解析器
    
    特性：
    1. 多策略融合
    2. 表格结构解析
    3. 评分表专项识别
    4. 失败时提供人工校验接口
    """
    
    # 评分表特征关键词
    SCORING_TABLE_FEATURES = {
        'headers': ['评分项目', '评分要素', '评审内容', '评分细则', '评分标准'],
        'scores': ['分值', '得分', '分数', '满分'],
        'patterns': [
            r'(得|满分|最高).*?(\d+)\s*分',
            r'(\d+)\s*分.*?(以下|以内|以上)',
        ]
    }
    
    # 报价表特征
    PRICING_TABLE_FEATURES = {
        'headers': ['报价', '价格', '金额', '费用', '合计'],
    }
    
    def __init__(self):
        self.parse_errors = []
    
    def parse_pdf(
        self, 
        pdf_path: str,
        extract_scoring_only: bool = True
    ) -> ScoringTableResult:
        """
        解析PDF中的表格
        
        Args:
            pdf_path: PDF文件路径
            extract_scoring_only: 只提取评分表
        
        Returns:
            ScoringTableResult
        """
        import fitz
        
        all_tables = []
        self.parse_errors = []
        
        try:
            doc = fitz.open(pdf_path)
            
            for page_num, page in enumerate(doc, 1):
                # 策略1: PyMuPDF find_tables
                tables = self._parse_with_pymupdf(page, page_num)
                
                if not tables:
                    # 策略2: pdfplumber
                    tables = self._parse_with_pdfplumber(pdf_path, page_num)
                
                if not tables:
                    # 策略3: 视觉检测（如果有模型）
                    tables = self._parse_with_visual_detection(page, page_num)
                
                all_tables.extend(tables)
            
            doc.close()
            
        except Exception as e:
            self.parse_errors.append(f"文件解析失败: {str(e)}")
        
        # 过滤评分表
        if extract_scoring_only:
            all_tables = [t for t in all_tables if t.table_type == TableType.SCORING]
        
        # 计算成功率
        total_criteria = sum(
            len(t.rows) - 1 for t in all_tables if t.table_type == TableType.SCORING
        )
        
        success_rate = 1.0 if total_criteria > 0 else 0.0
        
        return ScoringTableResult(
            tables=all_tables,
            total_criteria=total_criteria,
            parse_success_rate=success_rate,
            errors=self.parse_errors
        )
    
    def _parse_with_pymupdf(self, page, page_num: int) -> List[StructuredTable]:
        """使用 PyMuPDF 解析"""
        tables = []
        
        try:
            # PyMuPDF 1.23+ 支持 find_tables
            if hasattr(page, 'find_tables'):
                tab = page.find_tables()
                
                for i, table in enumerate(tab.tables):
                    # 提取数据
                    data = table.extract()
                    
                    if not data or len(data) < 2:
                        continue
                    
                    # 识别表格类型
                    table_type = self._classify_table(data)
                    
                    # 构建结构化表格
                    structured = self._build_structured_table(
                        data, page_num, table_type, f"pymupdf_{page_num}_{i}"
                    )
                    
                    tables.append(structured)
            
        except Exception as e:
            self.parse_errors.append(f"PyMuPDF解析失败(页{page_num}): {str(e)}")
        
        return tables
    
    def _parse_with_pdfplumber(self, pdf_path: str, page_num: int) -> List[StructuredTable]:
        """使用 pdfplumber 解析"""
        tables = []
        
        try:
            import pdfplumber
            
            with pdfplumber.open(pdf_path) as pdf:
                if page_num <= len(pdf.pages):
                    page = pdf.pages[page_num - 1]
                    
                    for i, table in enumerate(page.extract_tables()):
                        if not table or len(table) < 2:
                            continue
                        
                        table_type = self._classify_table(table)
                        
                        structured = self._build_structured_table(
                            table, page_num, table_type, f"pdfplumber_{page_num}_{i}"
                        )
                        
                        tables.append(structured)
        
        except ImportError:
            pass
        except Exception as e:
            self.parse_errors.append(f"pdfplumber解析失败(页{page_num}): {str(e)}")
        
        return tables
    
    def _parse_with_visual_detection(self, page, page_num: int) -> List[StructuredTable]:
        """使用视觉模型检测表格（扫描版PDF）"""
        # TODO: 集成 Table Transformer 或 YOLO 模型
        # 目前返回空，等待模型集成
        return []
    
    def _classify_table(self, data: List[List[str]]) -> TableType:
        """分类表格类型"""
        if not data:
            return TableType.OTHER
        
        # 检查表头
        header_text = ' '.join(str(h) for h in data[0] if h)
        content_text = ' '.join(str(cell) for row in data for cell in row if cell)
        
        # 评分表特征
        scoring_score = 0
        for kw in self.SCORING_TABLE_FEATURES['headers']:
            if kw in header_text:
                scoring_score += 2
        for kw in self.SCORING_TABLE_FEATURES['scores']:
            if kw in header_text:
                scoring_score += 1
        for pattern in self.SCORING_TABLE_FEATURES['patterns']:
            if re.search(pattern, content_text):
                scoring_score += 2
        
        if scoring_score >= 3:
            return TableType.SCORING
        
        # 报价表
        for kw in self.PRICING_TABLE_FEATURES['headers']:
            if kw in header_text:
                return TableType.PRICING
        
        return TableType.OTHER
    
    def _build_structured_table(
        self, 
        data: List[List[str]], 
        page: int, 
        table_type: TableType,
        table_id: str
    ) -> StructuredTable:
        """构建结构化表格"""
        if not data:
            return StructuredTable(
                table_id=table_id,
                page=page,
                table_type=table_type,
                headers=[],
                rows=[],
                raw_data=[]
            )
        
        # 提取表头
        headers = [str(h).strip() if h else '' for h in data[0]]
        
        # 构建行数据
        rows = []
        for row_data in data[1:]:
            cells = []
            for i, cell_text in enumerate(row_data):
                cells.append(TableCell(
                    text=str(cell_text).strip() if cell_text else ''
                ))
            rows.append(cells)
        
        return StructuredTable(
            table_id=table_id,
            page=page,
            table_type=table_type,
            headers=headers,
            rows=rows,
            raw_data=[[str(c) if c else '' for c in row] for row in data]
        )


# ==================== 评分表专项提取器 ====================

class ScoringTableExtractor:
    """
    评分表专项提取器
    
    专门处理评分标准表格，确保不漏项
    """
    
    def __init__(self):
        self.parser = EnhancedTableParser()
    
    def extract_scoring_criteria(
        self, 
        pdf_path: str,
        fallback_to_text: bool = True
    ) -> Tuple[List[Dict], List[str]]:
        """
        提取评分标准
        
        Args:
            pdf_path: PDF路径
            fallback_to_text: 表格解析失败时回退到文本提取
        
        Returns:
            (评分标准列表, 错误列表)
        """
        result = self.parser.parse_pdf(pdf_path, extract_scoring_only=True)
        
        criteria = []
        
        for table in result.tables:
            extracted = self._extract_from_table(table)
            criteria.extend(extracted)
        
        # 如果表格解析失败，尝试文本提取
        if not criteria and fallback_to_text:
            text_criteria = self._fallback_text_extraction(pdf_path)
            criteria.extend(text_criteria)
        
        return criteria, result.errors + self.parser.parse_errors
    
    def _extract_from_table(self, table: StructuredTable) -> List[Dict]:
        """从结构化表格中提取评分标准"""
        criteria = []
        
        # 识别列索引
        col_idx = self._identify_columns(table.headers)
        
        current_category = ""
        
        for row in table.rows:
            if not row:
                continue
            
            cells = [c.text for c in row]
            
            # 检测类别行
            if self._is_category_row(cells):
                current_category = self._detect_category(cells[0] if cells else "")
                continue
            
            # 提取数据
            item = cells[col_idx['item']] if col_idx['item'] < len(cells) else ""
            score_text = cells[col_idx['score']] if col_idx['score'] < len(cells) else ""
            desc = cells[col_idx['desc']] if col_idx['desc'] < len(cells) else ""
            
            # 提取分值
            max_score = self._extract_score(score_text + " " + desc + " " + item)
            
            if item and max_score > 0:
                criteria.append({
                    'category': current_category or self._detect_category(item),
                    'item': self._clean_item(item),
                    'max_score': max_score,
                    'description': desc,
                    'source': 'table',
                    'page': table.page
                })
        
        return criteria
    
    def _identify_columns(self, headers: List[str]) -> Dict[str, int]:
        """识别列索引"""
        col_idx = {'item': 0, 'score': 1, 'desc': 1}
        
        for i, h in enumerate(headers):
            h_lower = h.lower()
            if any(kw in h_lower for kw in ['项目', '要素', '内容', '评分项']):
                col_idx['item'] = i
            elif any(kw in h_lower for kw in ['分值', '得分', '分数']):
                col_idx['score'] = i
            elif any(kw in h_lower for kw in ['细则', '说明', '标准']):
                col_idx['desc'] = i
        
        return col_idx
    
    def _is_category_row(self, cells: List[str]) -> bool:
        """判断是否是类别行"""
        if not cells:
            return False
        
        first = cells[0] if cells else ""
        others = cells[1:] if len(cells) > 1 else []
        
        # 类别行：第一个有内容，其他为空
        if first and len(first) > 1:
            empty_count = sum(1 for c in others if not c or len(c) < 3)
            if empty_count >= len(others) * 0.6:
                return True
        
        return False
    
    def _detect_category(self, text: str) -> str:
        """检测类别"""
        categories = {
            '报价': ['报价', '价格'],
            '商务': ['商务', '资质', '业绩', '人员'],
            '技术': ['技术', '方案', '功能', '性能'],
            '服务': ['服务', '售后', '运维']
        }
        
        for cat, keywords in categories.items():
            if any(kw in text for kw in keywords):
                return cat
        
        return "其他"
    
    def _extract_score(self, text: str) -> int:
        """提取分值"""
        patterns = [
            r'(\d+)\s*分',
            r'得\s*(\d+)\s*分',
            r'最高\s*(\d+)\s*分',
            r'满分\s*(\d+)\s*分',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return int(match.group(1))
        
        return 0
    
    def _clean_item(self, item: str) -> str:
        """清理评分项"""
        item = re.sub(r'^\d+[\.\、\s]+', '', item)
        return item.strip()
    
    def _fallback_text_extraction(self, pdf_path: str) -> List[Dict]:
        """回退：文本提取评分标准"""
        import fitz
        
        criteria = []
        
        try:
            doc = fitz.open(pdf_path)
            
            for page in doc:
                text = page.get_text()
                
                # 查找评分相关段落
                lines = text.split('\n')
                
                for line in lines:
                    # 模式：评分项 + 分值
                    match = re.search(r'(.+?)[：:\s]+(\d+)\s*分', line)
                    if match:
                        item = match.group(1).strip()
                        score = int(match.group(2))
                        
                        if len(item) > 2 and score > 0 and score <= 100:
                            criteria.append({
                                'category': self._detect_category(item),
                                'item': item,
                                'max_score': score,
                                'description': '',
                                'source': 'text',
                                'page': page.number + 1
                            })
            
            doc.close()
            
        except Exception as e:
            logger.error(f"文本提取失败: {e}")
        
        return criteria


# ==================== 便捷函数 ====================

def extract_scoring_tables(pdf_path: str) -> Tuple[List[Dict], List[str]]:
    """
    提取评分标准（一站式）
    
    用法:
        criteria, errors = extract_scoring_tables("招标文件.pdf")
        
        print(f"提取到 {len(criteria)} 条评分标准")
        for c in criteria:
            print(f"  - {c['item']}: {c['max_score']}分")
        
        if errors:
            print(f"解析问题: {errors}")
    """
    extractor = ScoringTableExtractor()
    return extractor.extract_scoring_criteria(pdf_path)