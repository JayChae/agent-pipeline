// 실행 결과 렌더 — 플레이그라운드(Playground)와 실행 상세 페이지(/runs/:runId)가 '똑같이' 재사용한다(중복 0, §9).
// 입력은 폴링이 누적한 RunStatusResponse 하나(+ 노드 id를 사람이 읽을 라벨로 바꿀 선택적 매핑).
import type { RunFailureResult, RunStatusResponse, ToolCall } from "@/lib/types";
import { cn } from "@/lib/utils";
import { RUN_STATUS_META, TOOL_OPTIONS } from "@/lib/constants";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// 도구 id → 사람이 읽을 라벨(TOOL_OPTIONS). 없으면 id 원문 그대로(옛 실행/직접 저장).
// AgentNode의 modelLabel과 같은 모양 — 코드베이스의 'id→라벨' 패턴을 하나로 맞춘다.
function toolLabel(id: string): string {
  return TOOL_OPTIONS.find((t) => t.id === id)?.label ?? id;
}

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

// 도구 호출 묶음 — 기본 접힘(<details>). 답변 텍스트가 주인공이고 툴 내역은 부가라 접어 둔다.
// 요약(도구 라벨·건수)만 항상 보이고, 펼치면 호출별 인자(args dict)·반환(result str)을 ValueBlock으로 보여준다.
function ToolCalls({ calls }: { calls: ToolCall[] }) {
  return (
    <details className="rounded-md border border-hairline bg-surface/50 px-2 py-1">
      <summary className="cursor-pointer text-xs text-steel">도구 호출 {calls.length}건</summary>
      <div className="mt-2 flex flex-col gap-2">
        {calls.map((call, i) => (
          <div
            key={i}
            className="flex flex-col gap-1 border-t border-hairline pt-2 first:border-0 first:pt-0"
          >
            <p className="text-xs font-medium text-ink">{toolLabel(call.name)}</p>
            <p className="text-[11px] text-steel">인자</p>
            <ValueBlock value={call.args} />
            {call.result && (
              <>
                <p className="text-[11px] text-steel">반환</p>
                <ValueBlock value={call.result} />
              </>
            )}
          </div>
        ))}
      </div>
    </details>
  );
}

export default function RunView({
  run,
  nodeLabels,
  showInputs = false, // 입력값 블록을 보여줄지 — 상세 페이지만 켠다(에디터 플레이그라운드는 입력 textarea가 따로 있어 중복 방지).
}: {
  run: RunStatusResponse | null;
  nodeLabels?: Record<string, string>;
  showInputs?: boolean;
}) {
  if (!run) {
    return <p className="text-sm text-steel">아직 실행하지 않았습니다.</p>;
  }

  const status = RUN_STATUS_META[run.status];
  // 이 실행에 넣은 입력값(run.inputs) — 빈 값은 보여줄 게 없으니 건너뛴다(v3는 보통 {input: "<자유 텍스트>"} 하나).
  const inputValues = showInputs
    ? Object.values(run.inputs ?? {}).filter((v) => v != null && v !== "")
    : [];

  return (
    <div className="flex flex-col gap-4">
      {/* 헤더: 상태 + 합계(total_tokens/cost는 항상 존재, 노드 합 직접 계산 ❌ — §9-6). */}
      <div className="flex items-center gap-3">
        <Badge className={cn(status.className)}>{status.label}</Badge>
        <span className="text-xs text-steel">
          토큰 {run.total_tokens.toLocaleString()} · 비용 ${run.total_cost.toFixed(4)}
        </span>
      </div>

      {/* 입력 — 이 실행에 무엇을 넣었는지(run.inputs). "무엇을 실행했나"를 결과 위에 보여준다. */}
      {inputValues.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="font-heading text-sm text-ink">입력</h3>
          <Card size="sm">
            <CardContent className="flex flex-col gap-2">
              {inputValues.map((value, i) => (
                <ValueBlock key={i} value={value} />
              ))}
            </CardContent>
          </Card>
        </section>
      )}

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
                    {/* 실행 때 박제된 이름(node.label) 우선 → 에디터 캔버스 매핑 → 그래도 없으면 id(옛 실행). */}
                    <span className="truncate">{node.label ?? nodeLabels?.[id] ?? id}</span>
                    <Badge className={cn("ml-auto", meta.className)}>{meta.label}</Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-1.5 text-xs text-steel">
                  {node.message && <p className="text-status-error">{node.message}</p>}
                  {node.output != null && <ValueBlock value={node.output} />}
                  {node.tool_calls && node.tool_calls.length > 0 && (
                    <ToolCalls calls={node.tool_calls} />
                  )}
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
