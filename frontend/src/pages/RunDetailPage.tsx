// 실행 상세(/runs/:runId) — 한 실행의 결과를 전체화면으로 본다.
// 초기 데이터는 runLoader가 들고 온다(없는 id면 404 → ErrorPage). 결과 렌더는 7단계의 RunView를 그대로 재사용(중복 0).
// ⚠ useRunPolling은 프로젝트의 '유일한' useEffect다(원칙 ③) — 여기서 새 effect를 만들지 않는다.
import { useLoaderData, Link } from "react-router-dom";

import type { RunStatusResponse } from "@/lib/types";
import { useRunPolling } from "@/lib/useRunPolling";
import { Button } from "@/components/ui/button";
import PageHeader from "@/components/PageHeader";
import RunView from "@/run/RunView";

export default function RunDetailPage() {
  const initial = useLoaderData() as RunStatusResponse;
  // 아직 'running'인 실행을 열었을 때만 폴링한다(끝났으면 null → 훅이 즉시 early-return, 폴링 안 함).
  // onDelta는 안 넘긴다 → 캔버스가 없으니 glow 없이 결과만 갱신. live가 생기면 그게 최신값.
  const live = useRunPolling(initial.status === "running" ? initial.run_id : null);
  const run = live ?? initial;

  return (
    <div className="min-h-svh bg-surface">
      {/* 헤더: 실행 번호 + 로그 목록으로 돌아가기. RunStatusResponse엔 pipeline_name이 없어 run_id만 표시. */}
      <PageHeader title={`실행 #${run.run_id}`}>
        <Button asChild variant="secondary">
          <Link to="/runs">로그</Link>
        </Button>
      </PageHeader>

      {/* showInputs: 이 실행에 넣은 입력값을 맨 위에 보여준다(상세 전용). nodeLabels는 안 넘긴다 —
          캔버스가 없어 라벨 출처가 없다 → RunView가 node.label(실행 때 박제) ?? id로 폴백. */}
      <main className="mx-auto max-w-3xl p-6">
        <RunView run={run} showInputs />
      </main>
    </div>
  );
}
