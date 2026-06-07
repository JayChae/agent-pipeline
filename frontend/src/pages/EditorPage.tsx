// 에디터 화면 — 캔버스 + 3분할 셸(툴바/팔레트/캔버스/속성패널).
// 4단계: 팔레트에서 노드를 드롭하고 노드끼리 연결한다. 상태(nodes/edges/선택)는 여기가 소유.
// 속성 패널(5)·저장/실행(6·7)은 자리만 잡아 두고 다음 단계에서 채운다.
import { useState } from "react";
import { ReactFlowProvider, useNodesState, useEdgesState } from "@xyflow/react";
import type { Edge, NodeMouseHandler, OnNodesDelete } from "@xyflow/react";
import { Link } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { createNode } from "@/lib/constants";
import Canvas from "@/editor/Canvas";
import Palette from "@/editor/Palette";
import PropertyPanel from "@/editor/panels/PropertyPanel";
import { isInputNode, isAgentNode, type AppNode } from "@/editor/nodeTypes";

// /editor/new가 미리 깔아두는 기본 노드 — Input 1개(왼쪽) + Output 1개(오른쪽).
// ⚠ 함수로 둔다(모듈 상수 ❌): 모듈 1회 평가면 seed id가 세션 내내 고정돼, createNode의 '매번 고유 id'
//   취지에 어긋난다(6단계 저장 후 같은 세션 두 파이프라인이 seed id 충돌). 아래 useState 게으른
//   초기화로 마운트마다 새 id를 1회만 생성한다.
function createSeedNodes(): AppNode[] {
  return [createNode("input", { x: 80, y: 160 }), createNode("output", { x: 520, y: 160 })];
}

export default function EditorPage() {
  // seed는 useState 게으른 초기화로 '마운트마다 1회' 생성 → /editor/new를 다시 열면 새 id를 받는다.
  const [initialNodes] = useState(createSeedNodes);
  // 직접 드는 상태(원칙 ②): nodes/edges(React Flow 훅) + 선택 노드 id(우 패널용, 5단계 소비).
  const [nodes, setNodes, onNodesChange] = useNodesState<AppNode>(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  // 팔레트가 쓰는 '존재하는 타입 집합' — 노드 배열 전체가 아니라 멤버십만 넘겨 위치 변경과 분리(원칙 ②).
  const takenTypes = new Set(nodes.map((n) => n.type));

  // 노드 클릭 → 우 패널이 편집할 노드 id 저장(5단계에서 패널이 읽는다).
  const onNodeClick: NodeMouseHandler<AppNode> = (_event, node) => setSelectedNodeId(node.id);
  // 빈 캔버스 클릭 → 선택 해제.
  const onPaneClick = () => setSelectedNodeId(null);
  // 노드 삭제(Backspace/Delete) 시 죽은 선택 id 정리(없으면 5단계 패널이 사라진 노드를 읽어 오류).
  const onNodesDelete: OnNodesDelete<AppNode> = (deleted) => {
    if (deleted.some((n) => n.id === selectedNodeId)) setSelectedNodeId(null);
    // Input 노드를 통째로 지우면 입력 칸이 모두 사라져 에이전트들의 fieldId가 전부 고아가 된다 → '전체'(undefined)로 되돌린다.
    if (deleted.some(isInputNode)) {
      setNodes((nds) =>
        nds.map((n) =>
          isAgentNode(n) && n.data.fieldId !== undefined
            ? { ...n, data: { ...n.data, fieldId: undefined } }
            : n,
        ),
      );
    }
  };

  // Provider는 useReactFlow(screenToFlowPosition 등)를 쓰는 Canvas를 감싸기만 하면 된다(§13).
  // 상태 훅(useNodesState 등)은 Provider 밖에서도 동작하므로 여기 EditorPage가 그대로 든다.
  return (
    <ReactFlowProvider>
      <div className="flex h-svh flex-col bg-surface">
        {/* 상단 툴바 — 저장/실행은 6·7단계에서 채운다. 지금은 뒤로가기만. */}
        <header className="flex items-center gap-3 bg-teal-deep px-6 py-3">
          <Button asChild variant="secondary" size="sm">
            <Link to="/">
              <ArrowLeftIcon /> 목록
            </Link>
          </Button>
          <span className="font-heading text-white">새 파이프라인</span>
        </header>

        {/* 본문 3분할: 팔레트(좌) / 캔버스(중) / 속성 패널(우).
            min-h-0 필수 — 없으면 캔버스가 0 높이로 collapse돼 노드가 안 보인다. */}
        <div className="flex min-h-0 flex-1">
          <Palette takenTypes={takenTypes} />

          {/* relative: Controls/MiniMap(절대배치)을 이 영역 안에 가둔다. min-w-0: 캔버스가 줄어들 수 있게. */}
          <main className="relative min-w-0 flex-1">
            <Canvas
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              setNodes={setNodes}
              setEdges={setEdges}
              onNodeClick={onNodeClick}
              onPaneClick={onPaneClick}
              onNodesDelete={onNodesDelete}
            />
          </main>

          {/* 우: 속성 패널 — 선택 노드를 편집(§8). 긴 폼은 여기(aside)가 스크롤한다. */}
          <aside className="w-80 shrink-0 overflow-y-auto border-l border-hairline bg-canvas">
            <PropertyPanel nodes={nodes} selectedNodeId={selectedNodeId} />
          </aside>
        </div>
      </div>
    </ReactFlowProvider>
  );
}
