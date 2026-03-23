# main_workflow.py - RFP应答工作流主程序

"""
核心应答工作流：
输入：招标文件路径
输出：应答草稿（Markdown格式）

步骤：
A. 解析招标文件，提取评分标准表
B. 针对每个评分点，检索知识库匹配内容
C. 调用LLM生成应答草稿
D. 保存草稿，标记高风险部分
"""

import os
import re
import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, field

# 设置HF镜像
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from knowledge_base import KnowledgeBase, ContentType


# ==================== 数据模型 ====================

@dataclass
class ScoringCriteria:
    """评分标准项"""
    category: str           # 类别：报价/商务/技术/服务
    item: str               # 评分项名称
    max_score: int          # 最高分值
    description: str        # 评分说明
    keywords: List[str] = field(default_factory=list)  # 关键词（用于检索）


@dataclass
class TenderAnalysis:
    """招标文件分析结果"""
    file_name: str
    total_pages: int
    project_name: str = ""
    budget: str = ""
    deadline: str = ""
    scoring_criteria: List[ScoringCriteria] = field(default_factory=list)
    technical_requirements: List[str] = field(default_factory=list)
    qualification_requirements: List[str] = field(default_factory=list)


@dataclass
class DraftSection:
    """应答草稿章节"""
    title: str
    content: str
    source_refs: List[str] = field(default_factory=list)  # 引用的知识库来源
    risk_flags: List[str] = field(default_factory=list)   # 风险标记


# ==================== 步骤A：解析招标文件 ====================

class TenderParser:
    """招标文件解析器 - 提取评分标准和关键需求"""

    def __init__(self):
        self.kb = KnowledgeBase()

    def parse(self, file_path: str) -> TenderAnalysis:
        """解析招标文件"""
        import fitz  # PyMuPDF

        doc = fitz.open(file_path)
        analysis = TenderAnalysis(
            file_name=os.path.basename(file_path),
            total_pages=len(doc)
        )

        # 提取全部文本
        full_text = ""
        for page in doc:
            full_text += page.get_text() + "\n"

        doc.close()

        # 解析关键信息
        analysis.project_name = self._extract_project_name(full_text)
        analysis.budget = self._extract_budget(full_text)
        analysis.scoring_criteria = self._extract_scoring_criteria(full_text)
        analysis.technical_requirements = self._extract_technical_requirements(full_text)
        analysis.qualification_requirements = self._extract_qualifications(full_text)

        return analysis

    def _extract_project_name(self, text: str) -> str:
        """提取项目名称"""
        patterns = [
            r'项目名称[：:]\s*([^\n]+)',
            r'招标项目[：:]\s*([^\n]+)',
            r'(.*?)招标文件',
        ]
        for p in patterns:
            match = re.search(p, text)
            if match:
                return match.group(1).strip()
        return ""

    def _extract_budget(self, text: str) -> str:
        """提取预算金额"""
        patterns = [
            r'预算[金额]*[：:]\s*([\d.]+)\s*万元?',
            r'预算[金额]*[：:]\s*([\d,]+)\s*元',
            r'项目预算[：:]\s*([\d.]+)\s*万元?',
        ]
        for p in patterns:
            match = re.search(p, text)
            if match:
                return match.group(1).strip()
        return ""

    def _extract_scoring_criteria(self, text: str) -> List[ScoringCriteria]:
        """提取评分标准"""
        criteria = []

        # 评分标准关键词
        scoring_keywords = ['评分', '评审', '得分', '分值', '评分标准']

        # 查找评分标准部分
        lines = text.split('\n')
        in_scoring_section = False
        current_category = ""

        for i, line in enumerate(lines):
            line = line.strip()

            # 检测评分类别
            if any(kw in line for kw in ['报价', '价格']) and '分' in line:
                current_category = "报价"
            elif any(kw in line for kw in ['商务', '资质']) and '分' in line:
                current_category = "商务"
            elif any(kw in line for kw in ['技术', '方案']) and '分' in line:
                current_category = "技术"
            elif any(kw in line for kw in ['服务', '售后']) and '分' in line:
                current_category = "服务"

            # 提取具体评分项
            score_match = re.search(r'(.{5,50}?)[，,、]?\s*(?:得|评分|最高分值?)[：:]?\s*(\d+)\s*分', line)
            if score_match and current_category:
                item_name = score_match.group(1).strip()
                score = int(score_match.group(2))

                # 提取关键词
                keywords = self._extract_keywords(item_name)

                criteria.append(ScoringCriteria(
                    category=current_category,
                    item=item_name,
                    max_score=score,
                    description=line,
                    keywords=keywords
                ))

        return criteria

    def _extract_keywords(self, text: str) -> List[str]:
        """从文本中提取关键词用于检索"""
        # 移除常见无意义词
        stopwords = {'的', '及', '与', '或', '等', '应', '须', '必须', '能够', '可以'}
        words = re.findall(r'[\u4e00-\u9fff]{2,}', text)
        return [w for w in words if w not in stopwords and len(w) >= 2][:5]

    def _extract_technical_requirements(self, text: str) -> List[str]:
        """提取技术要求"""
        requirements = []

        # 查找技术要求部分
        tech_section = ""
        lines = text.split('\n')
        in_tech = False

        for line in lines:
            if re.match(r'^[一二三四五六七八九十]+[、\.].*技术.*要求', line):
                in_tech = True
            elif re.match(r'^[一二三四五六七八九十]+[、\.]', line) and in_tech:
                in_tech = False

            if in_tech:
                tech_section += line + "\n"

        # 提取具体要求
        req_patterns = [
            r'(\d+[\.\、][^\n]{10,100})',
            r'([（(]\d+[)）][^\n]{10,100})',
        ]

        for p in req_patterns:
            matches = re.findall(p, tech_section)
            requirements.extend([m.strip() for m in matches if len(m) > 15])

        return requirements[:20]  # 最多返回20条

    def _extract_qualifications(self, text: str) -> List[str]:
        """提取资质要求"""
        qualifications = []

        patterns = [
            r'具备[《"]?([^》"\n]{5,30})[》"]?',
            r'具有[《"]?([^》"\n]{5,30})[》"]?',
            r'持有[《"]?([^》"\n]{5,30})[》"]?',
        ]

        for p in patterns:
            matches = re.findall(p, text)
            for m in matches:
                if any(kw in m for kw in ['资质', '证书', '认证', '资格', '执照']):
                    qualifications.append(m.strip())

        return list(set(qualifications))[:10]


# ==================== 步骤B：检索知识库 ====================

class KnowledgeRetriever:
    """知识库检索器"""

    def __init__(self, persist_dir: str = "./sample_data/chroma_db"):
        self.kb = KnowledgeBase(persist_dir)
        self.kb.create_collection("rfp_test")

    def search_for_criteria(self, criteria: ScoringCriteria, n_results: int = 3) -> List[Dict]:
        """针对评分项检索相关内容"""
        # 构建查询
        query = f"{criteria.item} {' '.join(criteria.keywords)}"

        # 检索
        results = self.kb.search(query, n_results=n_results)

        return results

    def search_for_requirement(self, requirement: str, n_results: int = 3) -> List[Dict]:
        """针对技术要求检索相关内容"""
        return self.kb.search(requirement, n_results=n_results)


# ==================== 步骤C：LLM应答生成 ====================

# 双模型策略
MODEL_FAST = "deepseek-chat"       # 快速、便宜，用于写初稿
MODEL_EXPERT = "deepseek-reasoner" # 专业、深度，用于审核把关

# Prompt 模板
SYSTEM_PROMPT_DRAFT = """# 角色定位
你是一位资深售前专家，拥有15年以上的政府/企业软件项目投标经验。你擅长分析招标文件需求，能够精准识别评分要点，并据此撰写高质量的投标应答文档。

# 输出规范
1. 使用正式公文语言
2. 使用编号列表组织内容
3. 数据引用准确，避免模糊表述
4. 标注需要人工确认的内容（用 ⚠️ 标记）

# 应答结构
每个应答应包含：
1. 需求理解：简述对招标需求的理解
2. 应答内容：针对具体需求逐条响应
3. 支撑材料：引用知识库内容作为佐证
4. 风险提示：标注需要人工确认的内容"""

SYSTEM_PROMPT_REVIEW = """# 角色定位
你是一位资深的投标审核专家，拥有20年以上的政府采购项目评标经验。你的职责是挑刺、找漏洞、发现问题，确保投标文件的质量和合规性。

# 审核重点
1. **内容完整性**：是否遗漏关键信息？
2. **逻辑一致性**：前后是否矛盾？
3. **风险识别**：是否存在可能导致废标的问题？
4. **表述准确性**：是否有模糊、不当的表述？
5. **合规性**：是否符合招标文件要求？

# 输出格式
请按以下格式输出审核意见：

## 审核结果：通过 / 需修改

## 发现的问题
1. [问题描述] - [严重程度：高/中/低] - [修改建议]
...

## 改进建议
...

## 总体评分
内容质量：X/10
风险等级：低/中/高
建议：直接提交 / 需修改后提交 / 需重大修改"""


class ResponseGenerator:
    """LLM应答生成器 - 支持双模型策略"""

    def __init__(
        self,
        api_key: str = None,
        model: str = MODEL_FAST,  # 默认用快速模型
        base_url: str = None
    ):
        self.api_key = api_key or os.getenv("LLM_API_KEY")
        self.base_url = base_url or os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
        self.model = model
        self.api_calls = 0  # API 调用计数

    def set_model(self, model: str):
        """切换模型"""
        self.model = model
        print(f"  🔄 已切换模型: {model}")

    def generate_draft(
        self,
        criteria: ScoringCriteria,
        search_results: List[Dict],
        context: str = ""
    ) -> DraftSection:
        """生成初稿 - 使用 deepseek-chat（快速模型）"""
        original_model = self.model
        self.model = MODEL_FAST

        prompt = f"""# 评分项信息
类别：{criteria.category}
评分项：{criteria.item}
最高分值：{criteria.max_score}分
评分说明：{criteria.description}

# 知识库检索结果
{self._format_search_results(search_results)}

# 任务
请根据以上信息，撰写针对该评分项的应答内容。要求：
1. 突出我司优势，争取最高分
2. 引用知识库内容作为支撑
3. 如涉及具体数字、工期、人员配置等承诺，请用 ⚠️ 标注"""

        if self.api_key:
            response = self._call_llm(prompt, SYSTEM_PROMPT_DRAFT)
        else:
            response = self._generate_template_response(criteria, search_results)

        source_refs = [r['metadata']['source_file'] for r in search_results]
        risk_flags = self._detect_risks(response)

        self.model = original_model  # 恢复原模型

        return DraftSection(
            title=f"{criteria.category} - {criteria.item}",
            content=response,
            source_refs=source_refs,
            risk_flags=risk_flags
        )

    def review_draft(self, draft: DraftSection, criteria: ScoringCriteria) -> Dict:
        """审核把关 - 使用 deepseek-reasoner（专家模型）"""
        original_model = self.model
        self.model = MODEL_EXPERT

        prompt = f"""# 待审核内容

## 评分项
- 类别：{criteria.category}
- 评分项：{criteria.item}
- 最高分值：{criteria.max_score}分
- 评分说明：{criteria.description}

## 应答内容
{draft.content}

## 已识别的风险标记
{chr(10).join(f'- {r}' for r in draft.risk_flags) if draft.risk_flags else '（无）'}

# 任务
请审核以上应答内容，找出问题并提出改进建议。"""

        if self.api_key:
            review_result = self._call_llm(prompt, SYSTEM_PROMPT_REVIEW)
        else:
            review_result = "⚠️ 无 API Key，无法执行审核"

        self.model = original_model  # 恢复原模型

        return {
            'section_title': draft.title,
            'review_result': review_result,
            'model_used': MODEL_EXPERT
        }

    def _format_search_results(self, results: List[Dict]) -> str:
        """格式化检索结果"""
        formatted = []
        for i, r in enumerate(results, 1):
            formatted.append(f"[{i}] 来源：{r['metadata']['source_file']}")
            formatted.append(f"    相关度：{1-r['distance']:.2%}")
            formatted.append(f"    内容：{r['text'][:200]}...")
        return "\n".join(formatted)

    def _generate_template_response(self, criteria: ScoringCriteria, results: List[Dict]) -> str:
        """生成模板应答（无LLM时的备选方案）"""
        template = f"""## {criteria.item}

### 需求理解
本评分项要求{criteria.description}，最高分值为{criteria.max_score}分。

### 我司优势
根据知识库检索，我司具备以下相关经验：

"""
        for i, r in enumerate(results, 1):
            template += f"{i}. **{r['metadata']['source_file']}**\n"
            template += f"   - {r['text'][:150]}...\n\n"
        template += """
### 应答内容
⚠️ [此处需要根据公司实际情况填写具体的应答内容]

### 风险提示
⚠️ 本内容为模板生成，请人工审核后确认
"""
        return template

    def _call_llm(self, prompt: str, system_prompt: str = None) -> str:
        """调用LLM API"""
        import requests

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        # 使用传入的 system_prompt 或默认的
        sys_prompt = system_prompt or SYSTEM_PROMPT_DRAFT

        data = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.7
        }

        try:
            response = requests.post(
                f"{self.base_url}/v1/chat/completions",
                headers=headers,
                json=data,
                timeout=120  # reasoner 可能需要更长时间
            )
            response.raise_for_status()
            self.api_calls += 1
            return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            return f"[LLM调用失败: {e}]"

    def _detect_risks(self, text: str) -> List[str]:
        """检测高风险内容"""
        risks = []

        risk_patterns = [
            (r'\d+万?元', '涉及具体金额'),
            (r'\d+天', '涉及工期承诺'),
            (r'\d+人', '涉及人员配置'),
            (r'承诺', '涉及承诺性表述'),
            (r'保证', '涉及保证性表述'),
        ]

        for pattern, desc in risk_patterns:
            if re.search(pattern, text):
                risks.append(desc)

        return risks


# ==================== 步骤D：保存草稿 ====================

class DraftWriter:
    """草稿保存器"""

    def __init__(self, output_dir: str = "./drafts"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

    def save(self, analysis: TenderAnalysis, sections: List[DraftSection]) -> str:
        """保存应答草稿"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{analysis.project_name[:20]}_{timestamp}.md"
        filepath = self.output_dir / filename

        # 构建Markdown内容
        content = self._build_markdown(analysis, sections)

        # 写入文件
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)

        return str(filepath)

    def _build_markdown(self, analysis: TenderAnalysis, sections: List[DraftSection]) -> str:
        """构建Markdown文档"""
        lines = [
            f"# {analysis.project_name} 投标应答草稿",
            "",
            f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"**招标文件**：{analysis.file_name}",
            f"**预算金额**：{analysis.budget}万元" if analysis.budget else "",
            "",
            "---",
            "",
            "## 📋 项目概览",
            "",
            f"- **项目名称**：{analysis.project_name}",
            f"- **预算金额**：{analysis.budget}万元" if analysis.budget else "",
            f"- **评分项数量**：{len(analysis.scoring_criteria)}项",
            "",
            "---",
            "",
            "## ⚠️ 风险提示汇总",
            "",
        ]

        # 收集所有风险
        all_risks = []
        for section in sections:
            for risk in section.risk_flags:
                all_risks.append(f"- **{section.title}**：{risk}")

        if all_risks:
            lines.extend(all_risks)
        else:
            lines.append("（无高风险内容）")

        lines.extend(["", "---", "", "## 📝 应答内容", ""])

        # 按类别分组
        categories = {}
        for section in sections:
            cat = section.title.split(" - ")[0] if " - " in section.title else "其他"
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(section)

        # 输出各部分
        for cat, cat_sections in categories.items():
            lines.append(f"### {cat}部分")
            lines.append("")

            for section in cat_sections:
                lines.append(f"#### {section.title}")
                lines.append("")
                lines.append(section.content)
                lines.append("")

                if section.source_refs:
                    lines.append("**引用来源**：")
                    for ref in section.source_refs:
                        lines.append(f"- {ref}")
                    lines.append("")

                lines.append("---")
                lines.append("")

        # 添加统计信息
        lines.extend([
            "## 📊 统计信息",
            "",
            f"- 生成章节：{len(sections)}个",
            f"- 风险标记：{len(all_risks)}处",
            f"- 引用来源：{len(set(ref for s in sections for ref in s.source_refs))}个文件",
            "",
            "---",
            "",
            "*本文档由RFP智能应答Agent自动生成，请人工审核后使用*"
        ])

        return "\n".join(lines)


# ==================== 主工作流 ====================

class RFPWorkflow:
    """RFP应答工作流 - 支持缓存和双模型策略"""

    def __init__(
        self,
        kb_dir: str = "./sample_data/chroma_db",
        output_dir: str = "./drafts",
        cache_dir: str = "./cache",
        use_cache: bool = True,
        enable_review: bool = False  # 是否启用专家审核
    ):
        from cache_manager import CacheManager

        self.parser = TenderParser()
        self.retriever = KnowledgeRetriever(kb_dir)
        self.generator = ResponseGenerator()
        self.writer = DraftWriter(output_dir)
        self.cache = CacheManager(cache_dir) if use_cache else None
        self.use_cache = use_cache
        self.enable_review = enable_review

    def run(
        self,
        tender_file: str,
        max_items: int = 10,
        skip_review: bool = None
    ) -> Dict:
        """执行完整工作流
        
        Args:
            tender_file: 招标文件路径
            max_items: 最多处理评分项数量
            skip_review: 是否跳过审核（None 则使用默认设置）
        
        Returns:
            {
                'draft_path': 应答草稿路径,
                'review_path': 审核报告路径（如果启用）,
                'cache_hit': 是否命中缓存,
                'api_calls': API调用次数
            }
        """
        print(f"\n{'='*60}")
        print(f"RFP智能应答工作流")
        print(f"{'='*60}\n")

        do_review = self.enable_review if skip_review is None else (not skip_review)
        cache_hit = False

        # ==================== 步骤A：解析招标文件 ====================
        print("📋 步骤A：解析招标文件...")

        # 尝试从缓存获取解析结果
        if self.use_cache:
            cached_analysis = self.cache.get(tender_file, "analysis")
            if cached_analysis:
                print("  ✅ 命中缓存！")
                cache_hit = True
                analysis = self._dict_to_analysis(cached_analysis)
            else:
                analysis = self.parser.parse(tender_file)
                self.cache.set(tender_file, self._analysis_to_dict(analysis), "analysis")
        else:
            analysis = self.parser.parse(tender_file)

        print(f"  ✓ 项目名称：{analysis.project_name}")
        print(f"  ✓ 预算金额：{analysis.budget}万元" if analysis.budget else "  ✓ 预算金额：未识别")
        print(f"  ✓ 评分标准：{len(analysis.scoring_criteria)}项")
        print(f"  ✓ 技术要求：{len(analysis.technical_requirements)}条")

        # ==================== 步骤B：检索知识库 ====================
        print("\n🔍 步骤B：检索知识库...")
        search_results = {}
        for criteria in analysis.scoring_criteria[:max_items]:
            results = self.retriever.search_for_criteria(criteria)
            search_results[criteria.item] = results
            print(f"  ✓ {criteria.item}：{len(results)}条相关内容")

        # ==================== 步骤C：生成应答（快速模型） ====================
        print("\n✍️ 步骤C：生成应答初稿（deepseek-chat）...")
        sections = []

        for criteria in analysis.scoring_criteria[:max_items]:
            results = search_results.get(criteria.item, [])

            # 尝试从缓存获取应答
            cache_key = f"{criteria.category}_{criteria.item}"
            if self.use_cache:
                cached_response = self.cache.get(tender_file, f"draft_{cache_key}")
                if cached_response:
                    section = DraftSection(
                        title=cached_response['title'],
                        content=cached_response['content'],
                        source_refs=cached_response.get('source_refs', []),
                        risk_flags=cached_response.get('risk_flags', [])
                    )
                    sections.append(section)
                    print(f"  ✓ {criteria.item}：缓存命中")
                    continue

            # 调用快速模型生成初稿
            section = self.generator.generate_draft(criteria, results)
            sections.append(section)
            print(f"  ✓ {criteria.item}：已生成")

            # 缓存结果
            if self.use_cache:
                self.cache.set(
                    tender_file,
                    {
                        'title': section.title,
                        'content': section.content,
                        'source_refs': section.source_refs,
                        'risk_flags': section.risk_flags
                    },
                    f"draft_{cache_key}"
                )

        # ==================== 步骤C-2：专家审核（可选） ====================
        review_path = None
        if do_review:
            print("\n🔍 步骤C-2：专家审核把关（deepseek-reasoner）...")
            reviews = []
            for i, section in enumerate(sections):
                criteria = analysis.scoring_criteria[i]
                review = self.generator.review_draft(section, criteria)
                reviews.append(review)
                print(f"  ✓ {section.title}：已审核")

            # 保存审核报告
            review_path = self._save_review_report(analysis, reviews)
            print(f"  ✓ 审核报告已保存：{review_path}")

        # ==================== 步骤D：保存草稿 ====================
        print("\n💾 步骤D：保存应答草稿...")
        filepath = self.writer.save(analysis, sections)
        print(f"  ✓ 已保存至：{filepath}")

        print(f"\n{'='*60}")
        print(f"✅ 工作流完成！")
        print(f"   - 缓存命中：{'是' if cache_hit else '否'}")
        print(f"   - API调用：{self.generator.api_calls}次")
        print(f"{'='*60}\n")

        return {
            'draft_path': filepath,
            'review_path': review_path,
            'cache_hit': cache_hit,
            'api_calls': self.generator.api_calls
        }

    def _analysis_to_dict(self, analysis: TenderAnalysis) -> Dict:
        """转换分析结果为字典"""
        return {
            'file_name': analysis.file_name,
            'total_pages': analysis.total_pages,
            'project_name': analysis.project_name,
            'budget': analysis.budget,
            'scoring_criteria': [
                {
                    'category': c.category,
                    'item': c.item,
                    'max_score': c.max_score,
                    'description': c.description,
                    'keywords': c.keywords
                }
                for c in analysis.scoring_criteria
            ],
            'technical_requirements': analysis.technical_requirements,
            'qualification_requirements': analysis.qualification_requirements
        }

    def _dict_to_analysis(self, data: Dict) -> TenderAnalysis:
        """从字典恢复分析结果"""
        analysis = TenderAnalysis(
            file_name=data['file_name'],
            total_pages=data['total_pages'],
            project_name=data['project_name'],
            budget=data['budget'],
            technical_requirements=data.get('technical_requirements', []),
            qualification_requirements=data.get('qualification_requirements', [])
        )
        analysis.scoring_criteria = [
            ScoringCriteria(
                category=c['category'],
                item=c['item'],
                max_score=c['max_score'],
                description=c['description'],
                keywords=c.get('keywords', [])
            )
            for c in data.get('scoring_criteria', [])
        ]
        return analysis

    def _save_review_report(self, analysis: TenderAnalysis, reviews: List[Dict]) -> str:
        """保存审核报告"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{analysis.project_name[:20]}_review_{timestamp}.md"
        filepath = Path("./drafts") / filename

        lines = [
            f"# {analysis.project_name} 审核报告",
            "",
            f"**审核时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"**审核模型**：deepseek-reasoner",
            "",
            "---",
            ""
        ]

        for review in reviews:
            lines.append(f"## {review['section_title']}")
            lines.append("")
            lines.append(review['review_result'])
            lines.append("")
            lines.append("---")
            lines.append("")

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("\n".join(lines))

        return str(filepath)


# ==================== 测试入口 ====================

def test_workflow():
    """测试工作流"""
    # 测试：启用缓存 + 专家审核
    workflow = RFPWorkflow(
        use_cache=True,
        enable_review=True
    )

    test_file = "./sample_data/tenders/zhejiang_tender_2022.pdf"

    if os.path.exists(test_file):
        result = workflow.run(test_file, max_items=3)  # 测试只处理3项
        print(f"\n📄 应答草稿：{result['draft_path']}")
        if result['review_path']:
            print(f"📄 审核报告：{result['review_path']}")
        print(f"📊 API调用：{result['api_calls']}次")
    else:
        print(f"❌ 测试文件不存在：{test_file}")


if __name__ == "__main__":
    test_workflow()