// 입력 노드 — 질문지(inputSchema)를 들고 있는 시작점. 출력 핸들만 있다(다음 노드로만 흘러감).
import type { Node, NodeProps } from "@xyflow/react";

import type { InputNodeData } from "@/lib/types";
import { NODE_META } from "@/lib/constants";
import NodeShell from "./NodeShell";

// React Flow 노드 타입: data 모양 + type 문자열("input"). NodeProps에 이 타입을 넘겨 data를 타입 안전하게 읽는다.
export type InputFlowNode = Node<InputNodeData, "input">;

// 아이콘·라벨은 NODE_META 한 곳에서(팔레트와 공유 — 중복 제거).
const { icon: Icon, label } = NODE_META.input;

export default function InputNode({ data, selected }: NodeProps<InputFlowNode>) {
  return (
    <NodeShell
      icon={<Icon />}
      title={label}
      status={data.status}
      selected={selected}
      hasSource
    >
      <span>입력 칸 {data.inputSchema?.length ?? 0}개</span>
    </NodeShell>
  );
}
