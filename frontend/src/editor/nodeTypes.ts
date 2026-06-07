// node.type 문자열("input"/"agent"/"output") → 그릴 컴포넌트 매핑.
// ⚠ 반드시 모듈 스코프 상수여야 한다 — 컴포넌트 안에서 만들면 매 렌더마다 새 객체가 돼 무한 리렌더가 난다(§13).
import type { NodeTypes } from "@xyflow/react";

import InputNode, { type InputFlowNode } from "./nodes/InputNode";
import AgentNode, { type AgentFlowNode } from "./nodes/AgentNode";
import OutputNode, { type OutputFlowNode } from "./nodes/OutputNode";

export const nodeTypes: NodeTypes = {
  input: InputNode,
  agent: AgentNode,
  output: OutputNode,
};

// 캔버스가 다루는 노드들의 합집합 타입(Canvas/EditorPage가 한 곳에서 가져다 쓴다).
export type AppNode = InputFlowNode | AgentFlowNode | OutputFlowNode;
