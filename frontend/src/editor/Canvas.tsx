// 캔버스(중앙) — 노드를 그리고, 드롭/연결/선택을 처리하는 React Flow 표면.
// 상태(nodes/edges)는 EditorShell이 소유해 props로 내려준다(컨트롤드). RF 전용 핸들러는 여기 모은다.
import { useCallback } from "react";
import type { DragEvent, Dispatch, SetStateAction } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  addEdge,
  getOutgoers,
  useReactFlow,
} from "@xyflow/react";
import type {
  Edge,
  Connection,
  Viewport,
  OnNodesChange,
  OnEdgesChange,
  NodeMouseHandler,
  OnNodesDelete,
} from "@xyflow/react";

import { nodeTypes } from "./nodeTypes";
import type { AppNode } from "./nodeTypes";
import type { NodeType } from "@/lib/types";
import { createNode, NODE_META, RF_DRAG_MIME } from "@/lib/constants";

type CanvasProps = {
  nodes: AppNode[];
  edges: Edge[];
  onNodesChange: OnNodesChange<AppNode>;
  onEdgesChange: OnEdgesChange<Edge>;
  setNodes: Dispatch<SetStateAction<AppNode[]>>;
  setEdges: Dispatch<SetStateAction<Edge[]>>;
  onNodeClick: NodeMouseHandler<AppNode>;
  onPaneClick: () => void;
  onNodesDelete: OnNodesDelete<AppNode>;
  markDirty: () => void; // 드롭/연결처럼 직접 set하는 변경을 EditorPage에 통지(이탈 경고용)
  fitView: boolean; // 새 파이프라인=화면 맞춤 / 복원=false(아래 viewport 사용)
  defaultViewport?: Viewport; // 저장된 화면 위치/확대를 그대로 복원(§7-5)
};

export default function Canvas({
  nodes,
  edges,
  onNodesChange,
  onEdgesChange,
  setNodes,
  setEdges,
  onNodeClick,
  onPaneClick,
  onNodesDelete,
  markDirty,
  fitView,
  defaultViewport,
}: CanvasProps) {
  // 드롭 좌표 변환 + '지금' 그래프 읽기. Provider 안이라야 동작한다(§13 — EditorPage가 감쌈).
  const { screenToFlowPosition, getNodes, getEdges } = useReactFlow<AppNode>();

  // 연결 생성 — 엣지 추가. 직접 setEdges라 onEdgesChange를 안 거침 → 여기서 변경 통지.
  const onConnect = useCallback(
    (connection: Connection) => {
      setEdges((eds) => addEdge(connection, eds));
      markDirty();
    },
    [setEdges, markDirty],
  );

  // 연결 가드(구조만 — §11): 자기 자신·사이클(역방향) 차단. React Flow 공식 prevent-cycles 패턴.
  // getNodes()/getEdges()로 최신 그래프를 읽어 stale closure를 피한다(콜백도 안정적으로 유지).
  const isValidConnection = useCallback(
    (connection: Connection | Edge) => {
      if (connection.source === connection.target) return false; // 자기 자신 연결 차단
      const curNodes = getNodes();
      const curEdges = getEdges();
      const target = curNodes.find((n) => n.id === connection.target);
      if (!target) return true;
      // target에서 출발해 source에 닿으면, source→target을 더할 때 사이클이 생긴다 → 차단.
      const hasCycle = (node: AppNode, visited = new Set<string>()): boolean => {
        if (visited.has(node.id)) return false;
        visited.add(node.id);
        for (const outgoer of getOutgoers(node, curNodes, curEdges)) {
          if (outgoer.id === connection.source) return true;
          if (hasCycle(outgoer, visited)) return true;
        }
        return false;
      };
      return !hasCycle(target);
    },
    [getNodes, getEdges],
  );

  // 드롭 — 팔레트가 실어 보낸 타입을 꺼내, 떨군 위치에 새 노드를 만든다(§13: 좌표는 screenToFlowPosition).
  const onDrop = useCallback(
    (event: DragEvent<HTMLDivElement>) => {
      event.preventDefault();
      const type = event.dataTransfer.getData(RF_DRAG_MIME) as NodeType;
      if (!NODE_META[type]) return; // 빈 문자열·미지원 타입(드래그 소스 위조 포함) 차단
      // 2차 방어 — single 타입(Input/Output)은 파이프당 1개(팔레트가 1차로 비활성). 이미 있으면 무시.
      if (NODE_META[type].single && getNodes().some((n) => n.type === type)) return;
      const position = screenToFlowPosition({ x: event.clientX, y: event.clientY });
      setNodes((nds) => [...nds, createNode(type, position)]);
      markDirty(); // 직접 setNodes라 onNodesChange를 안 거침 → 여기서 변경 통지
    },
    [screenToFlowPosition, getNodes, setNodes, markDirty],
  );

  // 드롭을 받으려면 dragover에서 preventDefault 필수(없으면 onDrop이 아예 안 뜬다).
  const onDragOver = useCallback((event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      onNodesChange={onNodesChange} // 드래그 이동·선택 반영
      onEdgesChange={onEdgesChange}
      onConnect={onConnect} // 핸들끼리 이으면 엣지 추가
      isValidConnection={isValidConnection} // 자기 자신·사이클 차단
      onNodeClick={onNodeClick} // 우 패널용 선택(5단계)
      onPaneClick={onPaneClick} // 빈 캔버스 클릭 → 선택 해제
      onNodesDelete={onNodesDelete} // 노드 삭제 시 죽은 선택 id 정리
      onDrop={onDrop} // 팔레트에서 떨군 노드 생성
      onDragOver={onDragOver}
      nodeTypes={nodeTypes}
      fitView={fitView} // 새 파이프라인은 화면 중앙 맞춤, 복원 시엔 false
      defaultViewport={defaultViewport} // 저장된 화면 위치/확대 복원(fitView=false일 때 적용)
    >
      <Background />
      <Controls />
      <MiniMap />
    </ReactFlow>
  );
}
