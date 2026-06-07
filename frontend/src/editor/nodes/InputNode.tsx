// 입력 노드 — 질문지(inputSchema)를 들고 있는 시작점. 출력 핸들만 있다(다음 노드로만 흘러감).
import type { Node, NodeProps } from "@xyflow/react";
import { LogInIcon } from "lucide-react";

import type { InputNodeData } from "@/lib/types";
import NodeShell from "./NodeShell";

// React Flow 노드 타입: data 모양 + type 문자열("input"). NodeProps에 이 타입을 넘겨 data를 타입 안전하게 읽는다.
export type InputFlowNode = Node<InputNodeData, "input">;

export default function InputNode({ data, selected }: NodeProps<InputFlowNode>) {
  return (
    <NodeShell
      icon={<LogInIcon />}
      title="입력"
      status={data.status}
      selected={selected}
      hasSource
    >
      <span>입력 칸 {data.inputSchema?.length ?? 0}개</span>
    </NodeShell>
  );
}
