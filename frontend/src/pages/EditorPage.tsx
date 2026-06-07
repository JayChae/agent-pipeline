// 에디터 화면 — 캔버스 + 3분할 셸(툴바/팔레트/캔버스/속성패널).
// 지금(3단계)은 골격만: 캔버스에 Input·Output 기본 노드가 보이고 드래그 이동되면 끝.
// 팔레트(4)·속성 패널(5)·저장/실행(6·7)은 자리만 잡아 두고 다음 단계에서 채운다.
import { ReactFlowProvider } from "@xyflow/react";
import { Link } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { NODE_DEFAULTS } from "@/lib/constants";
import Canvas from "@/editor/Canvas";
import type { AppNode } from "@/editor/nodeTypes";

// /editor/new가 미리 깔아두는 기본 노드 — Input 1개(왼쪽) + Output 1개(오른쪽).
// data는 NODE_DEFAULTS를 '호출'해 매번 새 객체로 만든다(공유 참조 오염 방지 — constants.ts 주석 참고).
const SEED_NODES: AppNode[] = [
  { id: "input-1", type: "input", position: { x: 80, y: 160 }, data: NODE_DEFAULTS.input() },
  { id: "output-1", type: "output", position: { x: 520, y: 160 }, data: NODE_DEFAULTS.output() },
];

export default function EditorPage() {
  return (
    // 훅(useReactFlow 등)을 쓰려면 전체를 Provider로 감싸야 한다(§13).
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
          <aside className="w-56 shrink-0 border-r border-hairline bg-canvas p-4 text-sm text-steel">
            팔레트 — 4단계
          </aside>

          {/* relative: Controls/MiniMap(절대배치)을 이 영역 안에 가둔다. min-w-0: 캔버스가 줄어들 수 있게. */}
          <main className="relative min-w-0 flex-1">
            <Canvas initialNodes={SEED_NODES} />
          </main>

          <aside className="w-80 shrink-0 border-l border-hairline bg-canvas p-4 text-sm text-steel">
            속성 패널 — 5단계
          </aside>
        </div>
      </div>
    </ReactFlowProvider>
  );
}
