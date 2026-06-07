// 실행 상태 폴링 훅 — ⚠ 이 파일이 프로젝트의 '유일한' useEffect/setInterval(원칙 ③·§9).
// ~1초마다 GET /api/runs/{id}?since=cursor 로 '바뀐 노드만'(델타) 받아:
//   ① onDelta로 캔버스에 반영(에디터에서만 — 변한 노드만 updateNodeData) ②델타를 내부에서 누적해
//   run.nodes를 '항상 전체'로 유지(RunView가 Drawer·상세 페이지 양쪽에서 동일 동작). status가 done/error면 정지.
import { useEffect, useState } from "react";

import * as api from "@/lib/api";
import type { NodeState, RunStatusResponse } from "@/lib/types";

export function useRunPolling(
  runId: number | null,
  // onDelta: 이번 틱에 '바뀐 노드만'(델타). 에디터(Playground)만 넘겨 캔버스 글로우에 쓴다.
  //          캔버스가 없는 상세 페이지는 안 넘기면 된다(= glow 없이 결과만).
  //          ⚠ 호출부에서 useCallback으로 안정화해 넘긴다(updateNodeData는 stable) → 재구독 없이 deps에 포함.
  onDelta?: (nodes: Record<string, NodeState>) => void,
): RunStatusResponse | null {
  const [run, setRun] = useState<RunStatusResponse | null>(null);

  useEffect(() => {
    if (runId === null) return;
    const id = runId; // null 아님이 확정된 값(아래 클로저에서 number로 사용)
    let cursor = -1;
    let alive = true;
    let inflight = false; // ⚠ 응답이 1초보다 느릴 때 tick이 겹쳐 cursor가 경합하지 않게(중복 요청 방지)

    const tick = async () => {
      if (inflight) return; // 직전 요청이 아직 안 끝났으면 이번 틱은 건너뛴다
      inflight = true;
      try {
        const data = await api.getRun(id, cursor); // GET /api/runs/{id}?since=cursor
        if (!alive) return;
        cursor = data.cursor; // 받은 cursor를 다음 since로
        onDelta?.(data.nodes); // 캔버스: 바뀐 노드만 updateNodeData(전체 setNodes ❌ — §13)
        // 델타를 누적해 run.nodes를 '항상 전체'로 유지(외부 누적 state 없이 여기 한 곳뿐 — 원칙 ②).
        // ⚠ 같은 run일 때만 이전 nodes를 병합한다 — runId가 바뀐 직후 첫 틱이 옛 실행 노드를 물려받지 않게.
        setRun((prev) => {
          // 같은 run의 누적분만 물려받는다(runId가 다르면 null → ...undefined=빈 병합 → 옛 실행 잔상 없음).
          const base = prev?.run_id === data.run_id ? prev : null;
          // nodes는 증분 델타를, inputs는 전체 로드(since<0)에서만 온 값을 누적분 위에 덮어쓴다(둘 다 항상 전체 유지).
          return {
            ...data,
            inputs: { ...base?.inputs, ...data.inputs },
            nodes: { ...base?.nodes, ...data.nodes },
          };
        });
        if (data.status === "done" || data.status === "error") clearInterval(timer); // 종료면 정지
      } catch {
        // ⚠ 폴링 실패(네트워크·404 등)는 '에러로 마감'한다 — 안 그러면 1초마다 무한 재시도하고
        //   running이 안 풀려 서랍이 안 닫힌다. 첫 틱 실패로 prev가 없거나 다른 run이면 기본값으로 채운다.
        if (!alive) return;
        clearInterval(timer);
        setRun((prev) => {
          const same = prev?.run_id === id;
          return {
            run_id: id,
            status: "error",
            inputs: same ? prev.inputs : {},
            final_result: null,
            error: "실행 상태를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
            total_tokens: same ? prev.total_tokens : 0,
            total_cost: same ? prev.total_cost : 0,
            nodes: same ? prev.nodes : {},
            cursor,
          };
        });
      } finally {
        inflight = false;
      }
    };

    const timer = setInterval(tick, 1000);
    tick(); // 즉시 1회
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [runId, onDelta]);

  return run; // run.nodes = 누적된 '전체'(RunView용) · 캔버스 glow는 onDelta로 처리
}
