# knowledge/layered_kb.py
"""
三层知识库架构

第1层：公司知识（Company Knowledge）
- 产品、资质、案例、团队
- 特点：内部数据，需要维护

第2层：行业模板（Industry Templates）
- 技术方案/实施/运维模板
- 特点：标准化，可复用

第3层：历史标书（Historical Bids）
- 成功/失败案例 + 得分记录
- 特点：学习价值高，需标注

改进：
- 统一元数据规范
- 多格式解析器
- 知识图谱支持
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
from datetime import datetime
import logging
import hashlib
import json

logger = logging.getLogger(__name__)


# ==================== 元数据规范 ====================

class KnowledgeLayer(str, Enum):
    """知识层级"""
    COMPANY = "company"       # 公司知识
    TEMPLATE = "template"     # 行业模板
    HISTORICAL = "historical" # 历史标书


class ContentType(str, Enum):
    """内容类型"""
    PRODUCT = "product"       # 产品介绍
    QUALIFICATION = "qualification"  # 资质证书
    CASE = "case"            # 项目案例
    TEAM = "team"            # 团队简历
    TEMPLATE = "template"     # 模板
    BID_SUCCESS = "bid_success"    # 中标案例
    BID_FAILED = "bid_failed"      # 未中标案例


class DocumentFormat(str, Enum):
    """文档格式"""
    PDF = "pdf"
    WORD = "word"
    HTML = "html"
    MARKDOWN = "markdown"
    IMAGE = "image"  # 扫描件


@dataclass
class KnowledgeMetadata:
    """
    统一元数据规范
    
    解决：元数据字段需提前规划，否则后期难扩展
    """
    # 基础信息
    doc_id: str
    title: str
    layer: KnowledgeLayer
    content_type: ContentType
    format: DocumentFormat
    
    # 来源信息
    source_file: str
    source_path: str
    created_at: str
    updated_at: str
    
    # 第1层：公司知识特有
    company_id: str = ""
    department: str = ""
    owner: str = ""  # 责任人
    
    # 第2层：行业模板特有
    industry: str = ""
    template_category: str = ""  # 技术/实施/运维
    version: str = ""
    
    # 第3层：历史标书特有
    bid_result: Optional[str] = None  # success/failed/pending
    bid_score: Optional[float] = None
    bid_rank: Optional[int] = None
    bid_budget: Optional[float] = None
    competitor_count: Optional[int] = None
    
    # 质量标签
    quality_score: float = 0.0
    verified: bool = False
    
    # 扩展字段（灵活扩展）
    extra: Dict = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "layer": self.layer.value,
            "content_type": self.content_type.value,
            "format": self.format.value,
            "source_file": self.source_file,
            "company_id": self.company_id,
            "bid_result": self.bid_result,
            "bid_score": self.bid_score,
            "quality_score": self.quality_score,
            "extra": self.extra
        }


@dataclass
class KnowledgeChunk:
    """知识切片"""
    chunk_id: str
    doc_id: str
    text: str
    embedding: Optional[List[float]] = None
    metadata: Dict = field(default_factory=dict)
    
    # 知识图谱
    entities: List[str] = field(default_factory=list)
    relations: List[Dict] = field(default_factory=list)


# ==================== 多格式解析器 ====================

class BaseParser(ABC):
    """解析器基类"""
    
    @abstractmethod
    def parse(self, file_path: str) -> List[KnowledgeChunk]:
        """解析文件，返回切片列表"""
        pass
    
    @abstractmethod
    def extract_metadata(self, file_path: str) -> KnowledgeMetadata:
        """提取元数据"""
        pass


class PDFParser(BaseParser):
    """PDF 解析器"""
    
    def parse(self, file_path: str) -> List[KnowledgeChunk]:
        import fitz
        
        chunks = []
        doc = fitz.open(file_path)
        doc_id = self._gen_doc_id(file_path)
        
        chunk_index = 0
        for page_num, page in enumerate(doc, 1):
            text = page.get_text()
            
            # 按段落切片
            paragraphs = text.split('\n\n')
            for para in paragraphs:
                if len(para.strip()) > 50:
                    chunks.append(KnowledgeChunk(
                        chunk_id=f"{doc_id}_{chunk_index}",
                        doc_id=doc_id,
                        text=para.strip(),
                        metadata={"page": page_num}
                    ))
                    chunk_index += 1
        
        doc.close()
        return chunks
    
    def extract_metadata(self, file_path: str) -> KnowledgeMetadata:
        import os
        from pathlib import Path
        
        return KnowledgeMetadata(
            doc_id=self._gen_doc_id(file_path),
            title=Path(file_path).stem,
            layer=KnowledgeLayer.COMPANY,  # 默认，需要人工确认
            content_type=ContentType.CASE,
            format=DocumentFormat.PDF,
            source_file=os.path.basename(file_path),
            source_path=file_path,
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )
    
    def _gen_doc_id(self, file_path: str) -> str:
        return hashlib.md5(file_path.encode()).hexdigest()[:12]


class WordParser(BaseParser):
    """Word 解析器"""
    
    def parse(self, file_path: str) -> List[KnowledgeChunk]:
        try:
            from docx import Document
        except ImportError:
            logger.warning("python-docx 未安装，无法解析 Word")
            return []
        
        chunks = []
        doc = Document(file_path)
        doc_id = self._gen_doc_id(file_path)
        
        chunk_index = 0
        for para in doc.paragraphs:
            text = para.text.strip()
            if len(text) > 50:
                chunks.append(KnowledgeChunk(
                    chunk_id=f"{doc_id}_{chunk_index}",
                    doc_id=doc_id,
                    text=text
                ))
                chunk_index += 1
        
        return chunks
    
    def extract_metadata(self, file_path: str) -> KnowledgeMetadata:
        import os
        from pathlib import Path
        
        return KnowledgeMetadata(
            doc_id=self._gen_doc_id(file_path),
            title=Path(file_path).stem,
            layer=KnowledgeLayer.COMPANY,
            content_type=ContentType.CASE,
            format=DocumentFormat.WORD,
            source_file=os.path.basename(file_path),
            source_path=file_path,
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )
    
    def _gen_doc_id(self, file_path: str) -> str:
        return hashlib.md5(file_path.encode()).hexdigest()[:12]


class HTMLParser(BaseParser):
    """HTML 解析器（模板）"""
    
    def parse(self, file_path: str) -> List[KnowledgeChunk]:
        from bs4 import BeautifulSoup
        
        with open(file_path, 'r', encoding='utf-8') as f:
            soup = BeautifulSoup(f.read(), 'html.parser')
        
        # 提取正文
        text = soup.get_text(separator='\n')
        
        chunks = []
        doc_id = self._gen_doc_id(file_path)
        
        for i, para in enumerate(text.split('\n\n')):
            if len(para.strip()) > 50:
                chunks.append(KnowledgeChunk(
                    chunk_id=f"{doc_id}_{i}",
                    doc_id=doc_id,
                    text=para.strip()
                ))
        
        return chunks
    
    def extract_metadata(self, file_path: str) -> KnowledgeMetadata:
        import os
        from pathlib import Path
        
        return KnowledgeMetadata(
            doc_id=self._gen_doc_id(file_path),
            title=Path(file_path).stem,
            layer=KnowledgeLayer.TEMPLATE,
            content_type=ContentType.TEMPLATE,
            format=DocumentFormat.HTML,
            source_file=os.path.basename(file_path),
            source_path=file_path,
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )
    
    def _gen_doc_id(self, file_path: str) -> str:
        return hashlib.md5(file_path.encode()).hexdigest()[:12]


class ParserFactory:
    """解析器工厂"""
    
    _parsers: Dict[DocumentFormat, BaseParser] = {}
    
    @classmethod
    def get_parser(cls, format: DocumentFormat) -> BaseParser:
        if format not in cls._parsers:
            if format == DocumentFormat.PDF:
                cls._parsers[format] = PDFParser()
            elif format == DocumentFormat.WORD:
                cls._parsers[format] = WordParser()
            elif format == DocumentFormat.HTML:
                cls._parsers[format] = HTMLParser()
            else:
                raise ValueError(f"不支持的格式: {format}")
        
        return cls._parsers[format]
    
    @classmethod
    def auto_detect(cls, file_path: str) -> DocumentFormat:
        """自动检测文件格式"""
        ext = file_path.lower().split('.')[-1]
        
        format_map = {
            'pdf': DocumentFormat.PDF,
            'doc': DocumentFormat.WORD,
            'docx': DocumentFormat.WORD,
            'html': DocumentFormat.HTML,
            'htm': DocumentFormat.HTML,
            'md': DocumentFormat.MARKDOWN,
        }
        
        return format_map.get(ext, DocumentFormat.PDF)


# ==================== 三层知识库 ====================

class LayeredKnowledgeBase:
    """
    三层知识库
    
    解决的问题：
    1. 元数据规范：KnowledgeMetadata 统一字段
    2. 格式不统一：ParserFactory 自动选择解析器
    3. 分层检索：按 layer 过滤
    4. 质量保障：quality_score + verified 标签
    """
    
    def __init__(self, persist_dir: str = "./kb_storage"):
        self.persist_dir = persist_dir
        
        # 向量存储
        import chromadb
        self.client = chromadb.PersistentClient(path=persist_dir)
        
        # 每层一个 collection
        self.collections = {
            KnowledgeLayer.COMPANY: self.client.get_or_create_collection("company_kb"),
            KnowledgeLayer.TEMPLATE: self.client.get_or_create_collection("template_kb"),
            KnowledgeLayer.HISTORICAL: self.client.get_or_create_collection("historical_kb")
        }
        
        # 元数据索引
        self.metadata_index: Dict[str, KnowledgeMetadata] = {}
    
    def add_document(
        self,
        file_path: str,
        layer: KnowledgeLayer,
        content_type: ContentType,
        metadata_override: Dict = None
    ) -> str:
        """
        添加文档到知识库
        
        Args:
            file_path: 文件路径
            layer: 知识层级
            content_type: 内容类型
            metadata_override: 覆盖元数据
        
        Returns:
            doc_id
        """
        # 1. 自动检测格式
        format = ParserFactory.auto_detect(file_path)
        parser = ParserFactory.get_parser(format)
        
        # 2. 提取元数据
        metadata = parser.extract_metadata(file_path)
        metadata.layer = layer
        metadata.content_type = content_type
        
        if metadata_override:
            for key, value in metadata_override.items():
                if hasattr(metadata, key):
                    setattr(metadata, key, value)
                else:
                    metadata.extra[key] = value
        
        # 3. 解析内容
        chunks = parser.parse(file_path)
        
        # 4. 存入向量库
        collection = self.collections[layer]
        
        for chunk in chunks:
            collection.add(
                ids=[chunk.chunk_id],
                documents=[chunk.text],
                metadatas=[{
                    "doc_id": chunk.doc_id,
                    "layer": layer.value,
                    "content_type": content_type.value,
                    **chunk.metadata
                }]
            )
        
        # 5. 更新元数据索引
        self.metadata_index[metadata.doc_id] = metadata
        
        logger.info(f"添加文档: {metadata.doc_id} ({layer.value}/{content_type.value}), {len(chunks)} 切片")
        
        return metadata.doc_id
    
    def search(
        self,
        query: str,
        layers: List[KnowledgeLayer] = None,
        content_types: List[ContentType] = None,
        n_results: int = 10,
        filter_metadata: Dict = None
    ) -> List[Dict]:
        """
        检索知识
        
        Args:
            query: 查询文本
            layers: 限定层级（默认全部）
            content_types: 限定内容类型
            n_results: 返回数量
            filter_metadata: 元数据过滤
        
        Returns:
            检索结果列表
        """
        layers = layers or list(KnowledgeLayer)
        results = []
        
        for layer in layers:
            collection = self.collections[layer]
            
            # 构建过滤条件
            where = None
            if content_types:
                where = {"content_type": {"$in": [ct.value for ct in content_types]}}
            
            if filter_metadata:
                if where:
                    where = {"$and": [where, filter_metadata]}
                else:
                    where = filter_metadata
            
            # 检索
            query_result = collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where
            )
            
            # 整理结果
            for i, doc in enumerate(query_result.get('documents', [[]])[0]):
                chunk_id = query_result['ids'][0][i]
                metadata = query_result['metadatas'][0][i]
                distance = query_result['distances'][0][i] if 'distances' in query_result else 0
                
                results.append({
                    "chunk_id": chunk_id,
                    "text": doc,
                    "layer": layer.value,
                    "relevance": 1 - distance,
                    "metadata": metadata
                })
        
        # 按相关性排序
        results.sort(key=lambda x: x['relevance'], reverse=True)
        
        return results[:n_results]
    
    def search_company(self, query: str, n_results: int = 5) -> List[Dict]:
        """检索公司知识"""
        return self.search(query, layers=[KnowledgeLayer.COMPANY], n_results=n_results)
    
    def search_template(self, query: str, n_results: int = 5) -> List[Dict]:
        """检索行业模板"""
        return self.search(query, layers=[KnowledgeLayer.TEMPLATE], n_results=n_results)
    
    def search_historical(
        self, 
        query: str, 
        success_only: bool = False,
        min_score: float = None,
        n_results: int = 5
    ) -> List[Dict]:
        """
        检索历史标书
        
        Args:
            query: 查询
            success_only: 只返回成功案例
            min_score: 最低得分过滤
            n_results: 返回数量
        """
        filters = {}
        
        if success_only:
            filters["bid_result"] = "success"
        
        if min_score:
            filters["bid_score"] = {"$gte": min_score}
        
        return self.search(
            query, 
            layers=[KnowledgeLayer.HISTORICAL],
            filter_metadata=filters if filters else None,
            n_results=n_results
        )
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        stats = {}
        
        for layer, collection in self.collections.items():
            count = collection.count()
            stats[layer.value] = {
                "count": count,
                "description": {
                    KnowledgeLayer.COMPANY: "公司知识：产品、资质、案例、团队",
                    KnowledgeLayer.TEMPLATE: "行业模板：技术/实施/运维模板",
                    KnowledgeLayer.HISTORICAL: "历史标书：成功/失败案例"
                }.get(layer, "")
            }
        
        return stats
    
    def update_metadata(self, doc_id: str, updates: Dict) -> bool:
        """
        更新文档元数据
        
        解决：历史标书没有标注清楚"成功/失败"或"得分"
        """
        if doc_id not in self.metadata_index:
            return False
        
        metadata = self.metadata_index[doc_id]
        
        for key, value in updates.items():
            if hasattr(metadata, key):
                setattr(metadata, key, value)
            else:
                metadata.extra[key] = value
        
        metadata.updated_at = datetime.now().isoformat()
        
        logger.info(f"更新元数据: {doc_id} -> {updates}")
        return True


# ==================== 知识图谱（简化版）====================

class SimpleKnowledgeGraph:
    """
    简化版知识图谱
    
    解决：缺乏"知识图谱"支持
    
    实体类型：
    - 公司
    - 产品
    - 项目
    - 技术
    - 资质
    
    关系类型：
    - 提供 -> 产品
    - 承接 -> 项目
    - 拥有 -> 资质
    - 使用 -> 技术
    """
    
    def __init__(self):
        self.entities: Dict[str, Dict] = {}
        self.relations: List[Dict] = []
    
    def add_entity(self, entity_id: str, entity_type: str, name: str, properties: Dict = None):
        """添加实体"""
        self.entities[entity_id] = {
            "id": entity_id,
            "type": entity_type,
            "name": name,
            "properties": properties or {}
        }
    
    def add_relation(self, source_id: str, relation: str, target_id: str, properties: Dict = None):
        """添加关系"""
        self.relations.append({
            "source": source_id,
            "relation": relation,
            "target": target_id,
            "properties": properties or {}
        })
    
    def find_related(self, entity_id: str, max_depth: int = 2) -> List[Dict]:
        """查找相关实体"""
        related = []
        visited = set()
        
        def traverse(eid, depth):
            if depth > max_depth or eid in visited:
                return
            visited.add(eid)
            
            for rel in self.relations:
                if rel["source"] == eid and rel["target"] not in visited:
                    related.append({
                        "entity": self.entities.get(rel["target"], {}),
                        "relation": rel["relation"],
                        "depth": depth
                    })
                    traverse(rel["target"], depth + 1)
                elif rel["target"] == eid and rel["source"] not in visited:
                    related.append({
                        "entity": self.entities.get(rel["source"], {}),
                        "relation": f"反向_{rel['relation']}",
                        "depth": depth
                    })
                    traverse(rel["source"], depth + 1)
        
        traverse(entity_id, 1)
        return related


# ==================== 便捷函数 ====================

def create_layered_kb(persist_dir: str = "./kb_storage") -> LayeredKnowledgeBase:
    """创建三层知识库"""
    return LayeredKnowledgeBase(persist_dir)


def import_company_knowledge(
    kb: LayeredKnowledgeBase,
    directory: str,
    company_id: str
) -> Dict:
    """
    批量导入公司知识
    
    自动识别文件类型并分类
    """
    import os
    from pathlib import Path
    
    results = {"success": 0, "failed": 0, "errors": []}
    
    for file_path in Path(directory).glob("**/*"):
        if file_path.is_file() and file_path.suffix.lower() in ['pdf', 'doc', 'docx']:
            try:
                # 根据文件名猜测类型
                name_lower = file_path.name.lower()
                
                if any(kw in name_lower for kw in ['资质', '证书', 'iso']):
                    content_type = ContentType.QUALIFICATION
                elif any(kw in name_lower for kw in ['案例', '项目', '合同']):
                    content_type = ContentType.CASE
                elif any(kw in name_lower for kw in ['产品', '方案']):
                    content_type = ContentType.PRODUCT
                elif any(kw in name_lower for kw in ['团队', '人员', '简历']):
                    content_type = ContentType.TEAM
                else:
                    content_type = ContentType.CASE
                
                kb.add_document(
                    str(file_path),
                    layer=KnowledgeLayer.COMPANY,
                    content_type=content_type,
                    metadata_override={"company_id": company_id}
                )
                results["success"] += 1
                
            except Exception as e:
                results["failed"] += 1
                results["errors"].append(f"{file_path}: {str(e)}")
    
    return results