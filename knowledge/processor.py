# knowledge/processor.py
"""
统一预处理流程

流程：
1. 格式检测
2. 文档解析 → 纯文本
3. 结构提取 → 章节标题
4. 文本切片 → chunks
5. 元数据提取/补充
6. 向量化存储

借鉴 LangChain 的设计思想，但保持轻量
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable, Any
from enum import Enum
import re
import logging

logger = logging.getLogger(__name__)


@dataclass
class ProcessedDocument:
    """处理后的文档"""
    doc_id: str
    text: str                    # 完整文本
    chunks: List[str]            # 切片列表
    sections: List[Dict]         # 章节结构
    metadata: Dict               # 元数据
    quality_score: float = 0.0   # 质量评分


class TextSplitter(ABC):
    """文本切分器基类"""
    
    @abstractmethod
    def split(self, text: str) -> List[str]:
        """切分文本"""
        pass


class SemanticSplitter(TextSplitter):
    """
    语义切分器
    
    按段落和章节边界切分，保持语义完整
    """
    
    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        separators: List[str] = None
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or ["\n\n\n", "\n\n", "\n", "。", "；", "，"]
    
    def split(self, text: str) -> List[str]:
        """按语义边界切分"""
        chunks = []
        
        # 先尝试大分隔符
        for sep in self.separators:
            if sep in text and len(text) > self.chunk_size:
                parts = text.split(sep)
                chunks = self._merge_parts(parts)
                break
        else:
            # 没有合适的分隔符，按字符数切分
            chunks = self._split_by_size(text)
        
        return chunks
    
    def _merge_parts(self, parts: List[str]) -> List[str]:
        """合并过小的片段"""
        chunks = []
        current = ""
        
        for part in parts:
            if len(current) + len(part) <= self.chunk_size:
                current += part
            else:
                if current:
                    chunks.append(current.strip())
                current = part
        
        if current:
            chunks.append(current.strip())
        
        return [c for c in chunks if len(c) > 50]
    
    def _split_by_size(self, text: str) -> List[str]:
        """按大小切分"""
        chunks = []
        
        for i in range(0, len(text), self.chunk_size - self.chunk_overlap):
            chunk = text[i:i + self.chunk_size]
            if len(chunk) > 50:
                chunks.append(chunk.strip())
        
        return chunks


class SectionExtractor:
    """
    章节提取器
    
    从文档中提取章节结构
    """
    
    # 章节标题模式
    SECTION_PATTERNS = [
        r'^[一二三四五六七八九十]+[、\.．]\s*(.+)$',           # 一、标题
        r'^[（\(][一二三四五六七八九十]+[）\)]\s*(.+)$',       # （一）标题
        r'^\d+[\.\、]\s*(.+)$',                               # 1. 标题
        r'^[（\(]\d+[）\)]\s*(.+)$',                          # （1）标题
        r'^第[一二三四五六七八九十\d]+[章节部分]\s*(.+)$',     # 第一章/第一节
        r'^#+\s*(.+)$',                                       # # Markdown 标题
    ]
    
    def extract(self, text: str) -> List[Dict]:
        """提取章节"""
        sections = []
        lines = text.split('\n')
        
        current_section = {"title": "文档开头", "start_line": 0}
        
        for i, line in enumerate(lines):
            title = self._match_section_title(line)
            
            if title:
                # 保存上一个章节
                current_section["end_line"] = i - 1
                sections.append(current_section)
                
                # 开始新章节
                current_section = {
                    "title": title,
                    "start_line": i,
                    "level": self._get_title_level(line)
                }
        
        # 保存最后一个章节
        current_section["end_line"] = len(lines) - 1
        sections.append(current_section)
        
        return sections
    
    def _match_section_title(self, line: str) -> Optional[str]:
        """匹配章节标题"""
        line = line.strip()
        
        for pattern in self.SECTION_PATTERNS:
            match = re.match(pattern, line)
            if match:
                return match.group(1).strip()
        
        return None
    
    def _get_title_level(self, line: str) -> int:
        """获取标题层级"""
        line = line.strip()
        
        if line.startswith('#'):
            return line.count('#')
        elif re.match(r'^[一二三四五六七八九十]+[、\.．]', line):
            return 1
        elif re.match(r'^[（\(][一二三四五六七八九十]+[）\)]', line):
            return 2
        elif re.match(r'^\d+[\.\、]', line):
            return 2
        else:
            return 3


class MetadataEnricher:
    """
    元数据丰富器
    
    自动提取和补充元数据
    """
    
    def enrich(
        self,
        metadata: Dict,
        text: str,
        doc_id: str
    ) -> Dict:
        """丰富元数据"""
        enriched = metadata.copy()
        
        # 1. 自动识别内容类型
        if not enriched.get('content_type'):
            enriched['content_type'] = self._detect_content_type(text)
        
        # 2. 提取关键信息
        if enriched.get('layer') == 'historical':
            if not enriched.get('bid_score'):
                enriched['bid_score'] = self._extract_score(text)
            
            if not enriched.get('bid_budget'):
                enriched['bid_budget'] = self._extract_budget(text)
        
        # 3. 质量评分
        enriched['quality_score'] = self._calculate_quality(text, enriched)
        
        # 4. 自动标签
        if not enriched.get('tags'):
            enriched['tags'] = self._extract_tags(text)
        
        enriched['doc_id'] = doc_id
        
        return enriched
    
    def _detect_content_type(self, text: str) -> str:
        """检测内容类型"""
        text_lower = text.lower()
        
        if any(kw in text_lower for kw in ['产品', '功能', '特点', '优势']):
            return 'product'
        elif any(kw in text_lower for kw in ['资质', '证书', '认证', 'iso']):
            return 'qualification'
        elif any(kw in text_lower for kw in ['案例', '项目', '合同', '验收']):
            return 'case'
        elif any(kw in text_lower for kw in ['团队', '人员', '简历']):
            return 'team'
        else:
            return 'case'
    
    def _extract_score(self, text: str) -> Optional[float]:
        """提取得分"""
        # 匹配得分模式
        patterns = [
            r'得分[：:]\s*(\d+(?:\.\d+)?)',
            r'(\d+(?:\.\d+)?)\s*分',
            r'综合评分[：:]\s*(\d+(?:\.\d+)?)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return float(match.group(1))
        
        return None
    
    def _extract_budget(self, text: str) -> Optional[float]:
        """提取预算"""
        patterns = [
            r'预算[：:]\s*([\d.]+)\s*万元',
            r'([\d.]+)\s*万元',
            r'金额[：:]\s*([\d,]+)\s*元'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                value = match.group(1).replace(',', '')
                return float(value)
        
        return None
    
    def _calculate_quality(self, text: str, metadata: Dict) -> float:
        """计算质量评分"""
        score = 50.0  # 基础分
        
        # 内容长度加分
        if len(text) > 1000:
            score += 10
        if len(text) > 5000:
            score += 10
        
        # 元数据完整度加分
        important_fields = ['title', 'layer', 'content_type', 'bid_result', 'bid_score']
        for field in important_fields:
            if metadata.get(field):
                score += 5
        
        # 关键信息加分
        if metadata.get('bid_result') == 'success':
            score += 10
        
        return min(100, score)
    
    def _extract_tags(self, text: str) -> List[str]:
        """提取标签"""
        tags = []
        
        # 行业关键词
        industries = ['智慧城市', '政务', '教育', '医疗', '金融', '交通', '能源']
        for ind in industries:
            if ind in text:
                tags.append(ind)
        
        # 技术关键词
        techs = ['云计算', '大数据', 'AI', '物联网', '区块链', '微服务']
        for tech in techs:
            if tech in text:
                tags.append(tech)
        
        return tags[:5]


class DocumentProcessor:
    """
    统一文档处理器
    
    整合所有预处理步骤
    """
    
    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50
    ):
        self.splitter = SemanticSplitter(chunk_size, chunk_overlap)
        self.section_extractor = SectionExtractor()
        self.metadata_enricher = MetadataEnricher()
    
    def process(
        self,
        file_path: str,
        layer: str,
        content_type: str = None,
        metadata_override: Dict = None
    ) -> ProcessedDocument:
        """
        处理文档
        
        Args:
            file_path: 文件路径
            layer: 知识层级
            content_type: 内容类型
            metadata_override: 元数据覆盖
        
        Returns:
            ProcessedDocument: 处理结果
        """
        import hashlib
        
        # 1. 解析文档
        text = self._parse_file(file_path)
        
        # 2. 提取章节
        sections = self.section_extractor.extract(text)
        
        # 3. 切分文本
        chunks = self.splitter.split(text)
        
        # 4. 构建元数据
        import os
        from pathlib import Path
        
        doc_id = hashlib.md5(file_path.encode()).hexdigest()[:12]
        
        metadata = {
            "title": Path(file_path).stem,
            "layer": layer,
            "content_type": content_type,
            "source_file": os.path.basename(file_path),
            "source_path": file_path
        }
        
        if metadata_override:
            metadata.update(metadata_override)
        
        # 5. 丰富元数据
        metadata = self.metadata_enricher.enrich(metadata, text, doc_id)
        
        # 6. 质量评分
        quality_score = metadata.pop('quality_score', 0)
        
        return ProcessedDocument(
            doc_id=doc_id,
            text=text,
            chunks=chunks,
            sections=sections,
            metadata=metadata,
            quality_score=quality_score
        )
    
    def _parse_file(self, file_path: str) -> str:
        """解析文件，返回纯文本"""
        from knowledge.layered_kb import ParserFactory, DocumentFormat
        
        format = ParserFactory.auto_detect(file_path)
        
        if format in [DocumentFormat.PDF, DocumentFormat.WORD, DocumentFormat.HTML]:
            parser = ParserFactory.get_parser(format)
            chunks = parser.parse(file_path)
            return "\n\n".join([c.text for c in chunks])
        else:
            # 纯文本或 Markdown
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()


# ==================== 便捷函数 ====================

def process_document(
    file_path: str,
    layer: str,
    **kwargs
) -> ProcessedDocument:
    """处理单个文档"""
    processor = DocumentProcessor()
    return processor.process(file_path, layer, **kwargs)


def batch_process(
    directory: str,
    layer: str,
    company_id: str = "default"
) -> List[ProcessedDocument]:
    """批量处理目录下的文档"""
    from pathlib import Path
    
    processor = DocumentProcessor()
    results = []
    
    for file_path in Path(directory).glob("**/*"):
        if file_path.is_file() and file_path.suffix.lower() in ['.pdf', '.docx', '.doc', '.html', '.md']:
            try:
                result = processor.process(
                    str(file_path),
                    layer,
                    metadata_override={"company_id": company_id}
                )
                results.append(result)
                logger.info(f"处理完成: {file_path.name}")
            except Exception as e:
                logger.error(f"处理失败: {file_path} - {e}")
    
    return results