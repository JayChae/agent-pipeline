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

// 선택된 노드가 Agent인지 좁히는 가드 — data(label 등)를 읽으려면 타입을 좁혀야 한다.
// ⚠ React Flow의 `type`은 선택적(`type?`)이라 인라인 `n.type === "agent" && n.data...`는 일부 TS에서
//   union을 못 좁힌다. `n is X` 가드는 확실히 좁혀 준다. (설정 없는 Input/Output은 data를 안 읽으니
//   가드 없이 n.type 문자열로 가른다 — 둘은 모양이 같아 타입가드로 가르면 일부 TS에서 never로 무너진다.)
export const isAgentNode = (n: AppNode): n is AgentFlowNode => n.type === "agent";
