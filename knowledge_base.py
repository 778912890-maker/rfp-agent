# RFP Agent - 知识库ETL模块

"""
ETL流程：
1. 解析：提取PDF文本，保留章节结构
2. 切片：按语义段落切分（基于标题和段落边界）
3. 打标：自动识别内容类型
4. 向量化：存入ChromaDB
"""

import re
import os
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from enum import Enum

# PDF解析
import fitz  # PyMuPDF

# 向量库
import chromadb
from chromadb.config import Settings


# ==================== 数据模型 ====================

class ContentType(Enum):
    """内容类型标签"""
    TECHNICAL = "技术方案"      # 技术要求、系统功能、技术参数
    PRICING = "报价策略"        # 预算、报价、价格
    QUALIFICATION = "资质要求"  # 资格条件、资质证明
    CASE = "成功案例"          # 业绩、案例、项目经验
    SERVICE = "服务条款"        # 服务内容、售后、交付
    COMPLIANCE = "合规要求"     # 法律法规、合规性
    EVALUATION = "评分标准"     # 评标方法、评分细则
    GENERAL = "一般内容"        # 其他


@dataclass
class DocumentChunk:
    """文档切片"""
    chunk_id: str
    text: str
    section_title: str              # 所属章节
    content_type: ContentType       # 内容类型
    source_file: str                # 来源文件
    page_number: int                # 页码
    metadata: Dict = field(default_factory=dict)


@dataclass
class TenderDocument:
    """招标文档"""
    file_path: str
    file_name: str
    total_pages: int
    sections: List[Dict]            # 章节列表
    chunks: List[DocumentChunk] = field(default_factory=list)


# ==================== 解析模块 ====================

class PDFParser:
    """PDF解析器 - 提取文本并保留章节结构"""

    def parse(self, file_path: str) -> TenderDocument:
        """解析PDF文件"""
        doc = fitz.open(file_path)
        
        tender = TenderDocument(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            total_pages=len(doc),
            sections=[]
        )

        current_section = "文档开头"
        section_start_page = 0

        for page_num, page in enumerate(doc, 1):
            text = page.get_text()
            
            # 检测章节标题
            lines = text.split('\n')
            for line in lines:
                line = line.strip()
                if self._is_section_title(line):
                    # 保存上一个章节
                    if current_section != "文档开头":
                        tender.sections.append({
                            'title': current_section,
                            'start_page': section_start_page,
                            'end_page': page_num - 1
                        })
                    current_section = line
                    section_start_page = page_num

        # 保存最后一个章节
        tender.sections.append({
            'title': current_section,
            'start_page': section_start_page,
            'end_page': tender.total_pages
        })

        doc.close()
        return tender

    def _is_section_title(self, text: str) -> bool:
        """判断是否为章节标题"""
        if not text or len(text) > 100:
            return False
        patterns = [
            r'^第[一二三四五六七八九十百]+[章节部分]',
            r'^[一二三四五六七八九十]+、',
            r'^\d+[\.\、]',
            r'(招标公告|投标邀请|投标人须知|评标办法|采购需求|用户需求|合同条款|投标文件格式)',
            r'(技术要求|商务要求|服务要求|评分标准|评审标准|资格审查)',
        ]
        for p in patterns:
            if re.match(p, text):
                return True
        return False

    def extract_text_by_page(self, file_path: str) -> List[Dict]:
        """按页提取文本"""
        doc = fitz.open(file_path)
        pages = []
        
        for page_num, page in enumerate(doc, 1):
            text = page.get_text()
            pages.append({
                'page_number': page_num,
                'text': text,
                'word_count': len(text)
            })
        
        doc.close()
        return pages


# ==================== 切片模块 ====================

class SemanticChunker:
    """语义切片器 - 按段落和章节边界切分"""

    def __init__(self, min_chunk_size: int = 100, max_chunk_size: int = 1500):
        self.min_chunk_size = min_chunk_size
        self.max_chunk_size = max_chunk_size

    def chunk(self, tender: TenderDocument, pages: List[Dict]) -> List[DocumentChunk]:
        """执行切片"""
        chunks = []
        chunk_counter = 0
        
        current_section = "文档内容"
        current_text = ""
        last_page = 1

        for page in pages:
            text = page['text']
            page_num = page['page_number']
            last_page = page_num
            
            # 按段落分割
            paragraphs = self._split_paragraphs(text)
            
            for para in paragraphs:
                para = para.strip()
                if not para or len(para) < 10:  # 跳过太短的段落
                    continue

                # 检查是否是新章节标题
                if self._is_section_title(para):
                    # 保存当前累积的文本
                    if current_text and len(current_text) >= self.min_chunk_size:
                        chunk = self._create_chunk(
                            chunk_counter, current_text, current_section,
                            tender.file_name, page_num
                        )
                        chunks.append(chunk)
                        chunk_counter += 1
                    current_text = ""
                    current_section = para[:50]  # 截取标题
                    continue

                # 累积文本
                current_text += "\n" + para

                # 如果超过最大长度，切分
                if len(current_text) >= self.max_chunk_size:
                    chunk = self._create_chunk(
                        chunk_counter, current_text, current_section,
                        tender.file_name, page_num
                    )
                    chunks.append(chunk)
                    chunk_counter += 1
                    current_text = ""

        # 保存最后剩余的文本
        if current_text and len(current_text) >= self.min_chunk_size:
            chunk = self._create_chunk(
                chunk_counter, current_text, current_section,
                tender.file_name, last_page
            )
            chunks.append(chunk)

        tender.chunks = chunks
        print(f"    切片详情: 生成{len(chunks)}个切片")
        return chunks

    def _is_section_title(self, text: str) -> bool:
        """判断是否为章节标题"""
        if not text or len(text) > 100:
            return False
        # 检查常见章节模式
        patterns = [
            r'^第[一二三四五六七八九十百]+[章节部分]',
            r'^[一二三四五六七八九十]+、',
            r'^\d+[\.\、]',
            r'(招标公告|投标邀请|投标人须知|评标办法|采购需求|用户需求|合同条款|投标文件格式)',
            r'(技术要求|商务要求|服务要求|评分标准|评审标准|资格审查)',
        ]
        for p in patterns:
            if re.match(p, text):
                return True
        return False

    def _split_paragraphs(self, text: str) -> List[str]:
        """按段落分割文本"""
        # 按换行符分割，过滤空行
        paragraphs = re.split(r'\n\s*\n|\n(?=[一二三四五六七八九十\d]+[、\.])', text)
        return [p.strip() for p in paragraphs if p.strip()]

    def _create_chunk(self, chunk_id: int, text: str, section: str,
                      source: str, page: int) -> DocumentChunk:
        """创建切片对象"""
        content_type = self._classify_content(text)
        
        return DocumentChunk(
            chunk_id=f"{source}_{chunk_id:04d}",
            text=text.strip(),
            section_title=section,
            content_type=content_type,
            source_file=source,
            page_number=page,
            metadata={
                'char_count': len(text),
                'word_count': len(text.split())
            }
        )

    def _classify_content(self, text: str) -> ContentType:
        """分类内容类型"""
        # 关键词匹配
        keywords = {
            ContentType.TECHNICAL: ['技术', '系统', '功能', '参数', '性能', '架构', '接口', '软件', '硬件'],
            ContentType.PRICING: ['报价', '价格', '预算', '金额', '费用', '成本', '投标报价'],
            ContentType.QUALIFICATION: ['资格', '资质', '营业执照', '证书', '业绩', '信用'],
            ContentType.CASE: ['案例', '业绩', '项目经验', '成功案例', '实施案例'],
            ContentType.SERVICE: ['服务', '售后', '维护', '培训', '交付', '验收'],
            ContentType.COMPLIANCE: ['合规', '法律', '法规', '政策', '标准', '规范'],
            ContentType.EVALUATION: ['评分', '评标', '评审', '评分标准', '评审标准'],
        }

        scores = {ct: 0 for ct in ContentType}
        
        for content_type, words in keywords.items():
            for word in words:
                if word in text:
                    scores[content_type] += 1

        # 返回得分最高的类型
        max_type = max(scores, key=scores.get)
        return max_type if scores[max_type] > 0 else ContentType.GENERAL


# ==================== 向量化模块 ====================

from chromadb.utils import embedding_functions

class KnowledgeBase:
    """知识库 - ChromaDB封装"""

    def __init__(self, persist_dir: str = "./chroma_db"):
        """初始化向量库"""
        self.client = chromadb.PersistentClient(path=persist_dir)
        
        # 使用sentence-transformers自定义embedding函数（使用国内镜像下载的模型）
        self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        
        self.collection = None

    def create_collection(self, name: str = "rfp_knowledge"):
        """创建集合"""
        self.collection = self.client.get_or_create_collection(
            name=name,
            embedding_function=self.embedding_fn,
            metadata={"description": "RFP招标文件知识库"}
        )
        return self.collection

    def add_chunks(self, chunks: List[DocumentChunk]):
        """添加文档切片"""
        if not self.collection:
            self.create_collection()

        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [
            {
                'section': c.section_title,
                'content_type': c.content_type.value,
                'source_file': c.source_file,
                'page_number': c.page_number,
                **c.metadata
            }
            for c in chunks
        ]

        self.collection.add(
            ids=ids,
            documents=documents,
            metadatas=metadatas
        )

        return len(chunks)

    def search(self, query: str, n_results: int = 5,
               content_type: Optional[ContentType] = None) -> List[Dict]:
        """检索相关内容"""
        if not self.collection:
            raise ValueError("Collection not initialized")

        where_filter = None
        if content_type:
            where_filter = {"content_type": content_type.value}

        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter,
            include=['documents', 'metadatas', 'distances']
        )

        # 格式化结果
        formatted = []
        for i in range(len(results['ids'][0])):
            formatted.append({
                'chunk_id': results['ids'][0][i],
                'text': results['documents'][0][i],
                'metadata': results['metadatas'][0][i],
                'distance': results['distances'][0][i]
            })

        return formatted

    def get_stats(self) -> Dict:
        """获取知识库统计"""
        if not self.collection:
            return {"status": "not initialized"}
        
        count = self.collection.count()
        return {
            "total_chunks": count,
            "collection_name": self.collection.name
        }


# ==================== ETL Pipeline ====================

class ETLPipeline:
    """ETL流水线"""

    def __init__(self, persist_dir: str = "./chroma_db"):
        self.parser = PDFParser()
        self.chunker = SemanticChunker()
        self.kb = KnowledgeBase(persist_dir)

    def process_file(self, file_path: str) -> Dict:
        """处理单个文件"""
        print(f"处理文件: {file_path}")
        
        # 1. 解析
        tender = self.parser.parse(file_path)
        pages = self.parser.extract_text_by_page(file_path)
        
        # 检查是否有文本内容
        total_chars = sum(p['word_count'] for p in pages)
        if total_chars < 100:
            print(f"  - 跳过: PDF无文本层（可能是扫描版），需OCR处理")
            return {
                "file": tender.file_name,
                "pages": tender.total_pages,
                "sections": 0,
                "chunks": 0,
                "skipped": True,
                "reason": "扫描版PDF，无文本层"
            }
        
        print(f"  - 解析完成: {tender.total_pages}页, {len(tender.sections)}个章节, {total_chars}字符")

        # 2. 切片
        chunks = self.chunker.chunk(tender, pages)
        print(f"  - 切片完成: {len(chunks)}个切片")

        # 3. 向量化存储
        if chunks:
            count = self.kb.add_chunks(chunks)
            print(f"  - 存储完成: {count}条记录")
        else:
            count = 0
            print(f"  - 警告: 无有效切片")

        return {
            "file": tender.file_name,
            "pages": tender.total_pages,
            "sections": len(tender.sections),
            "chunks": count
        }

    def process_directory(self, dir_path: str) -> List[Dict]:
        """处理目录下所有PDF文件"""
        results = []
        
        for filename in os.listdir(dir_path):
            if filename.endswith('.pdf'):
                file_path = os.path.join(dir_path, filename)
                result = self.process_file(file_path)
                results.append(result)

        return results

    def query(self, question: str, n_results: int = 5) -> List[Dict]:
        """查询知识库"""
        return self.kb.search(question, n_results)


# ==================== 测试函数 ====================

def test_knowledge_base():
    """测试知识库功能"""
    print("=" * 60)
    print("RFP知识库测试")
    print("=" * 60)

    # 初始化Pipeline
    pipeline = ETLPipeline(persist_dir="./sample_data/chroma_db")

    # 创建集合
    pipeline.kb.create_collection("rfp_test")

    # 处理样本文件
    sample_dir = "./sample_data/tenders"
    results = pipeline.process_directory(sample_dir)

    print("\n处理结果:")
    for r in results:
        print(f"  - {r['file']}: {r['pages']}页, {r['chunks']}个切片")

    # 获取统计
    stats = pipeline.kb.get_stats()
    print(f"\n知识库统计: {stats}")

    # 测试查询
    print("\n" + "=" * 60)
    print("测试查询")
    print("=" * 60)

    test_questions = [
        "我们以前做过类似的智慧城市项目吗？",
        "投标需要什么资质？",
        "技术方案怎么写？",
        "报价策略有哪些？",
        "评分标准是什么？"
    ]

    for question in test_questions:
        print(f"\n问题: {question}")
        results = pipeline.query(question, n_results=3)
        
        for i, r in enumerate(results, 1):
            print(f"  [{i}] 相关度: {1-r['distance']:.2%}")
            print(f"      来源: {r['metadata']['source_file']} - {r['metadata']['section']}")
            print(f"      类型: {r['metadata']['content_type']}")
            print(f"      内容: {r['text'][:100]}...")


if __name__ == "__main__":
    test_knowledge_base()