// 캔버스(중앙) — 노드를 그리고 마우스로 옮기는 React Flow 표면.
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
} from "@xyflow/react";
import type { Edge } from "@xyflow/react";

import { nodeTypes } from "./nodeTypes";
import type { AppNode } from "./nodeTypes";

type CanvasProps = {
  initialNodes: AppNode[];
  initialEdges?: Edge[];
};

export default function Canvas({ initialNodes, initialEdges = [] }: CanvasProps) {
  // 캔버스의 진실원천 — 사용자가 실시간 편집하는 nodes/edges.
  // setNodes/setEdges는 4~6단계(드롭·연결·저장)에서 쓰므로 지금은 배열 구멍( , )으로 생략한다.
  const [nodes, , onNodesChange] = useNodesState<AppNode>(initialNodes);
  const [edges, , onEdgesChange] = useEdgesState<Edge>(initialEdges);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      onNodesChange={onNodesChange} // 드래그 이동·선택 반영
      onEdgesChange={onEdgesChange}
      nodeTypes={nodeTypes}
      fitView // seed 노드 2개를 화면 중앙에 맞춤
    >
      <Background />
      <Controls />
      <MiniMap />
    </ReactFlow>
  );
}
