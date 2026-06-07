// 에이전트(Agent) 노드 패널 — 시스템의 핵심. label/model/프롬프트/출력스키마/재시도/집중칸을 편집한다(§8-2).
import { useState } from "react";
import { useReactFlow } from "@xyflow/react";

import type { AgentNodeData } from "@/lib/types";
import { MODEL_OPTIONS, OUTPUT_SCHEMA_PRESETS } from "@/lib/constants";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { isInputNode, isAgentNode, type AppNode } from "../nodeTypes";
import type { AgentFlowNode } from "../nodes/AgentNode";
import { PanelBody, Field } from "./parts";

// fieldId Select의 "전체" 옵션 표식 — 실제 저장은 undefined(백엔드는 fieldId 없으면 전체 입력을 본다).
const FIELD_ALL = "__all__";

// outputSchema 원문 검증. 태그 유니온 대신 '평평한' 결과로 둔다(어느 TS 버전에서도 narrowing 불필요):
//   error===null → 유효(value=파싱된 객체, 빈칸이면 null=순수 텍스트) · error!==null → 무효(사유 문자열).
// ⚠ 백엔드 agent_factory 규칙: 최상위는 객체이고 type이 "object"여야 한다.
type SchemaCheck = { value: object | null; error: string | null };
function validateSchema(text: string): SchemaCheck {
  const trimmed = text.trim();
  if (trimmed === "") return { value: null, error: null };
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return { value: null, error: "올바른 JSON이 아닙니다." };
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    return { value: null, error: "최상위는 객체 { ... } 여야 합니다." };
  }
  if ((parsed as { type?: unknown }).type !== "object") {
    return { value: null, error: '최상위 "type"은 "object"여야 합니다.' };
  }
  return { value: parsed, error: null };
}

export default function AgentPanel({ node, nodes }: { node: AgentFlowNode; nodes: AppNode[] }) {
  const { updateNodeData } = useReactFlow();
  const data = node.data;
  const update = (patch: Partial<AgentNodeData>) => updateNodeData(node.id, patch);

  // 파생값(외부 state ❌ — 그때그때 nodes에서 계산, 원칙 ②):
  //  · 집중칸 Select 옵션 = Input 노드의 입력 칸들  · label 중복/빈값 검사(§11).
  //  ⚠ 가드(isInputNode/isAgentNode)로 좁힌다 — 인라인 `n.type === ...` narrowing은 일부 TS 버전에서 실패(nodeTypes.ts).
  const inputFields = nodes.find(isInputNode)?.data.inputSchema ?? [];
  const labelEmpty = data.label.trim() === "";
  // ⚠ 백엔드(graph.py)는 label을 '있는 그대로'(trim 안 함) 키로 쓰고 중복을 검사한다 → 프론트 경고도 raw로 맞춘다.
  //   (저장 키에 공백이 새지 않게 입력칸 onBlur에서 trim해 둔다.)
  const labelDup =
    !labelEmpty && nodes.some((n) => isAgentNode(n) && n.id !== node.id && n.data.label === data.label);
  // 무효 플래그를 한 번만 계산 → Field hint(빨간 글자)와 컨트롤 aria-invalid(빨간 테두리)가 같은 값을 쓴다.
  const labelError = labelEmpty || labelDup;
  const modelMissing = !data.model;

  // 로컬 '원문' state 둘(outputSchema JSON·retries 숫자) — data엔 파싱·정수 값을 저장하므로 '입력 중' 원문을 들 곳이 필요.
  // PropertyPanel의 key={node.id}로 노드를 바꿔 고르면 패널이 remount → 초기값이 새 노드로 리셋(useEffect 불필요, 원칙 ③).
  const [schemaText, setSchemaText] = useState(() =>
    data.outputSchema ? JSON.stringify(data.outputSchema, null, 2) : "",
  );
  const [retriesText, setRetriesText] = useState(() => String(data.retries ?? 1));
  const schemaCheck = validateSchema(schemaText);
  const schemaInvalid = schemaCheck.error !== null;
  // hint 문구 미리 계산(평평한 결과라 narrowing 불필요 — error가 곧 무효 여부).
  const schemaHint =
    schemaText.trim() === ""
      ? "비우면 순수 텍스트로 출력합니다."
      : (schemaCheck.error ?? "유효한 스키마입니다.");

  // 원문을 검증해 '유효(또는 빈칸=null)'일 때만 data에 쓴다 — 깨진 JSON은 마지막 정상값 유지.
  // onChange·프리셋이 공유하는 단일 통로(중복 제거). 프리셋도 stringify→parse를 거치며 '새 객체'가 되어
  // 모듈 상수(OUTPUT_SCHEMA_PRESETS)를 여러 노드가 같은 참조로 공유하던 오염도 함께 막힌다.
  const commitSchema = (text: string) => {
    setSchemaText(text);
    const { value, error } = validateSchema(text);
    if (!error) update({ outputSchema: value });
  };
  const applyPreset = (schema: object) => commitSchema(JSON.stringify(schema, null, 2));

  return (
    <PanelBody title="에이전트 설정">
      <Field
        label="이름 (label)"
        error={labelError}
        hint={
          labelEmpty
            ? "이름은 비울 수 없습니다."
            : labelDup
              ? "다른 에이전트와 이름이 겹칩니다."
              : "결과를 모을 때 쓰는 고유 키입니다."
        }
      >
        <Input
          value={data.label}
          aria-invalid={labelError}
          onChange={(e) => update({ label: e.target.value })}
          onBlur={(e) => {
            // 칸을 떠날 때 앞뒤 공백 제거 → 저장 키에 공백이 새지 않고, 위 raw 중복검사와도 일치(내부 공백은 보존).
            const trimmed = e.target.value.trim();
            if (trimmed !== data.label) update({ label: trimmed });
          }}
        />
      </Field>

      <Field label="모델" error={modelMissing} hint={modelMissing ? "모델을 선택하세요." : undefined}>
        <Select value={data.model || undefined} onValueChange={(v) => update({ model: v })}>
          <SelectTrigger className="w-full" aria-invalid={modelMissing}>
            <SelectValue placeholder="모델 선택" />
          </SelectTrigger>
          <SelectContent>
            {MODEL_OPTIONS.map((m) => (
              <SelectItem key={m.value} value={m.value}>
                {m.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>

      <Field label="시스템 프롬프트" hint="역할·지시(무엇을 하라).">
        <Textarea
          value={data.systemPrompt ?? ""}
          onChange={(e) => update({ systemPrompt: e.target.value })}
        />
      </Field>

      <Field label="사용자 프롬프트" hint="비우면 기본 트리거 문구를 씁니다.">
        <Textarea
          value={data.userPrompt ?? ""}
          onChange={(e) => update({ userPrompt: e.target.value })}
        />
      </Field>

      <Field label="출력 스키마 (JSON)" error={schemaInvalid} hint={schemaHint}>
        <div className="flex flex-wrap gap-1.5">
          {OUTPUT_SCHEMA_PRESETS.map((p) => (
            <Button key={p.label} variant="outline" size="xs" onClick={() => applyPreset(p.schema)}>
              {p.label}
            </Button>
          ))}
        </div>
        <Textarea
          value={schemaText}
          aria-invalid={schemaInvalid}
          onChange={(e) => commitSchema(e.target.value)}
          className="font-mono text-xs"
          rows={6}
          placeholder='{ "type": "object", "properties": { ... } }'
        />
      </Field>

      <Field label="재시도 횟수" hint="출력 검증 실패 시 다시 시도할 횟수(기본 1).">
        <Input
          type="number"
          min={0}
          step={1}
          value={retriesText}
          onChange={(e) => {
            // 로컬 원문으로 둬 '잠시 비움'을 허용(컨트롤드 값이 0으로 튀지 않음). 비어있지 않을 때만 정수로 저장.
            setRetriesText(e.target.value);
            if (e.target.value !== "")
              update({ retries: Math.max(0, Math.trunc(Number(e.target.value))) });
          }}
        />
      </Field>

      <Field label="집중할 입력 칸" hint="특정 입력 칸 하나에만 집중시킬 때 선택(기본: 전체).">
        <Select
          value={data.fieldId ?? FIELD_ALL}
          onValueChange={(v) => update({ fieldId: v === FIELD_ALL ? undefined : v })}
        >
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={FIELD_ALL}>전체</SelectItem>
            {inputFields.map((f) => (
              <SelectItem key={f.id} value={f.id}>
                {f.label || "(이름 없는 칸)"}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
    </PanelBody>
  );
}
