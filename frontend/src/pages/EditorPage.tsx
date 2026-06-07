// 에디터 화면 — 캔버스 + 3분할 셸(툴바/팔레트/캔버스/속성패널). 상태(nodes/edges/선택)는 여기가 소유.
// 6단계: 저장/불러오기. loader가 가져온 그래프로 복원하고, 상단 Toolbar가 저장(POST/PUT)한다.
import { useCallback, useRef, useState } from "react";
import { ReactFlowProvider, useNodesState, useEdgesState } from "@xyflow/react";
import type {
  Edge,
  NodeMouseHandler,
  OnNodesChange,
  OnEdgesChange,
  OnNodesDelete,
} from "@xyflow/react";
import { useBlocker, useLoaderData, useParams } from "react-router-dom";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { createNode } from "@/lib/constants";
import type { NodeState, PipelineResponse } from "@/lib/types";
import Canvas from "@/editor/Canvas";
import Palette from "@/editor/Palette";
import Toolbar from "@/editor/Toolbar";
import PropertyPanel from "@/editor/panels/PropertyPanel";
import { isInputNode, isAgentNode, type AppNode } from "@/editor/nodeTypes";

// /editor/new가 미리 깔아두는 기본 노드 — Input 1개(왼쪽) + Output 1개(오른쪽).
function createSeedNodes(): AppNode[] {
  return [createNode("input", { x: 80, y: 160 }), createNode("output", { x: 520, y: 160 })];
}

// 라우트 element(얇은 래퍼) — loader 데이터를 읽고, key로 '리마운트 경계'를 만든다.
// ⚠ 같은 라우트에서 :pipelineId만 바뀌면 React Router는 컴포넌트를 다시 마운트하지 않고
//   loader만 재실행한다(RR v7 공식) → key를 id로 주면 id가 바뀔 때 새 인스턴스가 되어
//   아래 useState의 그래프 seed가 새 파이프라인 것으로 다시 적용된다.
export default function EditorPage() {
  const loaded = useLoaderData() as PipelineResponse | undefined; // /editor/new는 loader 없음 → undefined
  const { pipelineId } = useParams();
  return (
    <Editor
      key={pipelineId ?? "new"}
      loaded={loaded ?? null}
      pipelineId={pipelineId ? Number(pipelineId) : null}
    />
  );
}

type EditorProps = { loaded: PipelineResponse | null; pipelineId: number | null };

function Editor({ loaded, pipelineId }: EditorProps) {
  const restored = loaded?.graph ?? null;

  // 직접 드는 상태(원칙 ②): nodes/edges(React Flow 훅) + 선택 노드 id.
  // loader 그래프가 있으면 복원, 없으면(/editor/new) 기본 Input·Output을 seed.
  // ⚠ restored.nodes는 일반 Node[]지만 우리가 저장한 그래프라 AppNode[]로 단언(seed 경계에서 1회).
  const [initialNodes] = useState<AppNode[]>(() =>
    restored?.nodes ? (restored.nodes as AppNode[]) : createSeedNodes(),
  );
  const [initialEdges] = useState<Edge[]>(() => restored?.edges ?? []);
  const [nodes, setNodes, onNodesChange] = useNodesState<AppNode>(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initialEdges);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  // 변경 추적: 화면에 안 그리므로 state가 아니라 ref. 동기적으로 set해야 저장 직후
  // 우리 리다이렉트(navigate)가 아래 이탈 경고에 스스로 막히지 않는다.
  const dirty = useRef(false);
  const markDirty = useCallback(() => {
    dirty.current = true;
  }, []);
  const clearDirty = useCallback(() => {
    dirty.current = false;
  }, []);
  const isDirty = useCallback(() => dirty.current, []);

  // 실행 글로우(7단계) — 폴링이 받은 '변한 노드만' status/output을 노드 data에 반영한다.
  // ⚠ updateNodeData 대신 '함수형 setNodes'를 쓴다: 함수형 set은 onNodesChange를 거치지 않아
  //   글로우가 그래프를 dirty로 만들지 않는다(실행만 했는데 이탈 경고가 뜨던 문제 제거).
  //   data에는 화면이 쓰는 status/output만 병합(tokens 등은 RunView가 run.nodes에서 읽으므로 노드엔 안 넣음).
  // status/output은 세 노드 data 모두에 있는 선택 필드라 병합이 안전 — union 스프레드라 AppNode 단언이 필요하다.
  const applyGlow = useCallback(
    (delta: Record<string, NodeState>) =>
      setNodes((nds) =>
        nds.map((n): AppNode => {
          const st = delta[n.id];
          return st
            ? ({ ...n, data: { ...n.data, status: st.status, output: st.output } } as AppNode)
            : n;
        }),
      ),
    [setNodes],
  );
  // 실행 글로우 청소 — 실행 시작 직전(이전 잔상)·서랍 닫을 때(편집 모드 복귀) 호출. 뱃지가 사라진다.
  const clearGlow = useCallback(
    () =>
      setNodes((nds) =>
        nds.map((n): AppNode =>
          n.data.status === undefined && n.data.output === undefined
            ? n
            : ({ ...n, data: { ...n.data, status: undefined, output: undefined } } as AppNode),
        ),
      ),
    [setNodes],
  );

  // 이탈 경고(결정 D3) — 변경이 있는 채 '앱 내 다른 화면'으로 이동하면 가로챈다.
  // ⚠ useBlocker는 새로고침/탭 닫기는 못 막는다(클라이언트 이동만) — 의도적으로 범위 밖(원칙 ③).
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty.current && currentLocation.pathname !== nextLocation.pathname,
  );

  // 팔레트가 쓰는 '존재하는 타입 집합' — 멤버십만 넘겨 위치 변경과 분리(원칙 ②).
  const takenTypes = new Set(nodes.map((n) => n.type));

  // 실행 중 '데이터 흐름' 애니메이션 — 실행 중이면(노드 하나라도 running) 모든 엣지를 animated로.
  // ⚠ 별도 state 없이 노드 status에서 파생(글로우가 끝나면 자동으로 멈춘다). 저장 시엔 strip된다(utils).
  const anyRunning = nodes.some((n) => n.data.status === "running");
  const displayEdges = anyRunning ? edges.map((e) => ({ ...e, animated: true })) : edges;

  // 변경 통지를 끼운 핸들러 — 선택('select')·측정('dimensions')은 편집이 아니라 제외,
  // 그 외(이동·추가·삭제·패널 수정[replace])만 '변경됨'으로 본다.
  // useCallback: 안정적 identity로 <ReactFlow>에 매 렌더 새 함수가 내려가지 않게 한다(deps 전부 안정).
  const handleNodesChange = useCallback<OnNodesChange<AppNode>>(
    (changes) => {
      onNodesChange(changes);
      if (changes.some((c) => c.type !== "select" && c.type !== "dimensions")) markDirty();
    },
    [onNodesChange, markDirty],
  );
  const handleEdgesChange = useCallback<OnEdgesChange<Edge>>(
    (changes) => {
      onEdgesChange(changes);
      if (changes.some((c) => c.type !== "select")) markDirty();
    },
    [onEdgesChange, markDirty],
  );

  const onNodeClick: NodeMouseHandler<AppNode> = (_event, node) => setSelectedNodeId(node.id);
  const onPaneClick = () => setSelectedNodeId(null);
  const onNodesDelete: OnNodesDelete<AppNode> = (deleted) => {
    if (deleted.some((n) => n.id === selectedNodeId)) setSelectedNodeId(null);
    // Input 노드를 통째로 지우면 입력 칸이 사라져 에이전트 fieldId가 전부 고아가 된다 → '전체'(undefined)로.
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

  // Provider는 useReactFlow(toObject/screenToFlowPosition 등)를 쓰는 Toolbar·Canvas를 감싸야 한다(§13).
  return (
    <ReactFlowProvider>
      <div className="flex h-svh flex-col bg-surface">
        {/* 상단 툴바 — Provider 안이라 toObject()로 저장 가능(§7-5). */}
        <Toolbar
          pipelineId={pipelineId}
          initialName={loaded?.name ?? ""}
          initialDescription={loaded?.description ?? ""}
          markDirty={markDirty}
          clearDirty={clearDirty}
          isDirty={isDirty}
          applyGlow={applyGlow}
          clearGlow={clearGlow}
        />

        {/* 본문 3분할: 팔레트(좌) / 캔버스(중) / 속성 패널(우). */}
        <div className="flex min-h-0 flex-1">
          <Palette takenTypes={takenTypes} />

          <main className="relative min-w-0 flex-1">
            <Canvas
              nodes={nodes}
              edges={displayEdges}
              onNodesChange={handleNodesChange}
              onEdgesChange={handleEdgesChange}
              setNodes={setNodes}
              setEdges={setEdges}
              onNodeClick={onNodeClick}
              onPaneClick={onPaneClick}
              onNodesDelete={onNodesDelete}
              markDirty={markDirty}
              fitView={!restored?.viewport} // 새 파이프라인은 화면 맞춤, 복원 시엔 저장된 viewport 사용
              defaultViewport={restored?.viewport}
            />
          </main>

          <aside className="w-80 shrink-0 overflow-y-auto border-l border-hairline bg-canvas">
            <PropertyPanel nodes={nodes} selectedNodeId={selectedNodeId} />
          </aside>
        </div>
      </div>

      {/* 저장 안 한 채 떠나려 하면 확인창(useBlocker). */}
      {blocker.state === "blocked" && (
        <AlertDialog open>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>저장하지 않은 변경사항이 있습니다</AlertDialogTitle>
              <AlertDialogDescription>
                이 화면을 떠나면 저장하지 않은 변경사항이 사라집니다. 떠나시겠어요?
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel onClick={() => blocker.reset?.()}>머무르기</AlertDialogCancel>
              <AlertDialogAction onClick={() => blocker.proceed?.()}>나가기</AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      )}
    </ReactFlowProvider>
  );
}
