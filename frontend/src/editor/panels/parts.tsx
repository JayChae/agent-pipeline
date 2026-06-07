// 속성 패널 3종(Input/Agent/Output)이 공유하는 작은 레이아웃 조각 — "직접 만드는 건 패널 레이아웃뿐"(원칙 ①).
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";
import { Label } from "@/components/ui/label";

// 패널 본문의 세로 레이아웃(제목 + 폼 칸들). 스크롤은 바깥 <aside>가 들고, 여기는 내용만 쌓는다.
export function PanelBody({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-4 p-4">
      <h2 className="font-heading text-sm text-ink">{title}</h2>
      {children}
    </div>
  );
}

// 설정이 없는 노드(Input/Output)용 '설명만' 패널 — 제목 + 두 문단을 두 패널이 공유(중복 제거).
export function InfoPanel({
  title,
  summary,
  detail,
}: {
  title: string;
  summary: ReactNode;
  detail: ReactNode;
}) {
  return (
    <PanelBody title={title}>
      <p className="text-sm leading-relaxed text-slate">{summary}</p>
      <p className="text-xs leading-relaxed text-steel">{detail}</p>
    </PanelBody>
  );
}

// 라벨 + 컨트롤 한 묶음(세로). hint는 컨트롤 아래 작은 안내 — error=true면 빨간색(§11 "알려주기").
export function Field({
  label,
  children,
  hint,
  error,
}: {
  label: string;
  children: ReactNode;
  hint?: ReactNode;
  error?: boolean;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label>{label}</Label>
      {children}
      {hint && <p className={cn("text-xs", error ? "text-status-error" : "text-steel")}>{hint}</p>}
    </div>
  );
}
