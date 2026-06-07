// 에디터 상단 툴바 — 이름/설명 편집 + 저장/실행/뒤로(§7-5).
// ⚠ 저장은 useReactFlow().toObject()가 필요해 반드시 <ReactFlowProvider> 안에서 렌더돼야 한다.
//   (EditorPage가 Provider로 감싸 이 Toolbar를 헤더 자리에 둔다.)
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useReactFlow } from "@xyflow/react";
import { ArrowLeftIcon, SaveIcon } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import * as api from "@/lib/api";
import { stripRuntimeFields, toMessage } from "@/lib/utils";
import type { NodeState, ReactFlowGraph } from "@/lib/types";
import Playground from "./Playground";
import type { AppNode } from "./nodeTypes";

type ToolbarProps = {
  pipelineId: number | null; // null이면 새 파이프라인(/editor/new) → 저장 시 POST(생성)
  initialName: string;
  initialDescription: string;
  markDirty: () => void; // 이름/설명을 고치면 '변경됨' 표시(이탈 경고용)
  clearDirty: () => void; // 저장 성공 시 '변경 없음'으로 — 우리 리다이렉트가 막히지 않게
  isDirty: () => boolean; // Playground가 '저장 안 됨'이면 실행을 막도록(7단계)
  applyGlow: (delta: Record<string, NodeState>) => void; // 폴링 델타를 캔버스에 반영(7단계)
  clearGlow: () => void; // 실행 글로우/뱃지 청소(7단계)
};

export default function Toolbar({
  pipelineId,
  initialName,
  initialDescription,
  markDirty,
  clearDirty,
  isDirty,
  applyGlow,
  clearGlow,
}: ToolbarProps) {
  // 이름/설명은 여기서만 편집·저장하므로 로컬 상태로 둔다(props로 1회 seed — 부모 remount 시 갱신).
  const [name, setName] = useState(initialName);
  const [description, setDescription] = useState(initialDescription);
  const [saving, setSaving] = useState(false); // 전송 중 중복 클릭 방지

  const { toObject } = useReactFlow<AppNode>();
  const navigate = useNavigate();

  async function handleSave() {
    // 1) 현재 그래프를 통째로 꺼내(toObject) 런타임 필드(status/output)를 뺀다(§5-2·§13).
    const graph = stripRuntimeFields(toObject() as ReactFlowGraph);
    const body = {
      name: name.trim() || "제목 없는 파이프라인", // 빈 이름은 목록에서 보기 안 좋으니 기본값
      description: description.trim() || null,
      graph,
    };
    setSaving(true);
    try {
      // 새 파이프라인이면 생성(POST), 기존이면 덮어쓰기(PUT). 응답(saved)은 새 id 이동에만 쓴다.
      const isNew = pipelineId === null;
      const saved = isNew
        ? await api.createPipeline(body)
        : await api.updatePipeline(pipelineId, body);
      clearDirty(); // navigate가 이탈 경고에 막히지 않도록 먼저 정리
      toast.success("저장되었습니다.");
      // 생성 직후엔 새 id로 이동 → loader가 다시 불러와 화면이 '저장된 상태'가 된다.
      if (isNew) navigate(`/editor/${saved.id}`);
    } catch (err) {
      toast.error(toMessage(err)); // 404/422/네트워크 메시지를 그대로 보여준다(§5-1)
    } finally {
      setSaving(false);
    }
  }

  return (
    <header className="flex items-center gap-3 bg-teal-deep px-6 py-2.5">
      {/* 왼쪽: 목록으로 — 변경이 있으면 EditorPage의 이탈 경고가 가로챈다. */}
      <Button asChild variant="secondary" size="sm">
        <Link to="/">
          <ArrowLeftIcon /> 목록
        </Link>
      </Button>

      {/* 가운데: 이름(크게) + 설명(작게) 2줄. 어두운 헤더라 입력칸은 투명·흰 글자로 인라인 편집. */}
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <Input
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            markDirty();
          }}
          placeholder="새 파이프라인"
          aria-label="파이프라인 이름"
          className="h-7 border-transparent bg-transparent px-2 font-heading text-base font-semibold text-white placeholder:text-white/50 hover:bg-white/10 focus-visible:bg-white/10 focus-visible:ring-0"
        />
        <Input
          value={description}
          onChange={(e) => {
            setDescription(e.target.value);
            markDirty();
          }}
          placeholder="설명 (선택)"
          aria-label="파이프라인 설명"
          className="h-6 border-transparent bg-transparent px-2 text-xs text-white/80 placeholder:text-white/40 hover:bg-white/10 focus-visible:bg-white/10 focus-visible:ring-0"
        />
      </div>

      {/* 오른쪽: 플레이그라운드(실행 서랍) + 저장. */}
      <Playground
        pipelineId={pipelineId}
        isDirty={isDirty}
        applyGlow={applyGlow}
        clearGlow={clearGlow}
      />
      <Button size="sm" onClick={handleSave} disabled={saving}>
        <SaveIcon /> 저장
      </Button>
    </header>
  );
}
