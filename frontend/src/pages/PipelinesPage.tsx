// 첫 화면 — 파이프라인 목록(카드 그리드). 데이터는 loader가 들고 오고(아래 useLoaderData),
// 삭제는 router.tsx의 action이 처리한다(fetcher로 호출만) → 이 파일에 useEffect가 0개다(원칙 ③).
import { useState } from "react";
import { useLoaderData, useFetcher, Link } from "react-router-dom";
import { PlusIcon, MoreVerticalIcon, Trash2Icon } from "lucide-react";

import type { PipelineSummary } from "@/lib/types";
import { formatUtc } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardAction,
  CardContent,
} from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
} from "@/components/ui/dropdown-menu";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogCancel,
  AlertDialogAction,
} from "@/components/ui/alert-dialog";

export default function PipelinesPage() {
  // loader가 GET /api/pipelines로 받아온 목록. (typegen이 없어 한 번만 타입 단언)
  const pipelines = useLoaderData() as PipelineSummary[];

  return (
    <div className="min-h-svh bg-surface">
      {/* 상단 헤더 띠 — 제품 정체성(teal-deep, DESIGN.md hero-band 톤) */}
      <header className="flex items-center justify-between gap-4 bg-teal-deep px-6 py-4">
        <h1 className="font-heading text-xl font-semibold text-white">파이프라인</h1>
        <div className="flex items-center gap-2">
          <Button asChild variant="secondary">
            <Link to="/runs">로그</Link>
          </Button>
          <NewPipelineButton />
        </div>
      </header>

      <main className="p-6">
        {pipelines.length === 0 ? (
          <EmptyState />
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {pipelines.map((p) => (
              <PipelineCard key={p.id} p={p} />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

// "+ 새 파이프라인" CTA — 헤더와 빈 상태 두 곳에서 같이 쓴다(중복 제거).
function NewPipelineButton() {
  return (
    <Button asChild>
      <Link to="/editor/new">
        <PlusIcon /> 새 파이프라인
      </Link>
    </Button>
  );
}

// 데이터가 0건일 때: 첫 파이프라인 만들기 CTA.
function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center gap-4 py-24 text-center">
      <p className="text-steel">아직 파이프라인이 없습니다. 첫 파이프라인을 만들어 보세요.</p>
      <NewPipelineButton />
    </div>
  );
}

// 목록 카드 1장. 카드마다 자기 삭제 fetcher·확인 상태를 들어 서로 독립적이다.
function PipelineCard({ p }: { p: PipelineSummary }) {
  const fetcher = useFetcher(); // 카드별 삭제 제출(상태 격리)
  const [confirmOpen, setConfirmOpen] = useState(false);

  return (
    <Card className="relative transition hover:ring-foreground/20">
      <CardHeader>
        <CardTitle className="truncate">{p.name}</CardTitle>
        <CardDescription className="line-clamp-2">
          {p.description ?? "설명 없음"}
        </CardDescription>
        {/* relative z-10 — 아래 '카드 전체 링크'보다 위에 떠 메뉴 버튼이 클릭되게 한다 */}
        <CardAction className="relative z-10">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-sm" aria-label="카드 메뉴">
                <MoreVerticalIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                variant="destructive"
                // ⚠ 드롭다운(모달)이 닫히며 body 잠금을 푸는 타이밍과 다이얼로그(모달)가 거는
                //   타이밍이 겹치면 화면이 멈출 수 있다 → 다음 틱으로 미뤄 연다.
                onSelect={() => setTimeout(() => setConfirmOpen(true))}
              >
                <Trash2Icon /> 삭제
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </CardAction>
      </CardHeader>

      <CardContent className="text-xs text-steel">
        수정일 {formatUtc(p.updated_at)}
      </CardContent>

      {/* 카드 전체를 편집 화면 링크로 덮는다(메뉴 버튼만 z-10로 위에 떠 클릭됨). */}
      <Link
        to={`/editor/${p.id}`}
        aria-label={`${p.name} 편집`}
        className="absolute inset-0"
      />

      {/* 삭제 확인 — 파괴적 동작이라 AlertDialog 사용. 취소/삭제 클릭 시 자동으로 닫힌다. */}
      <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>파이프라인을 삭제할까요?</AlertDialogTitle>
            <AlertDialogDescription>
              ‘{p.name}’을(를) 삭제합니다. 실행 기록은 보존됩니다.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>취소</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              // "/"의 action으로 POST → 성공 시 "/" loader가 자동 재검증되어 카드가 사라진다.
              onClick={() =>
                fetcher.submit({ id: String(p.id) }, { method: "post", action: "/" })
              }
            >
              삭제
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Card>
  );
}
