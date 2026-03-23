# tasks/handlers.py
"""
任务处理器注册

内置处理器：
- PDF 解析
- OCR 处理
- 评分计算
- 知识库检索
"""

import os
import logging
from typing import Dict, Callable

logger = logging.getLogger(__name__)


def register_default_handlers(queue):
    """注册默认处理器到任务队列"""
    
    # ==================== PDF 解析 ====================
    def parse_pdf_handler(params: Dict, update_progress: Callable) -> Dict:
        """
        PDF 解析处理器
        
        params:
            - file_path: PDF 文件路径
        
        returns:
            - 解析结果
        """
        from parser.tender_parser import TenderParserV2
        
        file_path = params.get('file_path')
        
        if not file_path or not os.path.exists(file_path):
            raise ValueError(f"文件不存在: {file_path}")
        
        update_progress(10, "开始解析...")
        
        parser = TenderParserV2()
        
        update_progress(20, "提取表格...")
        
        try:
            analysis = parser.parse(file_path)
        except Exception as e:
            update_progress(0, f"解析失败: {e}")
            raise
        
        update_progress(80, "整理结果...")
        
        result = {
            'file_name': analysis.file_name,
            'total_pages': analysis.total_pages,
            'project_name': analysis.project_name,
            'budget': analysis.budget,
            'scoring_criteria': [
                {
                    'category': c.category,
                    'item': c.item,
                    'max_score': c.max_score,
                    'description': c.description[:200] if c.description else ''
                }
                for c in analysis.scoring_criteria
            ],
            'technical_requirements': analysis.technical_requirements[:10],
            'qualification_requirements': analysis.qualification_requirements[:10]
        }
        
        update_progress(100, "完成")
        
        return result
    
    queue.register_handler('parse_pdf', parse_pdf_handler)
    
    # ==================== OCR 处理 ====================
    def ocr_pdf_handler(params: Dict, update_progress: Callable) -> Dict:
        """
        OCR 处理器（扫描版 PDF）
        
        params:
            - file_path: PDF 文件路径
            - pages: 页码列表（可选，默认全部）
        
        returns:
            - OCR 结果
        """
        import fitz
        
        file_path = params.get('file_path')
        pages = params.get('pages')  # None = 全部
        
        if not file_path or not os.path.exists(file_path):
            raise ValueError(f"文件不存在: {file_path}")
        
        update_progress(5, "加载文档...")
        
        doc = fitz.open(file_path)
        total_pages = len(doc)
        
        if pages is None:
            pages = range(total_pages)
        
        results = []
        
        for i, page_num in enumerate(pages):
            if page_num >= total_pages:
                continue
            
            update_progress(
                int(10 + 80 * i / len(pages)),
                f"处理第 {page_num + 1}/{total_pages} 页..."
            )
            
            page = doc[page_num]
            
            # 检查是否有文本层
            text = page.get_text()
            
            if len(text.strip()) > 100:
                # 有文本层，直接提取
                results.append({
                    'page': page_num + 1,
                    'text': text,
                    'method': 'text_layer'
                })
            else:
                # 无文本层，需要 OCR
                # TODO: 集成 Tesseract 或 PaddleOCR
                # 这里先用占位符
                results.append({
                    'page': page_num + 1,
                    'text': '[OCR 暂未集成]',
                    'method': 'ocr_placeholder'
                })
        
        doc.close()
        
        update_progress(100, "完成")
        
        return {
            'total_pages': total_pages,
            'processed_pages': len(results),
            'results': results
        }
    
    queue.register_handler('ocr_pdf', ocr_pdf_handler)
    
    # ==================== 评分计算 ====================
    def score_response_handler(params: Dict, update_progress: Callable) -> Dict:
        """
        评分处理器
        
        params:
            - response_content: 应答内容
            - criteria: 评分标准列表
            - context: 评分上下文
        
        returns:
            - 评分结果
        """
        from scoring import ScoringEngine, ScoringContext
        
        update_progress(10, "初始化评分引擎...")
        
        engine = ScoringEngine()
        
        update_progress(20, "解析评分标准...")
        
        context_data = params.get('context', {})
        context = ScoringContext(
            quote_price=context_data.get('quote_price'),
            budget_limit=context_data.get('budget_limit'),
            lowest_price=context_data.get('lowest_price'),
            project_name=context_data.get('project_name')
        )
        
        update_progress(40, "计算得分...")
        
        result = engine.score(
            response_content=params.get('response_content', ''),
            criteria=params.get('criteria', []),
            context=context
        )
        
        update_progress(100, "完成")
        
        return {
            'total_score': result.total_score,
            'max_score': result.max_score,
            'percentage': result.percentage,
            'confidence': result.confidence,
            'score_range': result.score_range,
            'criteria_scores': [
                {
                    'criterion_name': cs.criterion_name,
                    'score': cs.score,
                    'max_score': cs.max_score,
                    'percentage': cs.percentage
                }
                for cs in result.criteria_scores
            ],
            'deduction_risks': [
                {
                    'name': r.name,
                    'severity': r.severity.value,
                    'deduction': r.deduction,
                    'action': r.action
                }
                for r in result.deduction_risks
            ],
            'priority_actions': result.priority_actions[:5]
        }
    
    queue.register_handler('score_response', score_response_handler)
    
    # ==================== 知识库检索 ====================
    def knowledge_search_handler(params: Dict, update_progress: Callable) -> Dict:
        """
        知识库检索处理器
        
        params:
            - query: 查询文本
            - n_results: 返回数量
            - content_type: 内容类型过滤
        
        returns:
            - 检索结果
        """
        from knowledge_base import ETLPipeline
        
        update_progress(10, "初始化知识库...")
        
        pipeline = ETLPipeline(persist_dir="./chroma_db")
        pipeline.kb.create_collection("rfp_knowledge")
        
        update_progress(30, "检索中...")
        
        query = params.get('query', '')
        n_results = params.get('n_results', 5)
        
        results = pipeline.query(query, n_results=n_results)
        
        update_progress(100, "完成")
        
        return {
            'query': query,
            'results': [
                {
                    'text': r['text'][:500],
                    'source': r['metadata'].get('source_file', ''),
                    'section': r['metadata'].get('section', ''),
                    'relevance': 1 - r['distance']
                }
                for r in results
            ]
        }
    
    queue.register_handler('knowledge_search', knowledge_search_handler)
    
    # ==================== LLM 生成 ====================
    def llm_generate_handler(params: Dict, update_progress: Callable) -> Dict:
        """
        LLM 生成处理器
        
        params:
            - prompt: 提示词
            - system_prompt: 系统提示
            - model: 模型名称
            - temperature: 温度
        
        returns:
            - 生成结果
        """
        from tools import registry
        
        update_progress(20, "调用 LLM...")
        
        result = registry.execute('llm_generate', {
            'prompt': params.get('prompt', ''),
            'system_prompt': params.get('system_prompt', ''),
            'model': params.get('model', 'deepseek-chat'),
            'temperature': params.get('temperature', 0.7)
        })
        
        update_progress(100, "完成")
        
        if result.is_success:
            return {
                'content': result.data.get('content', ''),
                'model': result.data.get('model', ''),
                'usage': result.data.get('usage', {})
            }
        else:
            raise Exception(result.error)
    
    queue.register_handler('llm_generate', llm_generate_handler)
    
    logger.info("默认处理器已注册: parse_pdf, ocr_pdf, score_response, knowledge_search, llm_generate")


# ==================== Streamlit 集成 ====================

def st_submit_task(
    st,
    task_type: str,
    params: Dict,
    button_label: str = "提交",
    timeout: float = 300,
    show_progress: bool = True
) -> Dict:
    """
    Streamlit 任务提交组件
    
    自动处理：
    - 提交按钮
    - 进度显示
    - 结果展示
    
    用法:
        result = st_submit_task(
            st,
            'parse_pdf',
            {'file_path': file_path},
            button_label="解析文档"
        )
        if result:
            st.json(result)
    """
    from .task_queue_v2 import get_task_queue, TaskStatus
    import time
    
    queue = get_task_queue()
    
    # 提交按钮
    if st.button(button_label, key=f"btn_{task_type}"):
        task_id = queue.submit(task_type, params)
        st.session_state[f"task_id_{task_type}"] = task_id
    
    # 检查是否有进行中的任务
    task_id = st.session_state.get(f"task_id_{task_type}")
    
    if not task_id:
        return None
    
    task = queue.get_status(task_id)
    
    if not task:
        st.error("任务不存在")
        return None
    
    # 显示进度
    if show_progress:
        progress_bar = st.progress(task.progress / 100)
        status_map = {
            TaskStatus.PENDING: st.info,
            TaskStatus.QUEUED: st.info,
            TaskStatus.RUNNING: st.info,
            TaskStatus.COMPLETED: st.success,
            TaskStatus.FAILED: st.error,
            TaskStatus.CANCELLED: st.warning,
            TaskStatus.TIMEOUT: st.error
        }
        
        status_func = status_map.get(task.status, st.info)
        message = task.metadata.get('progress_message', '')
        
        if task.status == TaskStatus.RUNNING:
            status_func(f"🔄 执行中... {task.progress}% {message}")
        elif task.status == TaskStatus.COMPLETED:
            progress_bar.progress(1.0)
            status_func(f"✅ 完成！耗时 {task.elapsed_seconds:.1f}秒")
        elif task.status == TaskStatus.FAILED:
            status_func(f"❌ 失败: {task.error}")
    
    # 返回结果
    if task.status == TaskStatus.COMPLETED:
        return task.result
    elif task.is_terminal:
        # 终结状态，清除 task_id
        del st.session_state[f"task_id_{task_type}"]
        return None
    
    return None


def st_task_status_panel(st, task_id: str = None, refresh_interval: float = 0.5):
    """
    Streamlit 任务状态面板
    
    显示：
    - 任务列表
    - 状态统计
    - 详情
    """
    from .task_queue_v2 import get_task_queue, TaskStatus
    import pandas as pd
    
    queue = get_task_queue()
    
    st.subheader("📊 任务状态")
    
    # 状态统计
    col1, col2, col3, col4 = st.columns(4)
    
    pending = queue.storage.list_pending()
    running = queue.storage.list_running()
    
    col1.metric("待处理", len(pending))
    col2.metric("运行中", len(running))
    col3.metric("已完成", "-")  # 需要查询数据库
    col4.metric("失败", "-")
    
    # 运行中任务
    if running:
        st.subheader("🔄 运行中任务")
        for task in running:
            with st.expander(f"{task.task_id} - {task.task_type}", expanded=True):
                st.progress(task.progress / 100)
                st.caption(f"开始时间: {task.started_at}")
                if task.elapsed_seconds:
                    st.caption(f"已运行: {task.elapsed_seconds:.1f}秒")
    
    # 特定任务详情
    if task_id:
        st.subheader(f"📋 任务详情: {task_id}")
        task = queue.get_status(task_id)
        
        if task:
            col1, col2 = st.columns(2)
            col1.metric("状态", task.status.value)
            col2.metric("进度", f"{task.progress}%")
            
            if task.result:
                st.json(task.result)
            
            if task.error:
                st.error(task.error)
        else:
            st.warning("任务不存在")