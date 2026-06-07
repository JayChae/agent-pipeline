// 화면 상단 헤더 띠(teal-deep, DESIGN.md hero-band 톤) — 목록·로그·실행상세 세 화면이 공유한다.
// 제목(왼쪽) + 액션 버튼(오른쪽, children) 한 모양만 담는다(중복 제거).
// ⚠ 에디터 Toolbar는 이름/설명 인라인 편집·저장이 섞여 모양이 달라 여기 합치지 않는다(별도 유지).
import type { ReactNode } from "react";

export default function PageHeader({
  title,
  children, // 오른쪽 액션(버튼/링크). 없으면 오른쪽 영역을 안 그린다.
}: {
  title: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="flex items-center justify-between gap-4 bg-teal-deep px-6 py-4">
      <h1 className="font-heading text-xl font-semibold text-white">{title}</h1>
      {children && <div className="flex items-center gap-2">{children}</div>}
    </header>
  );
}
