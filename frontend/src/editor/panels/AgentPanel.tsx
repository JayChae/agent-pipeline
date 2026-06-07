// 에이전트(Agent) 노드 패널 — 시스템의 핵심. label/model/프롬프트만 편집한다(단순화 v3).
// 출력은 항상 텍스트 — 출력 스키마·재시도·집중칸(fieldId)은 제거됨(Simplification-Proposal.md).
import { useReactFlow } from "@xyflow/react";

import type { AgentNodeData } from "@/lib/types";
import { MODEL_OPTIONS, TOOL_OPTIONS } from "@/lib/constants";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { isAgentNode, type AppNode } from "../nodeTypes";
import type { AgentFlowNode } from "../nodes/AgentNode";
import { PanelBody, Field } from "./parts";

export default function AgentPanel({ node, nodes }: { node: AgentFlowNode; nodes: AppNode[] }) {
  const { updateNodeData } = useReactFlow();
  const data = node.data;
  const update = (patch: Partial<AgentNodeData>) => updateNodeData(node.id, patch);

  // 파생값(외부 state ❌ — 그때그때 nodes에서 계산, 원칙 ②): label 중복/빈값 검사(§11).
  //  ⚠ 가드(isAgentNode)로 좁힌다 — 인라인 `n.type === ...` narrowing은 일부 TS 버전에서 실패(nodeTypes.ts).
  const labelEmpty = data.label.trim() === "";
  // ⚠ 백엔드(graph.py)는 label을 '있는 그대로'(trim 안 함) 키로 쓰고 중복을 검사한다 → 프론트 경고도 raw로 맞춘다.
  const labelDup =
    !labelEmpty && nodes.some((n) => isAgentNode(n) && n.id !== node.id && n.data.label === data.label);
  // 무효 플래그를 한 번만 계산 → Field hint(빨간 글자)와 컨트롤 aria-invalid(빨간 테두리)가 같은 값을 쓴다.
  const labelError = labelEmpty || labelDup;
  const modelMissing = !data.model;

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

      <Field label="시스템 프롬프트" hint="역할·지시(무엇을 하라). 출력 형식도 여기서 말로 알려주세요.">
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

      <Field label="도구 (tools)" hint="에이전트가 사용할 도구를 켜세요.">
        <div className="flex flex-col gap-2">
          {TOOL_OPTIONS.map((tool) => {
            const enabled = (data.tools ?? []).includes(tool.id);
            const toggle = (on: boolean) => {
              const cur = data.tools ?? [];
              update({ tools: on ? [...cur, tool.id] : cur.filter((t) => t !== tool.id) });
            };
            return (
              <label key={tool.id} className="flex items-center justify-between gap-3">
                <span className="flex flex-col">
                  <span className="text-sm text-ink">{tool.label}</span>
                  <span className="text-xs text-steel">{tool.description}</span>
                </span>
                <Switch checked={enabled} onCheckedChange={toggle} />
              </label>
            );
          })}
        </div>
      </Field>
    </PanelBody>
  );
}
