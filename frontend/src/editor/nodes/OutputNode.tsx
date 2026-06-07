// 결과 노드 — 직접 연결된 상류 Agent들의 출력을 한데 모으는 끝점. 입력 핸들만 있다.
import type { Node, NodeProps } from "@xyflow/react";
import { LogOutIcon } from "lucide-react";

import type { OutputNodeData } from "@/lib/types";
import NodeShell from "./NodeShell";

export type OutputFlowNode = Node<OutputNodeData, "output">;

export default function OutputNode({ data, selected }: NodeProps<OutputFlowNode>) {
  return (
    <NodeShell
      icon={<LogOutIcon />}
      title="결과"
      status={data.status}
      selected={selected}
      hasTarget
    >
      <span>최종 결과 수집</span>
    </NodeShell>
  );
}
