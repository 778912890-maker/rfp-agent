# agent/agents/workflow.py
"""
工作流引擎 - 借鉴 LangGraph 的 Graph 模式

特性：
1. 图结构执行（支持条件边、并行）
2. 状态机管理
3. 人机协作节点
4. 循环迭代
"""

from enum import Enum
from typing import Dict, List, Optional, Callable, Any, Set
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


class NodeState(str, Enum):
    """节点状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    WAITING = "waiting"  # 等待人工输入


class EdgeType(str, Enum):
    """边类型"""
    NORMAL = "normal"      # 正常流转
    CONDITIONAL = "cond"   # 条件边
    PARALLEL = "parallel"  # 并行边


@dataclass
class Node:
    """图节点"""
    id: str
    agent_name: str
    action: str
    state: NodeState = NodeState.PENDING
    result: Any = None
    dependencies: List[str] = field(default_factory=list)
    
    def __hash__(self):
        return hash(self.id)


@dataclass
class Edge:
    """图的边"""
    source: str
    target: str
    type: EdgeType = EdgeType.NORMAL
    condition: Callable = None  # 条件函数


@dataclass
class WorkflowState:
    """工作流状态"""
    current_node: Optional[str] = None
    visited_nodes: Set[str] = field(default_factory=set)
    node_results: Dict[str, Any] = field(default_factory=dict)
    iteration: int = 0
    max_iterations: int = 3
    waiting_for_human: bool = False
    human_input: Any = None


class WorkflowGraph:
    """
    工作流图
    
    借鉴 LangGraph 的设计：
    - 节点 = Agent + Action
    - 边 = 流转规则（支持条件）
    - 状态 = 全局状态管理
    """
    
    def __init__(self):
        self.nodes: Dict[str, Node] = {}
        self.edges: List[Edge] = []
        self.entry_point: Optional[str] = None
        self.state = WorkflowState()
    
    def add_node(self, node_id: str, agent_name: str, action: str) -> "WorkflowGraph":
        """添加节点"""
        self.nodes[node_id] = Node(
            id=node_id,
            agent_name=agent_name,
            action=action
        )
        return self
    
    def add_edge(
        self, 
        source: str, 
        target: str, 
        condition: Callable = None
    ) -> "WorkflowGraph":
        """添加边"""
        edge_type = EdgeType.CONDITIONAL if condition else EdgeType.NORMAL
        self.edges.append(Edge(
            source=source,
            target=target,
            type=edge_type,
            condition=condition
        ))
        
        # 更新依赖
        if target in self.nodes:
            self.nodes[target].dependencies.append(source)
        
        return self
    
    def add_parallel(self, source: str, targets: List[str]) -> "WorkflowGraph":
        """添加并行边"""
        for target in targets:
            self.edges.append(Edge(
                source=source,
                target=target,
                type=EdgeType.PARALLEL
            ))
            if target in self.nodes:
                self.nodes[target].dependencies.append(source)
        return self
    
    def set_entry(self, node_id: str) -> "WorkflowGraph":
        """设置入口节点"""
        self.entry_point = node_id
        return self
    
    def compile(self) -> "CompiledWorkflow":
        """编译工作流"""
        return CompiledWorkflow(self)


class CompiledWorkflow:
    """编译后的工作流（可执行）"""
    
    def __init__(self, graph: WorkflowGraph):
        self.graph = graph
        self.agents: Dict[str, Any] = {}  # agent_name -> agent_instance
    
    def register_agent(self, agent: Any):
        """注册 Agent"""
        self.agents[agent.name] = agent
    
    def run(
        self, 
        context: Any,
        on_node_complete: Callable = None
    ) -> Dict:
        """
        执行工作流
        
        Args:
            context: 共享上下文
            on_node_complete: 节点完成回调
        
        Returns:
            执行结果
        """
        state = WorkflowState()
        execution_trace = []
        
        # 从入口开始
        if not self.graph.entry_point:
            raise ValueError("未设置入口节点")
        
        current_nodes = [self.graph.entry_point]
        
        while current_nodes and state.iteration < state.max_iterations:
            next_nodes = []
            
            for node_id in current_nodes:
                node = self.graph.nodes.get(node_id)
                if not node:
                    continue
                
                # 检查依赖
                if not self._check_dependencies(node, state):
                    continue
                
                # 执行节点
                logger.info(f"执行节点: {node_id}")
                state.current_node = node_id
                node.state = NodeState.RUNNING
                
                try:
                    agent = self.agents.get(node.agent_name)
                    if not agent:
                        raise ValueError(f"Agent 未注册: {node.agent_name}")
                    
                    # 设置当前动作
                    context.metadata["_current_action"] = node.action
                    
                    result = agent.execute(context)
                    
                    node.state = NodeState.SUCCESS if result.status.value == "completed" else NodeState.FAILED
                    node.result = result
                    
                    state.visited_nodes.add(node_id)
                    state.node_results[node_id] = result
                    
                    execution_trace.append({
                        "node": node_id,
                        "status": node.state.value,
                        "duration_ms": result.duration_ms
                    })
                    
                    if on_node_complete:
                        on_node_complete(node, result)
                    
                    # 找下一个节点
                    next_nodes.extend(self._get_next_nodes(node_id, result, state))
                    
                except Exception as e:
                    logger.error(f"节点执行失败: {node_id} - {e}")
                    node.state = NodeState.FAILED
                    node.result = str(e)
                    
                    execution_trace.append({
                        "node": node_id,
                        "status": "failed",
                        "error": str(e)
                    })
            
            current_nodes = next_nodes
            state.iteration += 1
        
        return {
            "success": any(
                self.graph.nodes[n].state == NodeState.SUCCESS 
                for n in state.visited_nodes
            ),
            "visited_nodes": list(state.visited_nodes),
            "trace": execution_trace,
            "iterations": state.iteration
        }
    
    def _check_dependencies(self, node: Node, state: WorkflowState) -> bool:
        """检查依赖是否满足"""
        for dep in node.dependencies:
            if dep not in state.visited_nodes:
                return False
            if self.graph.nodes[dep].state != NodeState.SUCCESS:
                return False
        return True
    
    def _get_next_nodes(
        self, 
        node_id: str, 
        result: Any, 
        state: WorkflowState
    ) -> List[str]:
        """获取下一个要执行的节点"""
        next_nodes = []
        
        for edge in self.graph.edges:
            if edge.source != node_id:
                continue
            
            # 条件边
            if edge.type == EdgeType.CONDITIONAL:
                if edge.condition and edge.condition(result):
                    next_nodes.append(edge.target)
                elif not edge.condition:
                    next_nodes.append(edge.target)
            else:
                next_nodes.append(edge.target)
        
        return next_nodes


# ==================== RFP 工作流定义 ====================

def create_rfp_workflow() -> CompiledWorkflow:
    """
    创建 RFP 工作流
    
    架构：
                        ┌─────────┐
                        │ planner │
                        └────┬────┘
                             │
                    ┌────────┴────────┐
                    ↓                 ↓
              ┌──────────┐      ┌──────────┐
              │ generator│      │  scorer  │  ← 并行
              └────┬─────┘      └────┬─────┘
                   │                 │
                   └────────┬────────┘
                            ↓
                     ┌──────────┐
                     │ reviewer │
                     └────┬─────┘
                          │
              ┌───────────┴───────────┐
              ↓                       ↓
        ┌──────────┐           ┌──────────┐
        │ optimizer│           │  done    │  ← 条件边
        └────┬─────┘           └──────────┘
             │                       ↑
             └───────────────────────┘  ← 循环
    """
    graph = WorkflowGraph()
    
    # 添加节点
    graph.add_node("plan", "planner", "plan")
    graph.add_node("generate", "generator", "generate_draft")
    graph.add_node("score", "scoring", "predict_score")
    graph.add_node("review", "reviewer", "review_draft")
    graph.add_node("optimize", "optimizer", "optimize_content")
    graph.add_node("done", "planner", "finalize")
    
    # 设置入口
    graph.set_entry("plan")
    
    # 添加边
    graph.add_edge("plan", "generate")
    
    # 并行：生成和评分可以并行
    graph.add_parallel("generate", ["score", "review"])
    
    # 汇聚到优化
    graph.add_edge("score", "optimize")
    graph.add_edge("review", "optimize")
    
    # 条件边：分数足够高则完成，否则继续优化
    graph.add_edge("optimize", "done", condition=lambda r: r.output and r.output.get("percentage", 0) >= 80)
    graph.add_edge("optimize", "generate", condition=lambda r: r.output and r.output.get("percentage", 0) < 80)
    
    return graph.compile()


# ==================== 使用示例 ====================

def example_usage():
    """使用示例"""
    from .pipeline import create_default_pipeline
    
    # 创建工作流
    workflow = create_rfp_workflow()
    
    # 注册 Agent
    pipeline = create_default_pipeline()
    for name, agent in pipeline.agents.items():
        workflow.register_agent(agent)
    
    # 创建上下文
    from .base_agent import AgentContext
    context = AgentContext(
        user_request="帮我生成投标应答",
        file_path="./test.pdf"
    )
    
    # 执行
    result = workflow.run(context)
    
    print(f"执行结果: {result['success']}")
    print(f"访问节点: {result['visited_nodes']}")
    print(f"迭代次数: {result['iterations']}")
    print(f"执行轨迹: {result['trace']}")