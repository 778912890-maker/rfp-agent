# company_knowledge.py - 公司知识库管理

"""
公司知识库：每个公司独立的知识库，数据完全隔离

使用方式：
1. 导入公司案例数据 → 存入本地知识库
2. 检索时只从自己的知识库查询
3. 云端 LLM 只接收检索结果，不存储原始数据
"""

import os
import json
import hashlib
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional
from dataclasses import dataclass, field

os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from knowledge_base import KnowledgeBase


# ==================== 数据模型 ====================

@dataclass
class CompanyCase:
    """公司案例"""
    project_name: str           # 项目名称
    client: str                 # 客户名称
    contract_amount: float      # 合同金额（万元）
    start_date: str            # 开始日期
    end_date: str              # 结束日期
    tech_stack: List[str]       # 技术栈
    description: str            # 项目描述
    highlights: List[str]       # 亮点
    team_size: int = 0          # 团队规模
    industry: str = ""          # 行业


@dataclass
class CompanyCert:
    """公司资质"""
    cert_type: str              # 证书类型（如：ISO9001、CMMI3）
    cert_number: str            # 证书编号
    issue_date: str             # 发证日期
    expiry_date: str            # 有效期至
    issued_by: str              # 发证机构
    scope: str = ""             # 认证范围


@dataclass
class EmployeeCert:
    """员工资质"""
    name: str                   # 姓名
    position: str               # 职位
    cert_type: str              # 证书类型
    cert_number: str            # 证书编号
    issue_date: str = ""        # 发证日期
    skills: List[str] = field(default_factory=list)  # 技能标签


# ==================== 公司知识库 ====================

class CompanyKnowledgeBase:
    """
    公司知识库管理器
    - 每个公司有独立的知识库目录
    - 数据完全隔离，不会泄露给其他公司
    """

    def __init__(self, company_id: str, base_dir: str = "./company_data"):
        """
        初始化公司知识库

        Args:
            company_id: 公司唯一标识（如：company_a、company_b）
            base_dir: 知识库存储根目录
        """
        self.company_id = company_id
        self.base_dir = Path(base_dir)
        self.company_dir = self.base_dir / company_id
        self.company_dir.mkdir(parents=True, exist_ok=True)

        # 子目录
        self.cases_dir = self.company_dir / "cases"
        self.certs_dir = self.company_dir / "certs"
        self.employees_dir = self.company_dir / "employees"
        self.vector_db_dir = self.company_dir / "vector_db"

        for d in [self.cases_dir, self.certs_dir, self.employees_dir, self.vector_db_dir]:
            d.mkdir(exist_ok=True)

        # 向量知识库
        self.vector_kb = None

    # ==================== 案例管理 ====================

    def add_case(self, case: CompanyCase) -> str:
        """添加公司案例"""
        case_id = hashlib.md5(case.project_name.encode()).hexdigest()[:8]
        case_file = self.cases_dir / f"{case_id}.json"

        case_data = {
            "id": case_id,
            "project_name": case.project_name,
            "client": case.client,
            "contract_amount": case.contract_amount,
            "start_date": case.start_date,
            "end_date": case.end_date,
            "tech_stack": case.tech_stack,
            "description": case.description,
            "highlights": case.highlights,
            "team_size": case.team_size,
            "industry": case.industry,
            "created_at": datetime.now().isoformat()
        }

        with open(case_file, "w", encoding="utf-8") as f:
            json.dump(case_data, f, ensure_ascii=False, indent=2)

        # 同步到向量库
        self._sync_case_to_vector(case_data)

        return case_id

    def list_cases(self) -> List[Dict]:
        """列出所有案例"""
        cases = []
        for f in self.cases_dir.glob("*.json"):
            with open(f, "r", encoding="utf-8") as fp:
                cases.append(json.load(fp))
        return sorted(cases, key=lambda x: x.get("created_at", ""), reverse=True)

    def import_cases_from_excel(self, excel_path: str) -> int:
        """从 Excel 导入案例（批量）"""
        try:
            import pandas as pd
            df = pd.read_excel(excel_path)
            count = 0
            for _, row in df.iterrows():
                case = CompanyCase(
                    project_name=str(row.get("项目名称", "")),
                    client=str(row.get("客户名称", "")),
                    contract_amount=float(row.get("合同金额", 0)),
                    start_date=str(row.get("开始日期", "")),
                    end_date=str(row.get("结束日期", "")),
                    tech_stack=str(row.get("技术栈", "")).split(",") if row.get("技术栈") else [],
                    description=str(row.get("项目描述", "")),
                    highlights=str(row.get("项目亮点", "")).split(",") if row.get("项目亮点") else [],
                    team_size=int(row.get("团队规模", 0)),
                    industry=str(row.get("行业", ""))
                )
                if case.project_name:
                    self.add_case(case)
                    count += 1
            return count
        except Exception as e:
            print(f"导入失败: {e}")
            return 0

    # ==================== 资质管理 ====================

    def add_cert(self, cert: CompanyCert) -> str:
        """添加公司资质"""
        cert_id = hashlib.md5(f"{cert.cert_type}_{cert.cert_number}".encode()).hexdigest()[:8]
        cert_file = self.certs_dir / f"{cert_id}.json"

        cert_data = {
            "id": cert_id,
            "cert_type": cert.cert_type,
            "cert_number": cert.cert_number,
            "issue_date": cert.issue_date,
            "expiry_date": cert.expiry_date,
            "issued_by": cert.issued_by,
            "scope": cert.scope,
            "created_at": datetime.now().isoformat()
        }

        with open(cert_file, "w", encoding="utf-8") as f:
            json.dump(cert_data, f, ensure_ascii=False, indent=2)

        return cert_id

    def list_certs(self) -> List[Dict]:
        """列出所有资质"""
        certs = []
        for f in self.certs_dir.glob("*.json"):
            with open(f, "r", encoding="utf-8") as fp:
                certs.append(json.load(fp))
        return sorted(certs, key=lambda x: x.get("cert_type", ""))

    # ==================== 员工管理 ====================

    def add_employee(self, employee: EmployeeCert) -> str:
        """添加员工资质"""
        emp_id = hashlib.md5(f"{employee.name}_{employee.cert_type}".encode()).hexdigest()[:8]
        emp_file = self.employees_dir / f"{emp_id}.json"

        emp_data = {
            "id": emp_id,
            "name": employee.name,
            "position": employee.position,
            "cert_type": employee.cert_type,
            "cert_number": employee.cert_number,
            "issue_date": employee.issue_date,
            "skills": employee.skills,
            "created_at": datetime.now().isoformat()
        }

        with open(emp_file, "w", encoding="utf-8") as f:
            json.dump(emp_data, f, ensure_ascii=False, indent=2)

        return emp_id

    def list_employees(self) -> List[Dict]:
        """列出所有员工"""
        employees = []
        for f in self.employees_dir.glob("*.json"):
            with open(f, "r", encoding="utf-8") as fp:
                employees.append(json.load(fp))
        return sorted(employees, key=lambda x: x.get("name", ""))

    # ==================== 向量检索 ====================

    def _init_vector_kb(self):
        """初始化向量知识库"""
        if self.vector_kb is None:
            self.vector_kb = KnowledgeBase(str(self.vector_db_dir))
            self.vector_kb.create_collection(f"{self.company_id}_knowledge")

    def _sync_case_to_vector(self, case_data: Dict):
        """同步案例到向量库"""
        self._init_vector_kb()

        # 构建文档内容
        content = f"""
项目名称：{case_data['project_name']}
客户：{case_data['client']}
合同金额：{case_data['contract_amount']}万元
行业：{case_data['industry']}
技术栈：{', '.join(case_data['tech_stack'])}
项目描述：{case_data['description']}
项目亮点：{', '.join(case_data['highlights'])}
"""
        # 添加到向量库
        from knowledge_base import DocumentChunk, ContentType
        chunk = DocumentChunk(
            chunk_id=f"case_{case_data['id']}",
            text=content.strip(),
            section_title=case_data['project_name'],
            content_type=ContentType.CASE,
            source_file=f"cases/{case_data['id']}.json",
            page_number=1
        )
        self.vector_kb.add_chunks([chunk])

    def search(self, query: str, n_results: int = 5) -> List[Dict]:
        """检索公司知识库"""
        self._init_vector_kb()
        return self.vector_kb.search(query, n_results)

    # ==================== 统计 ====================

    def stats(self) -> Dict:
        """获取知识库统计"""
        return {
            "company_id": self.company_id,
            "cases_count": len(list(self.cases_dir.glob("*.json"))),
            "certs_count": len(list(self.certs_dir.glob("*.json"))),
            "employees_count": len(list(self.employees_dir.glob("*.json"))),
            "total_size_kb": sum(
                f.stat().st_size
                for f in self.company_dir.rglob("*")
                if f.is_file()
            ) / 1024
        }


# ==================== 多租户管理 ====================

class TenantManager:
    """
    多租户管理器
    - 管理多个公司的知识库
    - 确保数据隔离
    """

    def __init__(self, base_dir: str = "./company_data"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(exist_ok=True)
        self._cache: Dict[str, CompanyKnowledgeBase] = {}

    def get_company(self, company_id: str) -> CompanyKnowledgeBase:
        """获取公司知识库（不存在则创建）"""
        if company_id not in self._cache:
            self._cache[company_id] = CompanyKnowledgeBase(company_id, str(self.base_dir))
        return self._cache[company_id]

    def list_companies(self) -> List[str]:
        """列出所有公司"""
        return [d.name for d in self.base_dir.iterdir() if d.is_dir()]

    def delete_company(self, company_id: str):
        """删除公司数据（危险操作）"""
        import shutil
        company_dir = self.base_dir / company_id
        if company_dir.exists():
            shutil.rmtree(company_dir)
        if company_id in self._cache:
            del self._cache[company_id]


# ==================== 使用示例 ====================

def demo():
    """演示多租户隔离"""
    manager = TenantManager()

    # 公司A的知识库
    company_a = manager.get_company("company_a")
    company_a.add_case(CompanyCase(
        project_name="智慧城市大数据平台",
        client="某市政府",
        contract_amount=500,
        start_date="2023-01-01",
        end_date="2023-12-31",
        tech_stack=["Hadoop", "Spark", "Python"],
        description="建设城市级大数据平台，实现数据采集、存储、分析、可视化",
        highlights=["支持PB级数据处理", "实时分析延迟<1秒"],
        industry="政府"
    ))

    # 公司B的知识库
    company_b = manager.get_company("company_b")
    company_b.add_case(CompanyCase(
        project_name="电商平台系统",
        client="某电商公司",
        contract_amount=200,
        start_date="2023-03-01",
        end_date="2023-09-30",
        tech_stack=["Java", "Spring Cloud", "MySQL"],
        description="建设高并发电商平台系统",
        highlights=["支持10万QPS", "分布式架构"],
        industry="电商"
    ))

    # 检索 - 每个公司只能看到自己的数据
    print("=== 公司A检索结果 ===")
    results_a = company_a.search("智慧城市项目")
    for r in results_a:
        print(f"- {r['text'][:100]}...")

    print("\n=== 公司B检索结果 ===")
    results_b = company_b.search("智慧城市项目")
    for r in results_b:
        print(f"- {r['text'][:100]}...")

    # 统计
    print("\n=== 统计信息 ===")
    print(f"公司A: {company_a.stats()}")
    print(f"公司B: {company_b.stats()}")


if __name__ == "__main__":
    demo()