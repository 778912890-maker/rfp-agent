# ui/main_panel.py
"""
主面板组件

包含：
- 结果展示
- 草稿编辑
- 报告显示
"""

import streamlit as st
from typing import Dict, Any, List, Optional
from pathlib import Path
from .icons import icon


def render_main_panel(state: Optional[Dict[str, Any]] = None):
    """渲染主面板"""
    if state is None:
        render_welcome_page()
        return
    
    stage = state.get("stage", "init")
    
    if stage == "error":
        render_error_page(state.get("error", "未知错误"))
    elif stage == "parse":
        render_parsing_page(state)
    elif stage in ["retrieve", "generate"]:
        render_processing_page(state)
    elif stage == "review":
        render_review_page(state)
    elif stage == "finalize":
        render_result_page(state)
    else:
        render_welcome_page()


def render_welcome_page():
    """渲染欢迎页面"""
    # Logo 和标题
    st.markdown(f"""
    <div style="text-align: center; padding: 3rem 1rem;">
        <div style="margin-bottom: 1rem;">{icon("logo", 64, "#3B82F6")}</div>
        <h1 style="font-size: 2rem; margin-bottom: 0.5rem;">欢迎使用 RFP Agent</h1>
        <p style="color: #6B7280; font-size: 1.125rem; margin-bottom: 2rem;">
            智能投标应答助手，让标书编写更高效
        </p>
    </div>
    """, unsafe_allow_html=True)
    
    # 功能介绍卡片
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.markdown(f"""
        <div class="card">
            <div class="card-header">
                <span style="color: #3B82F6;">{icon("document", 20, "#3B82F6")}</span>
                智能解析
            </div>
            <p style="color: #6B7280; font-size: 0.875rem;">
                自动解析招标文件，提取评分标准、资质要求
            </p>
        </div>
        """, unsafe_allow_html=True)
    
    with col2:
        st.markdown(f"""
        <div class="card">
            <div class="card-header">
                <span style="color: #10B981;">{icon("target", 20, "#10B981")}</span>
                智能应答
            </div>
            <p style="color: #6B7280; font-size: 0.875rem;">
                基于知识库自动生成应答内容，支持多轮审核优化
            </p>
        </div>
        """, unsafe_allow_html=True)
    
    with col3:
        st.markdown(f"""
        <div class="card">
            <div class="card-header">
                <span style="color: #F59E0B;">{icon("warning", 20, "#F59E0B")}</span>
                废标检测
            </div>
            <p style="color: #6B7280; font-size: 0.875rem;">
                自动检测废标风险，提供解决方案，避免白做工
            </p>
        </div>
        """, unsafe_allow_html=True)
    
    st.markdown("---")
    
    # 使用说明
    with st.expander("使用说明"):
        st.markdown("""
        ### 快速开始
        
        1. **上传招标文件** - 在左侧边栏上传 PDF、DOCX 或 TXT 格式的招标文件
        2. **选择分析类型** - 点击分析按钮，选择需要的分析维度
        3. **查看结果** - 系统自动生成应答或检测报告
        4. **导出下载** - 满意后导出 Word 文档或审核报告
        
        ### 核心功能
        
        - **废标检测**：检测可能导致废标的问题，这是最核心的功能
        - **智能应答**：基于知识库自动生成应答内容
        - **置信度评分**：告诉你哪些内容需要人工复核
        - **审核循环**：自动审核优化，最多 3 次
        
        ### 提示
        
        - 建议先做**废标检测**，确保不会因低级错误被废标
        - 开启**审核循环**可以获得更高质量的内容
        - 使用**缓存**可以节省 API 调用成本
        """)


def render_error_page(error: str):
    """渲染错误页面"""
    st.error(f"处理失败: {error}")
    st.info("请检查文件格式是否正确，或联系技术支持。")


def render_parsing_page(state: Dict[str, Any]):
    """渲染解析中页面"""
    st.info("正在解析招标文件...")
    with st.spinner("解析中..."):
        st.progress(0.5)


def render_processing_page(state: Dict[str, Any]):
    """渲染处理中页面"""
    stage = state.get("stage", "")
    
    if stage == "retrieve":
        st.info("正在检索知识库...")
    else:
        st.info("正在生成应答内容...")
    
    drafts = state.get("drafts", [])
    max_items = state.get("max_items", 10)
    progress = len(drafts) / max_items if max_items > 0 else 0
    
    st.progress(progress)
    st.caption(f"已处理 {len(drafts)}/{max_items} 项")


def render_review_page(state: Dict[str, Any]):
    """渲染审核页面"""
    st.info("正在审核内容质量...")
    
    reviews = state.get("reviews", [])
    attempt = state.get("attempt", 1)
    
    st.write(f"审核轮次: {attempt}/3")
    
    if reviews:
        latest = reviews[-1]
        st.write(f"得分: {latest.get('score', 0):.0%}")
        if latest.get("feedback"):
            st.write(f"反馈: {latest['feedback']}")


def render_result_page(state: Dict[str, Any]):
    """渲染结果页面"""
    st.success("处理完成！")
    
    # 项目信息
    project_name = state.get("project_name", "")
    if project_name:
        st.markdown(f"### 项目: {project_name}")
    
    # 置信度显示
    from core.confidence import calculate_confidence
    
    confidence = calculate_confidence(state)
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("总体置信度", f"{confidence.overall:.0%}")
    with col2:
        st.metric("知识匹配", f"{confidence.knowledge_match:.0%}")
    with col3:
        st.metric("完整性", f"{confidence.completeness:.0%}")
    with col4:
        st.metric("合规性", f"{confidence.compliance:.0%}")
    
    # 低置信度警告
    if confidence.low_confidence_sections:
        st.warning("以下部分需要人工复核：")
        for section in confidence.low_confidence_sections:
            st.markdown(f"- {section}")
    
    st.markdown("---")
    
    # 草稿内容
    drafts = state.get("drafts", [])
    if drafts:
        st.markdown("### 应答内容")
        
        for i, draft in enumerate(drafts, 1):
            with st.expander(f"**{i}. {draft.get('title', '未知章节')}**"):
                content = draft.get("content", "")
                if content:
                    st.markdown(content)
                else:
                    st.info("暂无内容")
                
                if draft.get("risk_flags"):
                    st.warning("风险标记: " + ", ".join(draft["risk_flags"]))
                
                if draft.get("source_refs"):
                    st.caption("来源: " + ", ".join(draft["source_refs"]))
    else:
        st.info("暂无应答内容，请先上传招标文件并点击分析按钮")


def render_disqualification_report(report):
    """渲染废标检测报告"""
    st.markdown("### 废标风险检测报告")
    
    # 总体结果
    if report.is_qualified:
        st.success("检测通过，未发现废标风险")
    else:
        st.error(f"发现 {len(report.critical_issues)} 个废标风险，必须立即处理！")
    
    # 致命问题
    if report.critical_issues:
        st.markdown("#### 致命问题")
        for i, issue in enumerate(report.critical_issues, 1):
            with st.container():
                st.markdown(f"""
                <div class="card" style="border-left: 4px solid #EF4444;">
                    <div style="font-weight: 600; margin-bottom: 0.5rem;">
                        {i}. {issue.description}
                    </div>
                    <div style="color: #6B7280; font-size: 0.875rem;">
                        <strong>影响:</strong> {issue.impact}<br>
                        <strong>解决:</strong> {issue.solution}
                    </div>
                </div>
                """, unsafe_allow_html=True)
    
    # 警告
    if report.warnings:
        st.markdown("#### 警告")
        for i, issue in enumerate(report.warnings, 1):
            with st.container():
                st.markdown(f"""
                <div class="card" style="border-left: 4px solid #F59E0B;">
                    <div style="font-weight: 600; margin-bottom: 0.5rem;">
                        {i}. {issue.description}
                    </div>
                    <div style="color: #6B7280; font-size: 0.875rem;">
                        <strong>影响:</strong> {issue.impact}<br>
                        <strong>解决:</strong> {issue.solution}
                    </div>
                </div>
                """, unsafe_allow_html=True)
    
    # 导出按钮
    col1, col2 = st.columns(2)
    with col1:
        if st.button("导出检测报告", use_container_width=True):
            st.info("报告已生成，请查看下载目录")
    
    with col2:
        if st.button("生成复核清单", use_container_width=True):
            st.markdown("### 人工复核清单")
            for issue in report.critical_issues:
                st.markdown(f"- [ ] {issue.description}: {issue.solution}")
            for issue in report.warnings:
                st.markdown(f"- [ ] {issue.description}: {issue.solution}")