// 입력(Input) 노드 패널 — 질문지(inputSchema) 빌더. 칸을 추가/수정/삭제한다(§8-1).
// sampleInputs(샘플값)는 7단계 실행 폼과 함께 만든다(이번 단계 범위 밖 — 사용자 확정).
import { useReactFlow } from "@xyflow/react";
import { Trash2Icon, PlusIcon } from "lucide-react";

import type { InputField, InputType } from "@/lib/types";
import { INPUT_TYPES } from "@/lib/constants";
import { newId } from "@/lib/utils";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { isAgentNode, type AppNode } from "../nodeTypes";
import type { InputFlowNode } from "../nodes/InputNode";
import { PanelBody } from "./parts";

export default function InputPanel({ node, nodes }: { node: InputFlowNode; nodes: AppNode[] }) {
  // 패널은 <ReactFlowProvider> 안이라 useReactFlow를 직접 쓴다 → updateNodeData가 EditorPage 상태로 전파(§13).
  const { updateNodeData } = useReactFlow();
  const schema = node.data.inputSchema;

  // inputSchema를 통째로 불변 교체(node.data 직접 변경 ❌ — §0).
  const setSchema = (next: InputField[]) => updateNodeData(node.id, { inputSchema: next });

  // ⚠ id는 생성 시 1회만 부여하고 이후 불변(label을 바꿔도 유지) — 백엔드가 id를 inputs의 키로 쓴다(§8-1).
  const addField = () =>
    setSchema([...schema, { id: newId(), label: "", type: "text", required: false }]);
  const patchField = (id: string, patch: Partial<InputField>) =>
    setSchema(schema.map((f) => (f.id === id ? { ...f, ...patch } : f)));
  const removeField = (id: string) => {
    setSchema(schema.filter((f) => f.id !== id));
    // 이 칸을 '집중 칸'(fieldId)으로 가리키던 에이전트는 고아 참조가 된다 → '전체'(undefined)로 되돌린다.
    // 안 하면 실행 시 백엔드가 그 필드를 못 찾아 에이전트가 '빈 입력'으로 돌아간다(agent_factory: 빈 리스트 필터).
    nodes.forEach((n) => {
      if (isAgentNode(n) && n.data.fieldId === id) updateNodeData(n.id, { fieldId: undefined });
    });
  };

  return (
    <PanelBody title="입력 양식">
      {schema.length === 0 && (
        <p className="text-xs text-steel">아직 입력 칸이 없습니다. 아래에서 추가하세요.</p>
      )}

      <div className="flex flex-col gap-3">
        {schema.map((f) => (
          <div key={f.id} className="flex flex-col gap-2 rounded-lg border border-hairline p-3">
            <div className="flex items-center gap-2">
              <Input
                value={f.label}
                placeholder="라벨"
                onChange={(e) => patchField(f.id, { label: e.target.value })}
              />
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="이 칸 삭제"
                onClick={() => removeField(f.id)}
              >
                <Trash2Icon />
              </Button>
            </div>

            <div className="flex items-center gap-2">
              <Select
                value={f.type}
                onValueChange={(v) => patchField(f.id, { type: v as InputType })}
              >
                <SelectTrigger size="sm" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {INPUT_TYPES.map((t) => (
                    <SelectItem key={t.value} value={t.value}>
                      {t.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <Label className="shrink-0 text-xs text-steel">
                필수
                <Switch
                  size="sm"
                  checked={f.required}
                  onCheckedChange={(c) => patchField(f.id, { required: c })}
                />
              </Label>
            </div>
          </div>
        ))}
      </div>

      <Button variant="outline" size="sm" onClick={addField}>
        <PlusIcon /> 칸 추가
      </Button>
    </PanelBody>
  );
}
