# ui/analysis_buttons.py
"""
分析按钮组件

借鉴 Streamlit RFP Analyzer 的设计：
- 提供多种分析维度选择
- 按钮组布局
- 清晰的视觉层次
"""

import streamlit as st
from typing import Dict, Optional


def render_analysis_buttons(
    show_all: bool = True,
    show_requirements: bool = True,
    show_timeline: bool = True,
    show_compliance: bool = True,
    show_disqualification: bool = True,
    show_scoring: bool = True
) -> Dict[str, bool]:
    """
    渲染分析按钮组
    
    Args:
        show_all: 是否显示"全面分析"按钮
        show_requirements: 是否显示"需求分析"按钮
        show_timeline: 是否显示"时间线"按钮
        show_compliance: 是否显示"合规检查"按钮
        show_disqualification: 是否显示"废标检测"按钮
        show_scoring: 是否显示"评分预测"按钮
    
    Returns:
        按钮点击状态字典
    """
    result = {}
    
    # 第一行：主要分析
    cols = st.columns(3)
    
    with cols[0]:
        if show_all:
            result["analyze_all"] = st.button(
                "全面分析",
                use_container_width=True,
                help="分析全部内容，生成完整应答"
            )
        else:
            result["analyze_all"] = False
    
    with cols[1]:
        if show_requirements:
            result["analyze_req"] = st.button(
                "需求分析",
                use_container_width=True,
                help="提取技术要求和资质要求"
            )
        else:
            result["analyze_req"] = False
    
    with cols[2]:
        if show_timeline:
            result["analyze_timeline"] = st.button(
                "时间线",
                use_container_width=True,
                help="分析关键时间节点"
            )
        else:
            result["analyze_timeline"] = False
    
    # 第二行：风险检查
    cols2 = st.columns(3)
    
    with cols2[0]:
        if show_compliance:
            result["analyze_compliance"] = st.button(
                "合规检查",
                use_container_width=True,
                help="检查响应是否符合招标要求"
            )
        else:
            result["analyze_compliance"] = False
    
    with cols2[1]:
        if show_disqualification:
            result["analyze_disqualification"] = st.button(
                "废标检测",
                use_container_width=True,
                type="secondary",
                help="检测可能导致废标的问题（核心功能）"
            )
        else:
            result["analyze_disqualification"] = False
    
    with cols2[2]:
        if show_scoring:
            result["analyze_score"] = st.button(
                "评分预测",
                use_container_width=True,
                help="预测投标得分和竞争力"
            )
        else:
            result["analyze_score"] = False
    
    return result


def render_quick_actions() -> Optional[str]:
    """
    渲染快捷操作按钮
    
    Returns:
        点击的操作名称，如果没有点击返回 None
    """
    cols = st.columns(4)
    
    with cols[0]:
        if st.button("保存草稿", use_container_width=True, help="保存当前应答草稿"):
            return "save_draft"
    
    with cols[1]:
        if st.button("导出 Word", use_container_width=True, help="导出为 Word 文档"):
            return "export_word"
    
    with cols[2]:
        if st.button("导出报告", use_container_width=True, help="导出审核报告"):
            return "export_report"
    
    with cols[3]:
        if st.button("重新生成", use_container_width=True, help="重新生成应答内容"):
            return "regenerate"
    
    return None


def render_confidence_display(confidence_score):
    """
    渲染置信度显示
    
    Args:
        confidence_score: ConfidenceScore 对象
    """
    st.markdown("### 📊 内容置信度")
    
    # 总体置信度
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "总体置信度",
            f"{confidence_score.overall:.0%}",
            delta=None
        )
    
    with col2:
        st.metric(
            "知识库匹配",
            f"{confidence_score.knowledge_match:.0%}"
        )
    
    with col3:
        st.metric(
            "完整性",
            f"{confidence_score.completeness:.0%}"
        )
    
    with col4:
        st.metric(
            "合规性",
            f"{confidence_score.compliance:.0%}"
        )
    
    # 低置信度部分提示
    if confidence_score.low_confidence_sections:
        st.warning("⚠️ 以下部分需要人工复核：")
        for section in confidence_score.low_confidence_sections:
            st.markdown(f"- {section}")
    
    # 人工复核清单
    checklist = confidence_score.get_review_checklist()
    if checklist:
        with st.expander("📝 人工复核清单"):
            for item in checklist:
                st.markdown(item)