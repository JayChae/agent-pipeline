// 에이전트 노드 — 실제 일을 하는 LLM. 입력 핸들(왼쪽)과 출력 핸들(오른쪽)을 모두 가진다.
import type { Node, NodeProps } from "@xyflow/react";

import type { AgentNodeData } from "@/lib/types";
import { MODEL_OPTIONS, NODE_META } from "@/lib/constants";
import NodeShell from "./NodeShell";

export type AgentFlowNode = Node<AgentNodeData, "agent">;

// 아이콘·기본 라벨은 NODE_META 한 곳에서(팔레트·기본 data와 공유 — 중복 제거).
const { icon: Icon, label } = NODE_META.agent;

// 모델 value(예: "anthropic:claude-sonnet-4-6") → 사람이 읽는 라벨. 없으면 원본 value 그대로.
function modelLabel(model: string): string {
  return MODEL_OPTIONS.find((o) => o.value === model)?.label ?? model;
}

export default function AgentNode({ data, selected }: NodeProps<AgentFlowNode>) {
  return (
    <NodeShell
      icon={<Icon />}
      title={data.label || label}
      status={data.status}
      selected={selected}
      hasTarget
      hasSource
    >
      <span>{modelLabel(data.model)}</span>
    </NodeShell>
  );
}
