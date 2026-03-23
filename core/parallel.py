# core/parallel.py
"""
并行处理工具

加速处理多个评分项
"""

import concurrent.futures
from typing import List, Dict, Any, Callable, Optional
import logging
import time

logger = logging.getLogger(__name__)


def process_in_parallel(
    items: List[Any],
    process_func: Callable[[Any], Any],
    max_workers: int = 4,
    on_progress: Optional[Callable[[int, int], None]] = None
) -> List[Any]:
    """
    并行处理列表项
    
    Args:
        items: 要处理的项列表
        process_func: 处理函数
        max_workers: 最大并行数
        on_progress: 进度回调 (current, total)
    
    Returns:
        处理结果列表
    """
    results = [None] * len(items)
    completed = 0
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_to_index = {
            executor.submit(process_func, item): i 
            for i, item in enumerate(items)
        }
        
        # 收集结果
        for future in concurrent.futures.as_completed(future_to_index):
            index = future_to_index[future]
            try:
                results[index] = future.result()
            except Exception as e:
                logger.error(f"并行处理失败 (index {index}): {e}")
                results[index] = {"error": str(e)}
            
            completed += 1
            if on_progress:
                on_progress(completed, len(items))
    
    return results


def process_with_rate_limit(
    items: List[Any],
    process_func: Callable[[Any], Any],
    rpm: int = 60,
    on_progress: Optional[Callable[[int, int], None]] = None
) -> List[Any]:
    """
    带速率限制的并行处理
    
    Args:
        items: 要处理的项列表
        process_func: 处理函数
        rpm: 每分钟请求数限制
        on_progress: 进度回调
    
    Returns:
        处理结果列表
    """
    results = []
    interval = 60.0 / rpm  # 每次请求的间隔（秒）
    
    for i, item in enumerate(items):
        start_time = time.time()
        
        try:
            result = process_func(item)
            results.append(result)
        except Exception as e:
            logger.error(f"处理失败 (index {i}): {e}")
            results.append({"error": str(e)})
        
        # 进度回调
        if on_progress:
            on_progress(i + 1, len(items))
        
        # 速率限制
        elapsed = time.time() - start_time
        if elapsed < interval:
            time.sleep(interval - elapsed)
    
    return results


class BatchProcessor:
    """
    批量处理器
    
    支持分批处理，避免内存溢出
    """
    
    def __init__(
        self,
        batch_size: int = 10,
        max_workers: int = 4,
        rpm_limit: int = 60
    ):
        self.batch_size = batch_size
        self.max_workers = max_workers
        self.rpm_limit = rpm_limit
    
    def process(
        self,
        items: List[Any],
        process_func: Callable[[Any], Any],
        on_batch: Optional[Callable[[int, int], None]] = None
    ) -> List[Any]:
        """
        分批处理
        
        Args:
            items: 要处理的项
            process_func: 处理函数
            on_batch: 批次进度回调
        
        Returns:
            所有结果
        """
        all_results = []
        total_batches = (len(items) + self.batch_size - 1) // self.batch_size
        
        for batch_idx in range(total_batches):
            start = batch_idx * self.batch_size
            end = min(start + self.batch_size, len(items))
            batch = items[start:end]
            
            # 并行处理当前批次
            batch_results = process_in_parallel(
                batch,
                process_func,
                max_workers=self.max_workers
            )
            
            all_results.extend(batch_results)
            
            if on_batch:
                on_batch(batch_idx + 1, total_batches)
        
        return all_results