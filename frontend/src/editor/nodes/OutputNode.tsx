// 결과 노드 — 직접 연결된 상류 Agent들의 출력을 한데 모으는 끝점. 입력 핸들만 있다.
import type { Node, NodeProps } from "@xyflow/react";

import type { OutputNodeData } from "@/lib/types";
import { NODE_META } from "@/lib/constants";
import NodeShell from "./NodeShell";

export type OutputFlowNode = Node<OutputNodeData, "output">;

// 아이콘·라벨은 NODE_META 한 곳에서(팔레트와 공유 — 중복 제거).
const { icon: Icon, label } = NODE_META.output;

export default function OutputNode({ data, selected }: NodeProps<OutputFlowNode>) {
  return (
    <NodeShell
      icon={<Icon />}
      title={label}
      status={data.status}
      selected={selected}
      hasTarget
    >
      <span>최종 결과 수집</span>
    </NodeShell>
  );
}
