# scoring/integrated_normalizer.py
"""
整合版评分规则标准化流程

完整流程：
1. 数据结构化（表格解析）
2. 语义明确化（规则标准化）
3. 人工校验

这个模块把前两个步骤串联起来，最后输出人工校验界面
"""

from typing import List, Dict, Tuple
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


@dataclass
class IntegratedResult:
    """整合结果"""
    # 原始数据
    raw_criteria: List[Dict] = field(default_factory=list)
    
    # 步骤1: 结构化
    structured_criteria: List[Dict] = field(default_factory=list)
    structure_errors: List[str] = field(default_factory=list)
    
    # 步骤2: 标准化
    normalized_criteria: List[Dict] = field(default_factory=list)
    normalization_summary: Dict = field(default_factory=dict)
    
    # 待人工审核
    needs_review: List[Dict] = field(default_factory=list)
    
    @property
    def is_complete(self) -> bool:
        """是否完成（不需要人工审核）"""
        return len(self.needs_review) == 0


class IntegratedNormalizer:
    """
    整合版标准化器
    
    串联：
    1. 表格解析 → 数据结构化
    2. NLP + 规则映射 + LLM → 语义明确化
    3. 人工校验（最后一步）
    """
    
    def __init__(self, llm_client=None):
        self.llm_client = llm_client
    
    def process_pdf(
        self, 
        pdf_path: str,
        use_llm: bool = True
    ) -> IntegratedResult:
        """
        处理 PDF 文件
        
        完整流程：表格解析 → 规则标准化 → 人工校验准备
        
        Args:
            pdf_path: PDF 文件路径
            use_llm: 是否使用 LLM
        
        Returns:
            IntegratedResult
        """
        result = IntegratedResult(raw_criteria=[])
        
        # ========== 步骤1: 数据结构化 ==========
        logger.info("步骤1: 数据结构化（表格解析）")
        
        from parser.table_detection import extract_scoring_tables
        
        criteria, errors = extract_scoring_tables(pdf_path)
        
        result.structured_criteria = criteria
        result.structure_errors = errors
        
        logger.info(f"  提取到 {len(criteria)} 条评分标准")
        
        if errors:
            logger.warning(f"  解析问题: {errors}")
        
        # ========== 步骤2: 语义明确化 ==========
        logger.info("步骤2: 语义明确化（规则标准化）")
        
        from .rule_normalizer import normalize_scoring_rules
        
        normalized, summary = normalize_scoring_rules(
            criteria, 
            llm_client=self.llm_client if use_llm else None
        )
        
        result.normalized_criteria = [n.to_dict() for n in normalized]
        result.normalization_summary = summary
        
        logger.info(f"  标准化成功率: {summary['success_rate']:.1%}")
        
        # ========== 准备人工校验 ==========
        # 收集需要人工审核的项目
        for i, n in enumerate(normalized):
            if n.confidence < 0.8 or not n.ambiguity_resolved:
                result.needs_review.append({
                    "index": i,
                    "original": n.original,
                    "normalized": n.normalized,
                    "issue": "模糊表述未解决" if not n.ambiguity_resolved else "置信度低",
                    "suggested_checkpoints": n.checkpoints
                })
        
        if result.needs_review:
            logger.info(f"  {len(result.needs_review)} 条需要人工审核")
        
        return result
    
    def process_criteria(
        self,
        criteria: List[Dict],
        use_llm: bool = True
    ) -> IntegratedResult:
        """
        处理已提取的评分标准
        
        跳过表格解析，直接进行语义标准化
        """
        result = IntegratedResult(raw_criteria=criteria)
        result.structured_criteria = criteria
        
        # 标准化
        from .rule_normalizer import normalize_scoring_rules
        
        normalized, summary = normalize_scoring_rules(
            criteria,
            llm_client=self.llm_client if use_llm else None
        )
        
        result.normalized_criteria = [n.to_dict() for n in normalized]
        result.normalization_summary = summary
        
        # 收集待审核项
        for i, n in enumerate(normalized):
            if n.confidence < 0.8 or not n.ambiguity_resolved:
                result.needs_review.append({
                    "index": i,
                    "original": n.original,
                    "normalized": n.normalized,
                    "issue": "模糊表述未解决" if not n.ambiguity_resolved else "置信度低",
                    "suggested_checkpoints": n.checkpoints
                })
        
        return result


# ==================== 人工校验界面 ====================

def st_integrated_normalization(st_module, pdf_path: str = None, criteria: List[Dict] = None):
    """
    整合版标准化界面
    
    显示完整流程：
    1. 数据结构化结果
    2. 语义明确化结果
    3. 人工校验（最后一步）
    """
    st_module.header("📊 评分规则标准化")
    
    # 初始化
    normalizer = IntegratedNormalizer()
    
    # 执行处理
    if pdf_path:
        result = normalizer.process_pdf(pdf_path)
    elif criteria:
        result = normalizer.process_criteria(criteria)
    else:
        st_module.warning("请提供 PDF 文件或评分标准列表")
        return None
    
    # ========== 步骤1: 数据结构化 ==========
    with st_module.expander("📝 步骤1: 数据结构化", expanded=False):
        st_module.write(f"**提取到 {len(result.structured_criteria)} 条评分标准**")
        
        if result.structure_errors:
            st_module.warning(f"解析问题: {', '.join(result.structure_errors)}")
        
        # 显示原始数据
        if result.structured_criteria:
            import pandas as pd
            df = pd.DataFrame(result.structured_criteria)
            st_module.dataframe(df, use_container_width=True)
    
    # ========== 步骤2: 语义明确化 ==========
    with st_module.expander("🔍 步骤2: 语义明确化", expanded=True):
        col1, col2, col3 = st_module.columns(3)
        
        col1.metric("总数", result.normalization_summary.get('total', 0))
        col2.metric("已标准化", result.normalization_summary.get('resolved', 0))
        col3.metric("成功率", f"{result.normalization_summary.get('success_rate', 0):.0%}")
        
        # 显示标准化结果
        if result.normalized_criteria:
            for i, nc in enumerate(result.normalized_criteria[:10]):
                with st_module.container():
                    col1, col2 = st_module.columns([1, 3])
                    
                    with col1:
                        st_module.write(f"**{nc.get('original', '')}**")
                        st_module.write(f"分值: {nc.get('max_score', 0)}")
                    
                    with col2:
                        st_module.write(f"→ **{nc.get('normalized', '')}**")
                        
                        metrics = nc.get('metrics', [])
                        if metrics:
                            st_module.write(f"指标: {', '.join([m.get('name', '') for m in metrics])}")
                        
                        checkpoints = nc.get('checkpoints', [])
                        if checkpoints:
                            st_module.write(f"检查点: {'; '.join(checkpoints[:3])}")
                    
                    st_module.divider()
    
    # ========== 步骤3: 人工校验 ==========
    if result.needs_review:
        st_module.header("✏️ 步骤3: 人工校验")
        st_module.warning(f"以下 {len(result.needs_review)} 条需要人工确认")
        
        for item in result.needs_review:
            with st_module.container():
                col1, col2 = st_module.columns([2, 3])
                
                with col1:
                    st_module.write(f"**原始**: {item['original']}")
                    st_module.write(f"**问题**: {item['issue']}")
                
                with col2:
                    # 允许用户编辑
                    new_normalized = st_module.text_input(
                        "标准化表述",
                        value=item['normalized'],
                        key=f"norm_{item['index']}"
                    )
                    
                    new_checkpoints = st_module.text_area(
                        "检查点（每行一个）",
                        value='\n'.join(item.get('suggested_checkpoints', [])),
                        key=f"check_{item['index']}"
                    )
                    
                    if st_module.button("确认", key=f"confirm_{item['index']}"):
                        # 更新结果
                        result.normalized_criteria[item['index']]['normalized'] = new_normalized
                        result.normalized_criteria[item['index']]['checkpoints'] = new_checkpoints.split('\n')
                        st_module.success("已更新")
    
    return result


# ==================== 一站式处理 ====================

def normalize_pdf_scoring_rules(pdf_path: str, use_llm: bool = True) -> Tuple[List[Dict], List[str]]:
    """
    一站式处理 PDF 评分规则
    
    完整流程：表格解析 → 规则标准化
    
    Returns:
        (标准化后的评分标准列表, 需人工审核的项目列表)
    """
    normalizer = IntegratedNormalizer()
    result = normalizer.process_pdf(pdf_path, use_llm)
    
    return result.normalized_criteria, result.needs_review