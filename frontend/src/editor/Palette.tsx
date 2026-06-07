// 좌측 팔레트 — 노드를 드래그해 캔버스에 떨군다(HTML Drag&Drop, 데스크톱 전제 §13).
// 드래그 시작 때 노드 타입을 dataTransfer에 실어 보내고, Canvas의 onDrop이 같은 키로 꺼내 노드를 만든다.
import type { DragEvent } from "react";

import type { NodeType } from "@/lib/types";
import { NODE_META, RF_DRAG_MIME } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { Card } from "@/components/ui/card";

// 나열 순서 = NODE_META 정의 순서(input·agent·output). 라벨·아이콘·single은 모두 NODE_META 한 곳에서.
const PALETTE_TYPES = Object.keys(NODE_META) as NodeType[];

// 드래그 시작 — 어떤 타입을 끌고 있는지 dataTransfer에 적는다(Canvas onDrop이 이 키로 읽음).
function onDragStart(event: DragEvent, type: NodeType) {
  event.dataTransfer.setData(RF_DRAG_MIME, type);
  event.dataTransfer.effectAllowed = "move";
}

// takenTypes: 지금 캔버스에 존재하는 노드 '타입 집합'(EditorShell이 계산해 넘김).
// 노드 배열 전체가 아니라 타입 멤버십만 받아, 위치 드래그 같은 무관한 변경과 분리한다(원칙 ②).
// (React Flow가 node.type을 string으로 주므로 Set<string> — has(nodeType)는 그대로 동작.)
export default function Palette({ takenTypes }: { takenTypes: Set<string> }) {
  return (
    <aside className="w-56 shrink-0 border-r border-hairline bg-canvas p-4">
      <p className="text-xs font-medium text-steel">
        생성: 노드를 캔버스로 끌어다 놓으세요
      </p>
      <p className="mb-3 text-xs font-medium text-steel whitespace-nowrap">
        삭제: Backspace / Delete 키
      </p>
      <div className="flex flex-col gap-2">
        {PALETTE_TYPES.map((type) => {
          const { label, icon: Icon, single } = NODE_META[type];
          // 파생값 계산(별도 state ❌ — 원칙 ②): single 타입이 이미 캔버스에 있으면 비활성.
          const disabled = single && takenTypes.has(type);
          return (
            <Card
              key={type}
              size="sm"
              draggable={!disabled}
              onDragStart={(e) => onDragStart(e, type)}
              aria-disabled={disabled}
              className={cn(
                "flex-row items-center gap-2 px-3 py-2",
                disabled
                  ? "cursor-not-allowed opacity-50"
                  : "cursor-grab hover:ring-brand-green/40 active:cursor-grabbing",
              )}
            >
              <Icon className="size-4 text-slate" />
              <span className="text-sm text-ink">{label}</span>
            </Card>
          );
        })}
      </div>
    </aside>
  );
}
