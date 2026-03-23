#!/usr/bin/env python3
"""
后台任务测试 + Streamlit 集成示例
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from tasks import (
    get_task_queue, 
    submit_parse_task, 
    TaskStatus
)


def test_background_task():
    """测试后台任务"""
    print("=" * 60)
    print("后台任务测试")
    print("=" * 60)
    
    # 测试文件
    test_file = "./sample_data/tenders/guangdong_tender_2024.pdf"
    
    if not Path(test_file).exists():
        print(f"测试文件不存在: {test_file}")
        return
    
    # 提交任务
    print(f"\n提交任务: 解析 {test_file}")
    task_id = submit_parse_task(test_file)
    print(f"任务ID: {task_id}")
    
    # 轮询状态
    import time
    queue = get_task_queue()
    
    while True:
        task = queue.get_status(task_id)
        
        if not task:
            print("任务不存在")
            break
        
        print(f"  状态: {task.status.value} | 进度: {task.progress}%")
        
        if task.status == TaskStatus.COMPLETED:
            print("\n✅ 任务完成!")
            result = task.result
            print(f"  文件: {result['file_name']}")
            print(f"  页数: {result['total_pages']}")
            print(f"  评分标准: {len(result['scoring_criteria'])} 条")
            break
        
        elif task.status == TaskStatus.FAILED:
            print(f"\n❌ 任务失败: {task.error}")
            break
        
        time.sleep(0.5)
    
    # 清理
    queue.cleanup(max_age_hours=1)


def test_concurrent():
    """测试并发任务"""
    print("\n" + "=" * 60)
    print("并发任务测试")
    print("=" * 60)
    
    queue = get_task_queue()
    
    # 提交多个任务
    test_files = [
        "./sample_data/tenders/guangdong_tender_2024.pdf",
        "./sample_data/tenders/beijing_tender_2022.pdf"
    ]
    
    task_ids = []
    for f in test_files:
        if Path(f).exists():
            task_id = queue.submit(
                task_type="parse_pdf",
                params={"file_path": f},
                handler=lambda p, up: {"status": "ok"}  # 简化测试
            )
            task_ids.append(task_id)
            print(f"提交任务: {task_id}")
    
    # 同时查询多个任务状态
    import time
    print("\n轮询所有任务...")
    for _ in range(5):
        for task_id in task_ids:
            task = queue.get_status(task_id)
            if task:
                print(f"  {task_id}: {task.status.value} ({task.progress}%)")
        time.sleep(0.3)


def test_streamlit_usage():
    """打印 Streamlit 使用示例"""
    print("\n" + "=" * 60)
    print("Streamlit 集成示例代码")
    print("=" * 60)
    
    code = '''
import streamlit as st
from tasks import submit_parse_task, st_poll_task

# 上传文件
uploaded_file = st.file_uploader("上传招标文件", type=["pdf"])

if uploaded_file and st.button("解析"):
    # 保存上传文件
    file_path = f"./uploads/{uploaded_file.name}"
    with open(file_path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    
    # 提交后台任务（不阻塞）
    task_id = submit_parse_task(file_path)
    st.info(f"任务已提交: {task_id}")
    
    # 轮询等待结果
    result = st_poll_task(st, task_id, timeout=300)
    
    if result:
        st.success(f"解析完成: {result['total_pages']}页")
        st.json(result)
'''
    print(code)


if __name__ == "__main__":
    test_background_task()
    test_concurrent()
    test_streamlit_usage()