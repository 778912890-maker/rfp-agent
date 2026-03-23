# parser/table_parser.py
"""
表格解析器：多策略表格检测与解析

策略优先级：
1. PyMuPDF find_tables() - 标准PDF表格
2. pdfplumber - 复杂表格
3. Table Detection - 扫描版PDF
"""

import re
from typing import List, Dict, Optional
from dataclasses import dataclass

# 导入多策略检测器
from .table_detection import TableDetector, DetectionResult


@dataclass
class ScoringCriteria:
    """评分标准"""
    category: str           # 类别：报价/商务/技术/服务
    item: str               # 评分项名称
    max_score: int          # 最高分值
    description: str        # 评分说明
    keywords: List[str] = None
    page: int = 0           # 所在页码
    
    def __post_init__(self):
        if self.keywords is None:
            self.keywords = []


class TableParser:
    """
    表格解析器
    
    使用多策略检测表格，自动选择最佳方法
    """
    
    # 评分类别关键词
    CATEGORY_KEYWORDS = {
        '报价': ['报价', '价格', '投标报价'],
        '商务': ['商务', '资质', '业绩', '人员', '证书', '资信'],
        '技术': ['技术', '方案', '功能', '性能', '架构', '建设方案'],
        '服务': ['服务', '售后', '运维', '培训']
    }
    
    # 评分表表头关键词
    SCORING_HEADER_KEYWORDS = ['评分项目', '评分细则', '分值', '评分要素', '评审内容']
    
    def __init__(self, prefer_strategy: str = "auto"):
        """
        初始化解析器
        
        Args:
            prefer_strategy: 首选策略 (auto/pymupdf/pdfplumber/table_detection)
        """
        self.detector = TableDetector()
        self.prefer_strategy = prefer_strategy
    
    def extract_tables(self, pdf_path: str) -> List[Dict]:
        """
        从 PDF 提取所有表格（多策略）
        
        Returns:
            表格列表，每个表格包含 page 和 data
        """
        # 使用多策略检测器
        result: DetectionResult = self.detector.detect_tables(pdf_path)
        
        tables = []
        for i, table_data in enumerate(result.tables):
            tables.append({
                'page': result.bounds[i].page if i < len(result.bounds) else 0,
                'data': table_data,
                'strategy': result.strategy.value,
                'confidence': result.bounds[i].confidence if i < len(result.bounds) else result.confidence
            })
        
        return tables
    
    def _clean_table(self, table: List[List]) -> List[List[str]]:
        """清理表格数据"""
        cleaned = []
        for row in table:
            cleaned_row = []
            for cell in row:
                if cell is None:
                    cleaned_row.append('')
                else:
                    # 清理
                    cell = str(cell).strip()
                    cell = re.sub(r'\n+', ' ', cell)  # 换行转空格
                    cell = re.sub(r'\s+', ' ', cell)
                    cleaned_row.append(cell)
            cleaned.append(cleaned_row)
        return cleaned
    
    def detect_scoring_table(self, tables: List[Dict]) -> List[Dict]:
        """
        识别评分标准表格
        
        评分表特征：
        - 表头包含"评分项"、"分值"等关键词
        - 或内容中包含"得X分"模式
        """
        scoring_tables = []
        
        for table_info in tables:
            table = table_info['data']
            if not table or len(table) < 2:
                continue
            
            # 检查表头
            header = table[0] if table else []
            header_text = ' '.join(str(h) for h in header)
            
            # 评分表特征
            is_scoring = any(kw in header_text for kw in self.SCORING_HEADER_KEYWORDS)
            
            # 或者检查内容
            if not is_scoring:
                content = ' '.join(str(cell) for row in table for cell in row)
                # 检查是否有评分模式
                is_scoring = bool(re.search(r'(得|满分|最高).*\d+\s*分', content))
            
            if is_scoring:
                scoring_tables.append(table_info)
        
        return scoring_tables
    
    def parse_scoring_criteria(self, table_data: List[List[str]], page: int = 0) -> List[ScoringCriteria]:
        """
        解析评分标准表格
        
        Args:
            table_data: 表格数据（二维数组）
            page: 页码
        
        Returns:
            评分标准列表
        """
        if not table_data or len(table_data) < 2:
            return []
        
        criteria = []
        header = table_data[0]
        
        # 识别列索引
        col_idx = self._identify_columns(header)
        
        # 当前类别（用于跨行类别）
        current_category = ""
        
        for row in table_data[1:]:
            if not row or all(not cell for cell in row):
                continue
            
            # 检测类别行
            first_cell = row[0] if row else ''
            if self._is_category_row(row):
                current_category = self._detect_category(first_cell)
                continue
            
            # 提取数据
            item = row[col_idx['item']] if col_idx['item'] < len(row) else ''
            score_text = row[col_idx['score']] if col_idx['score'] < len(row) else ''
            description = row[col_idx['desc']] if col_idx['desc'] < len(row) else ''
            
            # 提取分值
            max_score = self._extract_score(score_text or description or item)
            
            if item and max_score > 0:
                category = current_category or self._detect_category(' '.join(row))
                
                # 清理评分项名称
                item = self._clean_item_name(item)
                
                criteria.append(ScoringCriteria(
                    category=category,
                    item=item,
                    max_score=max_score,
                    description=description or score_text,
                    keywords=self._extract_keywords(item),
                    page=page
                ))
        
        return criteria
    
    def _identify_columns(self, header: List[str]) -> Dict[str, int]:
        """识别各列的索引"""
        col_idx = {
            'item': 0,
            'score': 1,
            'desc': 1  # 默认第二列
        }
        
        for idx, h in enumerate(header):
            h_lower = str(h).lower()
            if any(kw in h_lower for kw in ['评分项目', '评分要素', '项目', '内容']):
                col_idx['item'] = idx
            elif any(kw in h_lower for kw in ['分值', '得分', '分数']):
                col_idx['score'] = idx
            elif any(kw in h_lower for kw in ['评分细则', '说明', '备注']):
                col_idx['desc'] = idx
        
        return col_idx
    
    def _is_category_row(self, row: List[str]) -> bool:
        """判断是否是类别行"""
        if not row:
            return False
        
        # 类别行特征：第一个单元格有内容，其他基本为空
        first_cell = row[0] if row else ''
        other_cells = row[1:] if len(row) > 1 else []
        
        if first_cell and len(first_cell) > 1:
            empty_count = sum(1 for c in other_cells if not c or len(c) < 3)
            if empty_count >= len(other_cells) * 0.7:
                return True
        
        return False
    
    def _detect_category(self, text: str) -> str:
        """检测评分类别"""
        for category, keywords in self.CATEGORY_KEYWORDS.items():
            if any(kw in text for kw in keywords):
                return category
        return "其他"
    
    def _extract_score(self, text: str) -> int:
        """从文本中提取分值"""
        if not text:
            return 0
        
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
    
    def _clean_item_name(self, item: str) -> str:
        """清理评分项名称"""
        # 移除序号
        item = re.sub(r'^\d+[\.\、\s]+', '', item)
        # 移除多余空白
        item = re.sub(r'\s+', '', item)
        return item.strip()
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        stopwords = {'的', '及', '与', '或', '等', '应', '须', '必须', '能够', '可以', '提供'}
        words = re.findall(r'[\u4e00-\u9fff]{2,}', text)
        return [w for w in words if w not in stopwords and len(w) >= 2][:5]


# ==================== 测试 ====================

def test_table_parser():
    """测试表格解析"""
    parser = TableParser()
    
    test_file = "../sample_data/tenders/zhejiang_tender_2022.pdf"
    
    import os
    if os.path.exists(test_file):
        print(f"解析文件: {test_file}")
        
        # 提取表格
        tables = parser.extract_tables(test_file)
        print(f"找到 {len(tables)} 个表格")
        
        # 识别评分表
        scoring_tables = parser.detect_scoring_table(tables)
        print(f"其中 {len(scoring_tables)} 个是评分表")
        
        # 解析评分标准
        all_criteria = []
        for table_info in scoring_tables:
            criteria = parser.parse_scoring_criteria(table_info['data'], table_info['page'])
            all_criteria.extend(criteria)
        
        print(f"\n解析出 {len(all_criteria)} 条评分标准:")
        for c in all_criteria[:15]:
            print(f"  - [{c.category}] {c.item}: {c.max_score}分 (第{c.page}页)")
    else:
        print(f"测试文件不存在: {test_file}")


if __name__ == "__main__":
    test_table_parser()