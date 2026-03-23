# ui/sidebar.py
"""
侧边栏组件

包含：
- 文件上传
- 配置选项
- 操作按钮
"""

import streamlit as st
from typing import Optional, Dict, Any
from pathlib import Path
from .icons import icon


def render_sidebar() -> Dict[str, Any]:
    """
    渲染侧边栏
    
    Returns:
        包含用户输入的字典
    """
    result = {}
    
    with st.sidebar:
        # Logo 和标题 - 使用 SVG 图标
        st.markdown(f"""
        <div style="text-align: center; padding: 1rem 0; margin-bottom: 1rem;">
            <div style="font-size: 2rem; color: #3B82F6;">{icon("logo", 32, "#3B82F6")}</div>
            <div style="font-size: 1.25rem; font-weight: 600; color: #1F2937;">RFP Agent</div>
            <div style="font-size: 0.875rem; color: #6B7280;">智能应答助手</div>
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown("---")
        
        # 文件上传
        st.markdown(f"""
        <div style="display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem;">
            {icon("upload", 18, "#6B7280")}
            <span style="font-weight: 600;">上传招标文件</span>
        </div>
        """, unsafe_allow_html=True)
        
        uploaded_file = st.file_uploader(
            "支持 PDF、DOCX、TXT 格式",
            type=["pdf", "docx", "txt"],
            help="上传招标文件，系统将自动解析并生成应答",
            label_visibility="collapsed"
        )
        result["uploaded_file"] = uploaded_file
        
        if uploaded_file:
            st.caption(f"{uploaded_file.name}")
            st.caption(f"{uploaded_file.size / 1024:.1f} KB")
        
        st.markdown("---")
        
        # 配置选项
        st.markdown(f"""
        <div style="display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem;">
            {icon("settings", 18, "#6B7280")}
            <span style="font-weight: 600;">配置选项</span>
        </div>
        """, unsafe_allow_html=True)
        
        # 模型选择
        model = st.selectbox(
            "生成模型",
            options=[
                "deepseek-chat",
                "deepseek-reasoner",
            ],
            index=0,
            help="deepseek-chat: 快速生成 | deepseek-reasoner: 深度推理"
        )
        result["model"] = model
        
        # 最大处理项数
        max_items = st.slider(
            "最大处理项数",
            min_value=5,
            max_value=50,
            value=15,
            step=5,
            help="限制处理的评分项数量，减少 API 调用"
        )
        result["max_items"] = max_items
        
        # 开关选项
        col1, col2 = st.columns(2)
        with col1:
            use_cache = st.toggle("使用缓存", value=True)
            result["use_cache"] = use_cache
        
        with col2:
            enable_review = st.toggle("启用审核", value=False)
            result["enable_review"] = enable_review
        
        st.markdown("---")
        
        # 操作按钮
        st.markdown(f"""
        <div style="display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem;">
            {icon("rocket", 18, "#6B7280")}
            <span style="font-weight: 600;">快捷操作</span>
        </div>
        """, unsafe_allow_html=True)
        
        if st.button("开始生成应答", use_container_width=True, type="primary", help="生成投标应答内容"):
            result["action"] = "generate"
        
        if st.button("废标风险检测", use_container_width=True, help="检测可能导致废标的问题"):
            result["action"] = "check_disqualification"
        
        if st.button("评分预测", use_container_width=True, help="预测投标得分"):
            result["action"] = "predict_score"
        
        st.markdown("---")
        
        # 底部信息
        st.markdown("""
        <div style="text-align: center; color: #9CA3AF; font-size: 0.75rem; padding-top: 1rem;">
            <div>RFP Agent v2.0</div>
            <div>Powered by DeepSeek</div>
        </div>
        """, unsafe_allow_html=True)
    
    return result


def render_progress_sidebar(step: str, total: int, current: int):
    """
    渲染进度条
    
    Args:
        step: 当前步骤描述
        total: 总步骤数
        current: 当前步骤
    """
    with st.sidebar:
        progress = current / total
        st.progress(progress)
        st.caption(f"⏳ {step} ({current}/{total})")


def render_cache_stats_sidebar():
    """渲染缓存统计"""
    with st.sidebar:
        st.markdown("---")
        st.markdown("#### 📈 会话统计")
        
        if "api_calls" in st.session_state:
            st.metric("API 调用次数", st.session_state.api_calls)
        
        if "cache_hits" in st.session_state:
            st.metric("缓存命中", st.session_state.cache_hits)