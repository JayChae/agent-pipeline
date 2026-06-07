// 플레이그라운드 — 실행 서랍(shadcn Sheet, 오른쪽). ⚠ 비모달(modal=false)이라 캔버스가 흐려지지 않고 그대로 보인다
//   → 노드가 빛나는 걸 옆에서 본다(§9, 피드백 #2). 바깥(캔버스) 클릭으로는 닫히지 않는다.
//   ① 입력 폼(Input 노드 inputSchema로 자동 생성) ② 실행/취소 버튼 ③ <RunView/>(결과).
// ⚠ 폴링(runId + useRunPolling)은 Sheet '바깥'(이 컴포넌트 최상위)에 둔다 — Sheet는 닫히면 내용이
//   unmount돼 폴링이 끊기기 때문(설계 결정 A). 이 컴포넌트는 Toolbar 안이라 서랍 열림과 무관히 살아 있다.
import { useState } from "react";
import { useReactFlow } from "@xyflow/react";
import { PlayIcon } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Field } from "@/editor/panels/parts";
import * as api from "@/lib/api";
import { coerceInputs, toMessage } from "@/lib/utils";
import { useRunPolling } from "@/lib/useRunPolling";
import type { InputField, NodeState } from "@/lib/types";
import RunView from "@/run/RunView";
import { isInputNode, isAgentNode, type AppNode } from "./nodeTypes";

type PlaygroundProps = {
  pipelineId: number | null; // null이면 아직 저장 안 된 새 파이프라인 → 실행 불가
  isDirty: () => boolean; // 저장 안 된 변경이 있으면 실행 막기(백엔드는 '저장된' 그래프를 실행)
  applyGlow: (delta: Record<string, NodeState>) => void; // 폴링 델타를 캔버스 노드에 반영(글로우)
  clearGlow: () => void; // 글로우/뱃지 청소(실행 시작 직전 + 서랍 닫을 때)
};

// 입력 칸 하나의 타입별 컨트롤(§8-1): 예/아니오=Switch · 여러 줄·JSON=Textarea · 그 외=Input(숫자는 number).
// ⚠ 모듈 스코프 컴포넌트로 둔다(Playground '안'에 정의하면 매 렌더 새 함수가 돼 remount→입력 중 포커스가 튕긴다).
function FieldControl({
  field,
  value,
  onChange,
}: {
  field: InputField;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  switch (field.type) {
    case "boolean":
      return <Switch checked={Boolean(value)} onCheckedChange={onChange} />;
    case "paragraph":
    case "json":
      return (
        <Textarea
          value={String(value ?? "")}
          placeholder={field.type === "json" ? '{ "키": "값" }' : undefined}
          onChange={(e) => onChange(e.target.value)}
        />
      );
    default:
      return (
        <Input
          type={field.type === "number" ? "number" : "text"}
          value={value == null ? "" : String(value)}
          onChange={(e) => onChange(e.target.value)}
        />
      );
  }
}

export default function Playground({ pipelineId, isDirty, applyGlow, clearGlow }: PlaygroundProps) {
  // 서랍은 <ReactFlowProvider> 안이라 useReactFlow로 노드를 직접 읽는다(입력 폼·라벨용).
  const { getNodes } = useReactFlow<AppNode>();
  const [open, setOpen] = useState(false);
  const [runId, setRunId] = useState<number | null>(null);
  const [inputs, setInputs] = useState<Record<string, unknown>>({}); // 폼 원문(전송 전 coerce)
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [starting, setStarting] = useState(false);

  // 폴링: 받은 '변한 노드만'(델타)을 applyGlow로 캔버스에 반영. applyGlow는 EditorPage의 useCallback이라 stable.
  const run = useRunPolling(runId, applyGlow);
  // ⚠ run은 직전 실행 값이 잠시 남을 수 있으니, '지금 runId의 결과'인지 run_id로 확인하고 쓴다.
  const current = run?.run_id === runId ? run : null;
  const running = runId !== null && !(current && (current.status === "done" || current.status === "error"));

  // 입력 폼·라벨은 서랍이 '열렸을 때만' 쓰이므로, 닫혀 있으면 노드 순회를 건너뛴다
  // (편집 중에도 이 컴포넌트가 매 렌더 다시 그려지므로 — 닫힌 동안 헛일을 막는다).
  const schema: InputField[] = open ? getNodes().find(isInputNode)?.data.inputSchema ?? [] : [];
  // RunView가 노드 id 대신 사람이 읽을 라벨을 보여주게 매핑(Input="입력"/Agent=label/Output="결과").
  const nodeLabels = open
    ? Object.fromEntries(
        getNodes().map((n) => [n.id, isInputNode(n) ? "입력" : isAgentNode(n) ? n.data.label || "에이전트" : "결과"]),
      )
    : {};

  const setInput = (id: string, value: unknown) =>
    setInputs((prev) => ({ ...prev, [id]: value }));

  // 서랍 열 때 샘플값으로 미리 채운다(편집 UI는 보류 — 사용자 확정).
  // ⚠ 실행 중엔 닫기 금지(피드백 #1) — 실수로 닫아 실행을 놓치지 않게(취소하거나 끝나면 닫힌다).
  //    닫을 땐 글로우/뱃지를 청소(피드백 #3,#4) → 캔버스가 다시 '편집 모드'(뱃지 없음)로 돌아간다.
  const handleOpenChange = (next: boolean) => {
    if (!next && running) return; // 실행 중 닫기 차단
    if (next) {
      const node = getNodes().find(isInputNode);
      setInputs({ ...(node?.data.sampleInputs ?? {}) });
      setErrors({});
    } else {
      clearGlow();
    }
    setOpen(next);
  };

  async function handleRun() {
    if (pipelineId === null) {
      toast.error("먼저 파이프라인을 저장하세요.");
      return;
    }
    if (isDirty()) {
      toast.error("저장하지 않은 변경사항이 있습니다. 먼저 저장하세요.");
      return;
    }
    // 전송 전 타입 변환 — 깨진 number/json은 폼에 빨간 안내 후 전송 막기(§9-①).
    const { values, errors: coerceErrors } = coerceInputs(schema, inputs);
    setErrors(coerceErrors);
    if (Object.keys(coerceErrors).length > 0) return;

    clearGlow(); // 이전 실행의 글로우 잔상 청소(결정 D).
    setStarting(true);
    try {
      const { run_id } = await api.startRun({ pipeline_id: pipelineId, inputs: values });
      setRunId(run_id); // runId 변경 → useRunPolling이 폴링 시작
    } catch (err) {
      toast.error(toMessage(err)); // 422 detail 등을 그대로(§5-1)
    } finally {
      setStarting(false);
    }
  }

  async function handleCancel() {
    if (runId === null) return;
    try {
      await api.cancelRun(runId);
      // ⚠ 취소는 즉시 상태를 안 바꾼다 — 폴링이 status==="error"(사유 "실행이 취소되었습니다.")로 마감(§9-5).
      toast.message("취소를 요청했습니다…");
    } catch (err) {
      toast.error(toMessage(err));
    }
  }

  return (
    <Sheet open={open} onOpenChange={handleOpenChange} modal={false}>
      <SheetTrigger asChild>
        <Button variant="secondary" size="sm">
          <PlayIcon /> 플레이그라운드
        </Button>
      </SheetTrigger>

      {/* 비모달: 오버레이 끔(캔버스 안 흐려짐) + 바깥 클릭으로 안 닫힘 + 실행 중엔 X 숨김. */}
      <SheetContent
        showOverlay={false}
        showCloseButton={!running}
        onInteractOutside={(e) => e.preventDefault()}
        className="w-full gap-0 sm:max-w-md"
      >
        <SheetHeader>
          <SheetTitle>플레이그라운드</SheetTitle>
          <SheetDescription>입력을 넣고 실행하면 캔버스의 노드가 실시간으로 빛납니다.</SheetDescription>
        </SheetHeader>

        {/* 본문(스크롤): 입력 폼 + 결과. */}
        <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-4">
          <section className="flex flex-col gap-3">
            {schema.length === 0 && (
              <p className="text-sm text-steel">입력 칸이 없습니다. 그대로 실행할 수 있습니다.</p>
            )}
            {schema.map((field) => (
              <Field
                key={field.id}
                label={field.required ? `${field.label || "(이름 없음)"} *` : field.label || "(이름 없음)"}
                hint={errors[field.id]}
                error={!!errors[field.id]}
              >
                <FieldControl
                  field={field}
                  value={inputs[field.id]}
                  onChange={(v) => setInput(field.id, v)}
                />
              </Field>
            ))}
          </section>

          <RunView run={current} nodeLabels={nodeLabels} />
        </div>

        <SheetFooter>
          {running ? (
            <Button variant="secondary" onClick={handleCancel}>
              취소
            </Button>
          ) : (
            <Button onClick={handleRun} disabled={starting}>
              <PlayIcon /> 실행하기
            </Button>
          )}
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
}
