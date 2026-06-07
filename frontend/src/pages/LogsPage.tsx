// 로그 목록(/runs) — 지난 실행을 표로 모아 본다. 데이터는 runsLoader가 들고 온다(useEffect 0 — 원칙 ③).
// ?pipeline_id=가 있으면 해당 파이프라인 실행만(딥링크 전용). 행 클릭 → /runs/:id 상세.
import {
  useLoaderData,
  useNavigate,
  useSearchParams,
  Link,
} from "react-router-dom";

import type { RunSummary } from "@/lib/types";
import { formatUtc, formatDuration } from "@/lib/utils";
import { RUN_STATUS_META } from "@/lib/constants";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import PageHeader from "@/components/PageHeader";
import NewPipelineButton from "@/components/NewPipelineButton";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";

export default function LogsPage() {
  // loader가 GET /api/runs로 받아온 실행 목록(최신순). (typegen이 없어 한 번만 타입 단언 — PipelinesPage와 동일)
  const runs = useLoaderData() as RunSummary[];
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const filtered = params.has("pipeline_id"); // 특정 파이프라인으로 좁혀 들어왔는가(빈 상태 문구 분기용)

  return (
    <div className="min-h-svh bg-surface">
      <PageHeader title="로그">
        <Button asChild variant="secondary">
          <Link to="/">목록</Link>
        </Button>
        <NewPipelineButton />
      </PageHeader>

      <main className="p-6">
        {runs.length === 0 ? (
          <EmptyState filtered={filtered} />
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>파이프라인</TableHead>
                <TableHead>상태</TableHead>
                <TableHead>시작</TableHead>
                <TableHead>소요</TableHead>
                <TableHead className="text-right">토큰</TableHead>
                <TableHead className="text-right">비용</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {runs.map((r) => {
                const meta = RUN_STATUS_META[r.status]; // 상태 뱃지(라벨·색) — RunView·NodeShell과 공유
                const go = () => navigate(`/runs/${r.id}`);
                return (
                  // 표 행 전체를 클릭/Enter로 상세 이동(접근성). <tr>은 <Link>로 깔끔히 못 감싸 onClick 관용구 사용.
                  <TableRow
                    key={r.id}
                    role="link"
                    tabIndex={0}
                    aria-label={`${r.pipeline_name} 실행 상세`}
                    onClick={go}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") go();
                    }}
                    className="cursor-pointer"
                  >
                    <TableCell className="font-medium text-ink">
                      {r.pipeline_name}
                    </TableCell>
                    <TableCell>
                      <Badge className={meta.className}>{meta.label}</Badge>
                    </TableCell>
                    <TableCell className="text-steel">
                      {formatUtc(r.created_at)}
                    </TableCell>
                    <TableCell className="text-steel">
                      {formatDuration(r.created_at, r.finished_at)}
                    </TableCell>
                    <TableCell className="text-right text-steel">
                      {r.total_tokens.toLocaleString()}
                    </TableCell>
                    <TableCell className="text-right text-steel">
                      ${r.total_cost.toFixed(4)}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </main>
    </div>
  );
}

// 데이터가 0건일 때. 필터로 들어왔는데 0건이면 '전체엔 기록이 있을 수도'라 전체 보기 탈출구를 준다.
function EmptyState({ filtered }: { filtered: boolean }) {
  return (
    <div className="flex flex-col items-center justify-center gap-4 py-24 text-center">
      <p className="text-steel">
        {filtered
          ? "이 파이프라인의 실행 기록이 없습니다."
          : "아직 실행 기록이 없습니다."}
      </p>
      {filtered && (
        <Button asChild variant="secondary">
          <Link to="/runs">전체 로그 보기</Link>
        </Button>
      )}
    </div>
  );
}
