# parser/table_detection/manual_verify.py
"""
表格解析人工校验接口

解决：如果自动解析失败，提供人工校验界面

功能：
1. 显示解析结果
2. 允许用户修正
3. 导出/导入校验结果
"""

from typing import List, Dict, Optional
from dataclasses import dataclass, field
import json
from datetime import datetime


@dataclass
class VerificationResult:
    """校验结果"""
    table_id: str
    original_data: List[List[str]]    # 原始数据
    corrected_data: List[List[str]]   # 修正后数据
    is_verified: bool = False
    verified_by: str = ""
    verified_at: str = ""
    notes: str = ""


class ManualVerificationHelper:
    """
    人工校验助手
    
    当自动解析失败或不确定时，提供人工校验接口
    """
    
    def __init__(self):
        self.results: Dict[str, VerificationResult] = {}
    
    def create_verification_task(
        self, 
        table_id: str, 
        data: List[List[str]]
    ) -> VerificationResult:
        """创建校验任务"""
        result = VerificationResult(
            table_id=table_id,
            original_data=data,
            corrected_data=[row.copy() for row in data]
        )
        self.results[table_id] = result
        return result
    
    def update_cell(
        self, 
        table_id: str, 
        row: int, 
        col: int, 
        new_value: str
    ) -> bool:
        """更新单元格"""
        if table_id not in self.results:
            return False
        
        result = self.results[table_id]
        
        if row < len(result.corrected_data) and col < len(result.corrected_data[row]):
            result.corrected_data[row][col] = new_value
            return True
        
        return False
    
    def mark_verified(
        self, 
        table_id: str, 
        verified_by: str = "user",
        notes: str = ""
    ) -> bool:
        """标记为已校验"""
        if table_id not in self.results:
            return False
        
        result = self.results[table_id]
        result.is_verified = True
        result.verified_by = verified_by
        result.verified_at = datetime.now().isoformat()
        result.notes = notes
        
        return True
    
    def get_unverified(self) -> List[VerificationResult]:
        """获取未校验的任务"""
        return [r for r in self.results.values() if not r.is_verified]
    
    def export_results(self) -> str:
        """导出校验结果（JSON）"""
        data = {
            "exported_at": datetime.now().isoformat(),
            "results": []
        }
        
        for result in self.results.values():
            data["results"].append({
                "table_id": result.table_id,
                "original_data": result.original_data,
                "corrected_data": result.corrected_data,
                "is_verified": result.is_verified,
                "verified_by": result.verified_by,
                "verified_at": result.verified_at,
                "notes": result.notes
            })
        
        return json.dumps(data, ensure_ascii=False, indent=2)
    
    def import_results(self, json_str: str) -> int:
        """导入校验结果"""
        data = json.loads(json_str)
        count = 0
        
        for item in data.get("results", []):
            table_id = item["table_id"]
            
            self.results[table_id] = VerificationResult(
                table_id=table_id,
                original_data=item["original_data"],
                corrected_data=item["corrected_data"],
                is_verified=item["is_verified"],
                verified_by=item.get("verified_by", ""),
                verified_at=item.get("verified_at", ""),
                notes=item.get("notes", "")
            )
            count += 1
        
        return count


# ==================== Streamlit 人工校验组件 ====================

def st_table_verification(st_module, tables: List[Dict]):
    """
    表格人工校验组件
    
    用法:
        st_table_verification(st, parsed_tables)
    """
    st_module.header("📋 表格校验")
    
    if not tables:
        st_module.info("没有需要校验的表格")
        return
    
    helper = ManualVerificationHelper()
    
    # 创建校验任务
    for i, table in enumerate(tables):
        table_id = f"table_{i}"
        helper.create_verification_task(table_id, table.get('raw_data', []))
    
    # 显示每个表格
    for i, (table_id, result) in enumerate(helper.results.items()):
        with st_module.expander(f"表格 {i+1}", expanded=(i == 0)):
            st_module.write(f"**状态**: {'✅ 已校验' if result.is_verified else '⏳ 待校验'}")
            
            # 显示原始数据
            st_module.subheader("原始数据")
            
            import pandas as pd
            df = pd.DataFrame(result.original_data)
            st_module.dataframe(df, use_container_width=True)
            
            # 编辑修正数据
            st_module.subheader("修正数据")
            
            # 简化：显示可编辑的文本区域
            corrected_json = st_module.text_area(
                "修正后的数据（JSON格式）",
                value=json.dumps(result.corrected_data, ensure_ascii=False, indent=2),
                height=200,
                key=f"edit_{table_id}"
            )
            
            try:
                corrected = json.loads(corrected_json)
                result.corrected_data = corrected
            except:
                st_module.error("JSON 格式错误")
            
            # 标记校验完成
            if st_module.button(f"标记为已校验", key=f"verify_{table_id}"):
                helper.mark_verified(table_id)
                st_module.success("已标记为校验完成")
                st_module.rerun()
    
    # 统计
    verified_count = sum(1 for r in helper.results.values() if r.is_verified)
    st_module.metric("校验进度", f"{verified_count}/{len(helper.results)}")


# ==================== 导出评分标准模板 ====================

def export_scoring_template() -> str:
    """
    导出评分标准模板
    
    当解析失败时，用户可以手动填写
    """
    template = """# 评分标准模板

请按照以下格式填写评分标准：

## 报价部分（XX分）

| 序号 | 评分项 | 分值 | 评分说明 |
|------|--------|------|----------|
| 1 | 报价合理性 | XX分 | 报价在预算范围内得满分 |
| 2 | ... | ...分 | ... |

## 技术部分（XX分）

| 序号 | 评分项 | 分值 | 评分说明 |
|------|--------|------|----------|
| 1 | 技术方案完整性 | XX分 | 包含架构、功能、实施计划 |
| 2 | ... | ...分 | ... |

## 商务部分（XX分）

| 序号 | 评分项 | 分值 | 评分说明 |
|------|--------|------|----------|
| 1 | 企业资质 | XX分 | ISO9001等 |
| 2 | ... | ...分 | ... |
"""
    return template


def import_manual_scoring(markdown_text: str) -> List[Dict]:
    """
    从用户填写的模板导入评分标准
    
    Args:
        markdown_text: 用户填写的 Markdown 格式评分标准
    
    Returns:
        评分标准列表
    """
    import re
    
    criteria = []
    current_category = "其他"
    
    # 解析类别
    category_pattern = r'##\s*(报价|技术|商务|服务|其他).*?部分'
    
    lines = markdown_text.split('\n')
    
    for line in lines:
        # 检测类别
        cat_match = re.search(category_pattern, line)
        if cat_match:
            current_category = cat_match.group(1)
            continue
        
        # 解析表格行
        if line.startswith('|'):
            cells = [c.strip() for c in line.split('|')[1:-1]]
            
            if len(cells) >= 3 and cells[0].isdigit():
                item = cells[1]
                score_text = cells[2]
                
                # 提取分值
                score_match = re.search(r'(\d+)', score_text)
                if score_match:
                    max_score = int(score_match.group(1))
                    desc = cells[3] if len(cells) > 3 else ""
                    
                    criteria.append({
                        'category': current_category,
                        'item': item,
                        'max_score': max_score,
                        'description': desc,
                        'source': 'manual'
                    })
    
    return criteria