// 실행 결과 렌더 — 플레이그라운드(Playground)와 실행 상세 페이지(/runs/:runId)가 '똑같이' 재사용한다(중복 0, §9).
// 입력은 폴링이 누적한 RunStatusResponse 하나(+ 노드 id를 사람이 읽을 라벨로 바꿀 선택적 매핑).
import type { RunFailureResult, RunStatusResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { RUN_STATUS_META } from "@/lib/constants";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// 값이 dict면 보기 좋게 들여쓴 JSON으로, 문자열이면 그대로(§9-4: 결과 값은 dict 또는 문자열).
function ValueBlock({ value }: { value: unknown }) {
  if (typeof value === "string") {
    return <p className="whitespace-pre-wrap text-sm text-ink">{value}</p>;
  }
  return (
    <pre className="overflow-x-auto rounded-md bg-surface p-2 text-xs text-ink">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export default function RunView({
  run,
  nodeLabels,
}: {
  run: RunStatusResponse | null;
  nodeLabels?: Record<string, string>;
}) {
  if (!run) {
    return <p className="text-sm text-steel">아직 실행하지 않았습니다.</p>;
  }

  const status = RUN_STATUS_META[run.status];

  return (
    <div className="flex flex-col gap-4">
      {/* 헤더: 상태 + 합계(total_tokens/cost는 항상 존재, 노드 합 직접 계산 ❌ — §9-6). */}
      <div className="flex items-center gap-3">
        <Badge className={cn(status.className)}>{status.label}</Badge>
        <span className="text-xs text-steel">
          토큰 {run.total_tokens.toLocaleString()} · 비용 ${run.total_cost.toFixed(4)}
        </span>
      </div>

      {/* 최종 결과 — status로 분기해 읽는다(§5-2 오버로드). */}
      {run.status === "done" && (
        <FinalResult result={run.final_result as Record<string, unknown> | null} />
      )}
      {run.status === "error" && (
        <ErrorResult error={run.error} result={run.final_result as RunFailureResult | null} />
      )}
      {run.status === "running" && <p className="text-sm text-steel">실행 중입니다…</p>}

      {/* 노드별 결과(부가) — 누적된 run.nodes 전체. 라벨이 있으면 사람이 읽게, 없으면 node id. */}
      {Object.keys(run.nodes).length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="font-heading text-sm text-ink">노드별 결과</h3>
          {Object.entries(run.nodes).map(([id, node]) => {
            const meta = RUN_STATUS_META[node.status];
            // 토큰·소요시간은 있는 것만 " · "로 이어 한 줄로(둘 다 없으면 줄 자체를 안 그린다).
            const stats = [
              node.tokens != null ? `토큰 ${node.tokens.toLocaleString()}` : null,
              node.duration_ms != null ? `${node.duration_ms}ms` : null,
            ].filter(Boolean);
            return (
              <Card key={id} size="sm">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-sm text-ink">
                    <span className="truncate">{nodeLabels?.[id] ?? id}</span>
                    <Badge className={cn("ml-auto", meta.className)}>{meta.label}</Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-1.5 text-xs text-steel">
                  {node.message && <p className="text-status-error">{node.message}</p>}
                  {node.output != null && <ValueBlock value={node.output} />}
                  {stats.length > 0 && <p>{stats.join(" · ")}</p>}
                </CardContent>
              </Card>
            );
          })}
        </section>
      )}
    </div>
  );
}

// done: final_result = { [agentLabel]: 결과 }. Output에 '직접 연결된' Agent만 포함된다(graph.py).
function FinalResult({ result }: { result: Record<string, unknown> | null }) {
  const entries = result ? Object.entries(result) : [];
  if (entries.length === 0) {
    return <p className="text-sm text-steel">결과가 비어 있습니다.</p>;
  }
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-heading text-sm text-ink">최종 결과</h3>
      {entries.map(([label, value]) => (
        <Card key={label} size="sm">
          <CardHeader>
            <CardTitle className="text-sm text-ink">{label}</CardTitle>
          </CardHeader>
          <CardContent>
            <ValueBlock value={value} />
          </CardContent>
        </Card>
      ))}
    </section>
  );
}

// error: final_result = { partial, failed_node }. error 메시지 + 멈춘 지점 + 그때까지의 부분 결과(§9-4).
function ErrorResult({
  error,
  result,
}: {
  error: string | null;
  result: RunFailureResult | null;
}) {
  const partial = result?.partial ? Object.entries(result.partial) : [];
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-heading text-sm text-status-error">실행 실패</h3>
      {error && <p className="text-sm text-status-error">{error}</p>}
      {result?.failed_node && (
        <p className="text-xs text-steel">멈춘 지점: {result.failed_node}</p>
      )}
      {partial.length > 0 && (
        <>
          <h4 className="text-xs text-steel">그때까지의 부분 결과</h4>
          {partial.map(([id, value]) => (
            <Card key={id} size="sm">
              <CardHeader>
                <CardTitle className="text-sm text-ink">{id}</CardTitle>
              </CardHeader>
              <CardContent>
                <ValueBlock value={value} />
              </CardContent>
            </Card>
          ))}
        </>
      )}
    </section>
  );
}
