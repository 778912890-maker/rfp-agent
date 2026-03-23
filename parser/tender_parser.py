# parser/tender_parser.py
"""
招标文件解析器 V2：混合方案
- pdfplumber 提取表格（评分标准）
- PyMuPDF 提取文本（其他信息）
"""

import os
import re
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, field

from .table_parser import TableParser, ScoringCriteria


@dataclass
class TenderAnalysis:
    """招标文件分析结果"""
    file_name: str
    total_pages: int
    project_name: str = ""
    budget: str = ""
    deadline: str = ""
    scoring_criteria: List[ScoringCriteria] = field(default_factory=list)
    technical_requirements: List[str] = field(default_factory=list)
    qualification_requirements: List[str] = field(default_factory=list)
    raw_tables: List[Dict] = field(default_factory=list)  # 原始表格数据


class TenderParserV2:
    """
    招标文件解析器 V2
    
    混合使用 pdfplumber 和 PyMuPDF：
    1. pdfplumber 提取表格 → 评分标准
    2. PyMuPDF 提取文本 → 项目信息、需求等
    """
    
    def __init__(self):
        self.table_parser = TableParser()
    
    def parse(self, file_path: str) -> TenderAnalysis:
        """解析招标文件"""
        analysis = TenderAnalysis(
            file_name=os.path.basename(file_path),
            total_pages=0
        )
        
        # 1. 使用 pdfplumber 提取表格
        print("  📊 提取表格...")
        tables = self.table_parser.extract_tables(file_path)
        analysis.total_pages = self._get_page_count(file_path)
        analysis.raw_tables = tables
        
        # 2. 识别并解析评分标准表
        print("  📋 解析评分标准...")
        scoring_tables = self.table_parser.detect_scoring_table(tables)
        
        for table_info in scoring_tables:
            criteria = self.table_parser.parse_scoring_criteria(table_info['data'])
            analysis.scoring_criteria.extend(criteria)
        
        # 3. 使用 PyMuPDF 提取文本信息
        print("  📝 提取文本信息...")
        text = self._extract_text(file_path)
        
        # 4. 解析文本中的关键信息
        analysis.project_name = self._extract_project_name(text)
        analysis.budget = self._extract_budget(text)
        analysis.technical_requirements = self._extract_technical_requirements(text)
        analysis.qualification_requirements = self._extract_qualifications(text)
        
        return analysis
    
    def _get_page_count(self, file_path: str) -> int:
        """获取页数"""
        try:
            import fitz
            doc = fitz.open(file_path)
            count = len(doc)
            doc.close()
            return count
        except:
            return 0
    
    def _extract_text(self, file_path: str) -> str:
        """提取全部文本（PyMuPDF）"""
        import fitz
        
        doc = fitz.open(file_path)
        text = ""
        for page in doc:
            text += page.get_text() + "\n"
        doc.close()
        return text
    
    def _extract_project_name(self, text: str) -> str:
        """提取项目名称"""
        patterns = [
            r'项目名称[：:]\s*([^\n]+)',
            r'招标项目[：:]\s*([^\n]+)',
            r'(.*?招标文件)',
        ]
        for p in patterns:
            match = re.search(p, text)
            if match:
                name = match.group(1).strip()
                # 清理
                name = re.sub(r'\s+', '', name)
                if len(name) > 5:
                    return name[:50]
        return ""
    
    def _extract_budget(self, text: str) -> str:
        """提取预算金额"""
        patterns = [
            r'预算[金额]*[：:]\s*([\d.]+)\s*万元?',
            r'预算[金额]*[：:]\s*([\d,]+)\s*元',
            r'项目预算[：:]\s*([\d.]+)\s*万元?',
        ]
        for p in patterns:
            match = re.search(p, text)
            if match:
                return match.group(1).strip()
        return ""
    
    def _extract_technical_requirements(self, text: str) -> List[str]:
        """提取技术要求"""
        requirements = []
        
        # 查找技术要求部分
        lines = text.split('\n')
        in_tech = False
        
        for line in lines:
            # 检测章节开始
            if re.match(r'^[一二三四五六七八九十]+[、\.].*技术.*要求', line):
                in_tech = True
            elif re.match(r'^[一二三四五六七八九十]+[、\.]', line) and in_tech:
                in_tech = False
            
            if in_tech:
                # 提取具体要求
                if re.match(r'^\d+[\.\、]', line) and len(line) > 15:
                    requirements.append(line.strip())
        
        return requirements[:20]
    
    def _extract_qualifications(self, text: str) -> List[str]:
        """提取资质要求"""
        qualifications = []
        
        patterns = [
            r'具备[《"]?([^》"\n]{5,30})[》"]?',
            r'具有[《"]?([^》"\n]{5,30})[》"]?',
            r'持有[《"]?([^》"\n]{5,30})[》"]?',
        ]
        
        for p in patterns:
            matches = re.findall(p, text)
            for m in matches:
                if any(kw in m for kw in ['资质', '证书', '认证', '资格', '执照']):
                    qualifications.append(m.strip())
        
        return list(set(qualifications))[:10]
    
    def get_table_summary(self, analysis: TenderAnalysis) -> Dict:
        """获取表格解析摘要"""
        return {
            'total_tables': len(analysis.raw_tables),
            'scoring_criteria_count': len(analysis.scoring_criteria),
            'categories': {
                '报价': len([c for c in analysis.scoring_criteria if c.category == '报价']),
                '商务': len([c for c in analysis.scoring_criteria if c.category == '商务']),
                '技术': len([c for c in analysis.scoring_criteria if c.category == '技术']),
                '服务': len([c for c in analysis.scoring_criteria if c.category == '服务']),
                '其他': len([c for c in analysis.scoring_criteria if c.category == '其他']),
            }
        }


# ==================== 测试 ====================

def test_parser():
    """测试解析器"""
    parser = TenderParserV2()
    
    test_file = "../sample_data/tenders/zhejiang_tender_2022.pdf"
    
    if os.path.exists(test_file):
        print(f"\n{'='*50}")
        print("招标文件解析测试")
        print(f"{'='*50}\n")
        
        analysis = parser.parse(test_file)
        
        print(f"文件: {analysis.file_name}")
        print(f"页数: {analysis.total_pages}")
        print(f"项目名称: {analysis.project_name}")
        print(f"预算金额: {analysis.budget} 万元")
        
        summary = parser.get_table_summary(analysis)
        print(f"\n表格统计:")
        print(f"  总表格数: {summary['total_tables']}")
        print(f"  评分标准: {summary['scoring_criteria_count']} 条")
        for cat, count in summary['categories'].items():
            if count > 0:
                print(f"    - {cat}: {count} 条")
        
        print(f"\n评分标准详情 (前10条):")
        for i, c in enumerate(analysis.scoring_criteria[:10], 1):
            print(f"  {i}. [{c.category}] {c.item}: {c.max_score}分")
    else:
        print(f"测试文件不存在: {test_file}")


if __name__ == "__main__":
    test_parser()