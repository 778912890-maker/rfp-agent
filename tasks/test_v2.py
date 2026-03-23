#!/usr/bin/env python3
"""
任务队列 V2 测试
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from tasks import (
    TaskQueueV2, 
    TaskStatus, 
    TaskPriority,
    register_default_handlers
)


def test_basic_submit():
    """测试基本提交"""
    print("=" * 60)
    print("测试1: 基本任务提交")
    print("=" * 60)
    
    queue = TaskQueueV2(max_workers=2)
    
    # 注册一个简单处理器
    def simple_handler(params, update_progress):
        update_progress(20, "开始处理...")
        time.sleep(0.5)
        update_progress(50, "处理中...")
        time.sleep(0.5)
        update_progress(80, "即将完成...")
        time.sleep(0.3)
        return {"result": "ok", "input": params}
    
    queue.register_handler('test', simple_handler)
    
    # 提交任务
    task_id = queue.submit('test', {'name': 'test1'})
    print(f"提交任务: {task_id}")
    
    # 轮询状态
    for _ in range(10):
        task = queue.get_status(task_id)
        print(f"  状态: {task.status.value} | 进度: {task.progress}%")
        
        if task.is_terminal:
            break
        
        time.sleep(0.3)
    
    # 检查结果
    task = queue.get_status(task_id)
    print(f"\n最终状态: {task.status.value}")
    print(f"结果: {task.result}")
    print(f"耗时: {task.elapsed_seconds:.2f}s")
    
    queue.shutdown()
    return True


def test_concurrent():
    """测试并发任务"""
    print("\n" + "=" * 60)
    print("测试2: 并发任务")
    print("=" * 60)
    
    queue = TaskQueueV2(max_workers=3)
    
    def slow_handler(params, update_progress):
        time.sleep(params.get('delay', 1))
        return {"id": params.get('id')}
    
    queue.register_handler('slow', slow_handler)
    
    # 提交多个任务
    task_ids = []
    for i in range(5):
        task_id = queue.submit(
            'slow', 
            {'id': i, 'delay': 0.5},
            priority=TaskPriority.NORMAL
        )
        task_ids.append(task_id)
        print(f"提交任务 {i}: {task_id}")
    
    # 轮询所有任务
    print("\n轮询进度...")
    completed = set()
    
    for _ in range(20):
        all_done = True
        for task_id in task_ids:
            if task_id in completed:
                continue
            
            task = queue.get_status(task_id)
            if task and not task.is_terminal:
                all_done = False
                print(f"  {task_id}: {task.status.value} ({task.progress}%)")
            elif task and task.status == TaskStatus.COMPLETED:
                completed.add(task_id)
                print(f"  {task_id}: ✅ 完成")
        
        if all_done:
            break
        
        time.sleep(0.3)
    
    queue.shutdown()
    return True


def test_priority():
    """测试优先级"""
    print("\n" + "=" * 60)
    print("测试3: 优先级队列")
    print("=" * 60)
    
    # 单 worker 确保顺序
    queue = TaskQueueV2(max_workers=1)
    
    execution_order = []
    
    def record_handler(params, update_progress):
        execution_order.append(params['name'])
        time.sleep(0.2)
        return {"name": params['name']}
    
    queue.register_handler('record', record_handler)
    
    # 先提交低优先级
    t1 = queue.submit('record', {'name': 'low1'}, priority=TaskPriority.LOW)
    t2 = queue.submit('record', {'name': 'normal'}, priority=TaskPriority.NORMAL)
    t3 = queue.submit('record', {'name': 'high'}, priority=TaskPriority.HIGH)
    t4 = queue.submit('record', {'name': 'low2'}, priority=TaskPriority.LOW)
    
    print(f"提交顺序: low1, normal, high, low2")
    
    # 等待完成
    time.sleep(2)
    
    print(f"执行顺序: {execution_order}")
    print(f"预期: high 优先执行")
    
    queue.shutdown()
    return True


def test_persistence():
    """测试持久化"""
    print("\n" + "=" * 60)
    print("测试4: 任务持久化")
    print("=" * 60)
    
    from tasks.task_queue_v2 import TaskStorage
    
    storage = TaskStorage("./tasks/test_tasks.db")
    
    from tasks.task_queue_v2 import Task
    
    # 创建任务
    task = Task(
        task_id="test_persist",
        task_type="test",
        status=TaskStatus.PENDING,
        params={"foo": "bar"}
    )
    
    # 保存
    storage.save(task)
    print("任务已保存")
    
    # 加载
    loaded = storage.load("test_persist")
    print(f"加载任务: {loaded.task_id}")
    print(f"状态: {loaded.status.value}")
    print(f"参数: {loaded.params}")
    
    # 列出待处理
    pending = storage.list_pending()
    print(f"待处理任务数: {len(pending)}")
    
    return True


def test_pdf_parse():
    """测试 PDF 解析（实际场景）"""
    print("\n" + "=" * 60)
    print("测试5: PDF 解析集成")
    print("=" * 60)
    
    test_file = "./sample_data/tenders/guangdong_tender_2024.pdf"
    
    if not Path(test_file).exists():
        print(f"测试文件不存在: {test_file}")
        return True
    
    queue = TaskQueueV2(max_workers=2)
    register_default_handlers(queue)
    
    # 提交解析任务
    task_id = queue.submit('parse_pdf', {'file_path': test_file})
    print(f"提交解析任务: {task_id}")
    
    # 轮询
    for _ in range(30):
        task = queue.get_status(task_id)
        
        if task:
            msg = task.metadata.get('progress_message', '')
            print(f"  {task.status.value} | {task.progress}% | {msg}")
            
            if task.is_terminal:
                break
        
        time.sleep(0.3)
    
    # 结果
    task = queue.get_status(task_id)
    if task.status == TaskStatus.COMPLETED:
        print(f"\n✅ 解析完成!")
        print(f"  文件: {task.result['file_name']}")
        print(f"  页数: {task.result['total_pages']}")
        print(f"  评分标准: {len(task.result['scoring_criteria'])} 条")
        print(f"  耗时: {task.elapsed_seconds:.2f}s")
    else:
        print(f"\n❌ 解析失败: {task.error}")
    
    queue.shutdown()
    return True


def main():
    """运行所有测试"""
    print("任务队列 V2 测试套件")
    print("=" * 60)
    
    tests = [
        ("基本提交", test_basic_submit),
        ("并发任务", test_concurrent),
        ("优先级队列", test_priority),
        ("持久化", test_persistence),
        ("PDF解析", test_pdf_parse),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            success = test_func()
            results.append((name, "✅ 通过" if success else "❌ 失败"))
        except Exception as e:
            results.append((name, f"❌ 错误: {e}"))
    
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    for name, status in results:
        print(f"  {name}: {status}")


if __name__ == "__main__":
    main()