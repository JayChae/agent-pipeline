// 캔버스에 그려지는 3종 노드(Input/Agent/Output)가 공통으로 쓰는 "껍데기".
// 아이콘 + 제목 + 상태 뱃지 + 연결 핸들(Handle)을 한곳에 모아, 각 노드는 이걸 얇게 감싸기만 한다(원칙 ①).
import type { ReactNode } from "react";
import { Handle, Position } from "@xyflow/react";

import type { NodeStatus } from "@/lib/types";
import { cn } from "@/lib/utils";
import {
  Card,
  CardHeader,
  CardTitle,
  CardAction,
  CardContent,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

// 노드 상태 → 뱃지 표현. NodeStatus엔 "idle"이 없으므로(런타임 폴링 값이라 평소엔 비어 있음)
// status가 undefined면 idle로 폴백한다. 색은 @theme의 status 토큰(bg-status-*)을 그대로 쓴다.
const STATUS_META = {
  idle: { label: "대기", className: "bg-muted text-steel" },
  running: { label: "실행중", className: "bg-status-running text-white animate-pulse" },
  done: { label: "완료", className: "bg-status-done text-teal-deep" }, // 밝은 초록 → 글자는 어둡게
  error: { label: "오류", className: "bg-status-error text-white" },
} as const;

function StatusBadge({ status }: { status?: NodeStatus }) {
  const meta = STATUS_META[status ?? "idle"];
  return <Badge className={cn(meta.className)}>{meta.label}</Badge>;
}

// 연결점(핸들) 스타일 — 기본(작은 회색 점)보다 크되 색은 부드럽게:
// 연한 초록(brand-green-soft) 채움 + 초록 테두리 = 너무 진하지 않은 둥근 점.
// inline style은 React Flow의 .react-flow__handle 기본 스타일을 확실히 덮는다(우선순위 안전).
const HANDLE_STYLE = {
  width: 12,
  height: 12,
  borderRadius: "9999px",
  background: "var(--color-brand-green-soft)",
  border: "2px solid #ffffff",
};

type NodeShellProps = {
  icon: ReactNode; // lucide 아이콘
  title: string; // "입력" / data.label / "결과"
  status?: NodeStatus; // undefined = idle(회색)
  hasTarget?: boolean; // 입력 핸들(왼쪽) 표시 — Agent/Output
  hasSource?: boolean; // 출력 핸들(오른쪽) 표시 — Input/Agent
  selected?: boolean; // 선택 시 ring 강조
  children?: ReactNode; // 본체 요약(모델명 등)
};

export default function NodeShell({
  icon,
  title,
  status,
  hasTarget,
  hasSource,
  selected,
  children,
}: NodeShellProps) {
  return (
    <Card
      size="sm"
      // w-56: RF 노드는 고유 크기가 없으므로 폭을 고정한다.
      // overflow-visible: 핸들이 카드 가장자리 밖으로 살짝 나오므로 잘리지 않게 한다(Card 기본은 overflow-hidden).
      className={cn("w-56 overflow-visible", selected && "ring-2 ring-brand-green/60")}
    >
      {/* 입력 핸들(왼쪽) — 단일 핸들이라 id 불필요(여러 핸들은 향후 Router 과제 — §13) */}
      {hasTarget && <Handle type="target" position={Position.Left} style={HANDLE_STYLE} />}

      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-ink [&>svg]:size-4 [&>svg]:text-slate">
          {icon}
          <span className="truncate">{title}</span>
        </CardTitle>
        <CardAction>
          <StatusBadge status={status} />
        </CardAction>
      </CardHeader>

      {children && <CardContent className="text-xs text-steel">{children}</CardContent>}

      {/* 출력 핸들(오른쪽) */}
      {hasSource && <Handle type="source" position={Position.Right} style={HANDLE_STYLE} />}
    </Card>
  );
}
