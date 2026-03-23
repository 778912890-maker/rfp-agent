# ui/styles.py
"""
现代中性风格 CSS 样式

借鉴现代 SaaS 产品设计：
- 黑白灰主色调
- 静谧蓝强调色
- 简洁干净的视觉
"""

import streamlit as st


def apply_modern_styles():
    """应用现代中性风格样式"""
    
    st.markdown("""
<style>
    /* ===== 色彩变量 ===== */
    :root {
        --bg-primary: #FFFFFF;
        --bg-secondary: #FAFAFA;
        --bg-tertiary: #F4F4F5;
        --text-primary: #1F2937;
        --text-secondary: #6B7280;
        --text-muted: #9CA3AF;
        --accent: #3B82F6;
        --accent-hover: #2563EB;
        --accent-light: #DBEAFE;
        --border: #E5E7EB;
        --border-light: #F3F4F6;
        --shadow-sm: 0 1px 2px rgba(0,0,0,0.05);
        --shadow-md: 0 4px 6px -1px rgba(0,0,0,0.05);
        --shadow-lg: 0 10px 15px -3px rgba(0,0,0,0.05);
        --radius-sm: 6px;
        --radius-md: 8px;
        --radius-lg: 12px;
        
        /* 状态颜色 */
        --success: #10B981;
        --warning: #F59E0B;
        --error: #EF4444;
        --info: #3B82F6;
    }
    
    /* ===== 字体 ===== */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    
    * {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Inter", "Microsoft YaHei", sans-serif !important;
    }
    
    /* ===== 隐藏默认元素 ===== */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    .stDeployButton { display: none; }
    
    /* ===== 全局布局 ===== */
    .stApp {
        background: var(--bg-primary);
        color: var(--text-primary);
    }
    
    /* ===== 标题样式 ===== */
    h1 {
        font-size: 1.75rem !important;
        font-weight: 600 !important;
        color: var(--text-primary) !important;
        margin-bottom: 1.5rem !important;
    }
    
    h2 {
        font-size: 1.25rem !important;
        font-weight: 600 !important;
        color: var(--text-primary) !important;
    }
    
    h3 {
        font-size: 1rem !important;
        font-weight: 600 !important;
        color: var(--text-secondary) !important;
    }
    
    /* ===== 侧边栏 ===== */
    [data-testid="stSidebar"] {
        background: var(--bg-primary) !important;
        border-right: 1px solid var(--border-light) !important;
        padding: 1.5rem 1rem !important;
    }
    
    [data-testid="stSidebar"] .element-container {
        margin-bottom: 0.75rem !important;
    }
    
    /* ===== 按钮样式 ===== */
    .stButton button {
        background: var(--accent) !important;
        color: white !important;
        border: none !important;
        border-radius: var(--radius-md) !important;
        padding: 0.5rem 1rem !important;
        font-weight: 500 !important;
        transition: background-color 0.2s ease, box-shadow 0.2s ease !important;
        box-shadow: var(--shadow-sm) !important;
    }
    
    .stButton button:hover {
        background: var(--accent-hover) !important;
        box-shadow: var(--shadow-md) !important;
    }
    
    .stButton button:focus-visible {
        outline: 2px solid var(--accent) !important;
        outline-offset: 2px !important;
    }
    
    .stButton button:active {
        transform: scale(0.98) !important;
    }
    
    /* 次要按钮 */
    .stButton button[kind="secondary"] {
        background: var(--bg-tertiary) !important;
        color: var(--text-primary) !important;
        border: 1px solid var(--border) !important;
    }
    
    .stButton button[kind="secondary"]:hover {
        background: var(--border-light) !important;
    }
    
    /* ===== 文件上传 ===== */
    [data-testid="stFileUploader"] {
        border: 2px dashed var(--border) !important;
        border-radius: var(--radius-lg) !important;
        padding: 1.5rem !important;
        background: var(--bg-secondary) !important;
        transition: all 0.2s ease !important;
    }
    
    [data-testid="stFileUploader"]:hover {
        border-color: var(--accent) !important;
        background: var(--accent-light) !important;
    }
    
    /* ===== 输入框 ===== */
    .stTextInput input,
    .stTextArea textarea {
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-md) !important;
        padding: 0.5rem 0.75rem !important;
        transition: all 0.2s ease !important;
    }
    
    .stTextInput input:focus,
    .stTextArea textarea:focus {
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 3px var(--accent-light) !important;
    }
    
    /* ===== 选择框 ===== */
    .stSelectbox > div > div {
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-md) !important;
    }
    
    /* ===== 卡片样式 ===== */
    .card {
        background: var(--bg-primary);
        border: 1px solid var(--border);
        border-radius: var(--radius-lg);
        padding: 1.25rem;
        margin-bottom: 1rem;
        box-shadow: var(--shadow-sm);
    }
    
    .card-header {
        font-weight: 600;
        color: var(--text-primary);
        margin-bottom: 0.75rem;
        padding-bottom: 0.75rem;
        border-bottom: 1px solid var(--border-light);
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }
    
    /* SVG 图标样式 */
    svg {
        display: inline-block;
        vertical-align: middle;
        flex-shrink: 0;
    }
    
    .icon {
        display: inline-flex;
        align-items: center;
        justify-content: center;
    }
    
    /* ===== 状态徽章 ===== */
    .badge {
        display: inline-block;
        padding: 0.25rem 0.75rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 500;
    }
    
    .badge-success {
        background: #D1FAE5;
        color: #065F46;
    }
    
    .badge-warning {
        background: #FEF3C7;
        color: #92400E;
    }
    
    .badge-error {
        background: #FEE2E2;
        color: #991B1B;
    }
    
    .badge-info {
        background: #DBEAFE;
        color: #1E40AF;
    }
    
    /* ===== 进度条 ===== */
    .stProgress > div > div {
        background: var(--border-light) !important;
        border-radius: 9999px !important;
    }
    
    .stProgress > div > div > div {
        background: var(--accent) !important;
        border-radius: 9999px !important;
    }
    
    /* ===== Expander ===== */
    .streamlit-expanderHeader {
        background: var(--bg-secondary) !important;
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-md) !important;
        padding: 0.75rem 1rem !important;
    }
    
    /* ===== 表格 ===== */
    .stDataFrame {
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-md) !important;
        overflow: hidden !important;
    }
    
    /* ===== 分隔线 ===== */
    hr {
        border: none !important;
        border-top: 1px solid var(--border-light) !important;
        margin: 1.5rem 0 !important;
    }
    
    /* ===== 动画 ===== */
    @media (prefers-reduced-motion: no-preference) {
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(-10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        
        .fade-in {
            animation: fadeIn 0.3s ease;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        .pulse {
            animation: pulse 2s infinite;
        }
    }
    
    /* 尊重用户的动画偏好 */
    @media (prefers-reduced-motion: reduce) {
        .fade-in,
        .pulse {
            animation: none !important;
        }
        
        * {
            transition-duration: 0.01ms !important;
        }
    }
    
    /* ===== 响应式 ===== */
    @media (max-width: 768px) {
        .stApp {
            padding: 0 1rem;
        }
        
        h1 {
            font-size: 1.5rem !important;
        }
    }
</style>
""", unsafe_allow_html=True)