// 화면 곳곳에서 쓰는 고정 선택지·기본값 모음.
import type { XYPosition } from "@xyflow/react";
import { LogInIcon, BotIcon, LogOutIcon, type LucideIcon } from "lucide-react";

import type {
  NodeStatus,
  NodeType,
  InputNodeData,
  AgentNodeData,
  OutputNodeData,
} from "@/lib/types";
import type { AppNode } from "@/editor/nodeTypes";
import { newId } from "@/lib/utils";

// 실행 상태(running/done/error) → 뱃지 라벨·색(@theme의 status 토큰). 한 곳에 둬서
// 캔버스 노드 뱃지(NodeShell)와 실행 결과(RunView)가 같은 라벨·색을 공유한다(§9·§12).
export const RUN_STATUS_META: Record<NodeStatus, { label: string; className: string }> = {
  running: { label: "실행 중", className: "bg-status-running text-white animate-pulse" },
  done: { label: "완료", className: "bg-status-done text-teal-deep" }, // 밝은 초록 → 글자는 어둡게
  error: { label: "오류", className: "bg-status-error text-white" },
};

// 에이전트 모델 선택지(AgentPanel Select용 — §5-4).
// ⚠ agent_factory 규칙: bare "openai:"는 거부 → "openai-chat:"/"anthropic:"만.
export const MODEL_OPTIONS: { value: string; label: string }[] = [
  { value: "anthropic:claude-sonnet-4-6", label: "Claude Sonnet 4.6 (기본·균형)" },
  { value: "anthropic:claude-opus-4-8", label: "Claude Opus 4.8 (고성능)" },
  { value: "anthropic:claude-haiku-4-5", label: "Claude Haiku 4.5 (빠름·저렴)" },
  { value: "openai-chat:gpt-4o", label: "OpenAI GPT-4o" },
];

// 에이전트가 켤 수 있는 도구 선택지 (AgentPanel 토글용).
// ⚠ 여기 id는 백엔드 tools.py TOOL_REGISTRY의 key와 정확히 일치해야 한다
//   (MODEL_OPTIONS처럼 프런트가 든 양면 계약 — 한쪽만 바꾸면 도구가 조용히 안 붙는다).
export const TOOL_OPTIONS: { id: string; label: string; description: string }[] = [
  { id: "download_file", label: "파일 다운로드", description: "파일을 내려받습니다 (데모)." },
  { id: "register_followup", label: "재질문 등록", description: "추가로 물어볼 질문을 등록합니다 (데모)." },
];

// 캔버스 드래그&드롭이 노드 타입을 실어 나르는 dataTransfer MIME 키 — Palette(setData)·Canvas(getData)가 공유.
// ⚠ 한 곳에만 두는 이유: 양쪽이 그냥 문자열이라 한쪽 오타는 타입 오류 없이 모든 드롭을 조용히 깨뜨린다.
export const RF_DRAG_MIME = "application/reactflow";

// 실행 입력의 약속된 키 — Playground가 {[RUNTIME_INPUT_KEY]: 텍스트}로 보내고 백엔드가 읽는다(단순화 v3).
// ⚠ 백엔드 graph.py RUNTIME_INPUT_KEY와 값이 일치해야 한다 — 한쪽만 바꾸면 빈 입력으로 조용히 실행된다.
export const RUNTIME_INPUT_KEY = "input";

// 노드 타입별 메타데이터 한 곳 — 라벨·아이콘·단일제한(파이프당 1개).
// 팔레트·커스텀 노드(Input/Agent/Output)·기본 data가 모두 여기서 읽어, 이름/아이콘/제한을 한 군데서 바꾼다.
//   single=true: Input·Output처럼 파이프당 1개만 허용(팔레트 비활성 + 드롭 가드가 함께 참조 — §11).
export const NODE_META: Record<
  NodeType,
  { label: string; icon: LucideIcon; single: boolean }
> = {
  input: { label: "입력", icon: LogInIcon, single: true },
  agent: { label: "에이전트", icon: BotIcon, single: false },
  output: { label: "결과", icon: LogOutIcon, single: true },
};

// 팔레트에서 새 노드를 떨굴 때 채워 넣는 기본 data(4단계에서 사용).
// ⚠ 호출할 때마다 '새' 객체를 반환하는 함수로 둔다 — 고정 객체를 공유하면 한 노드의 변경이 다른 노드로 샌다.
//   반환 타입(`: InputNodeData`)을 명시해 각 기본값이 타입과 맞는지 컴파일 시 검증한다(satisfies 대체).
export const NODE_DEFAULTS = {
  input: (): InputNodeData => ({}),
  agent: (): AgentNodeData => ({
    label: NODE_META.agent.label,
    model: "anthropic:claude-sonnet-4-6",
    systemPrompt: "",
    userPrompt: "",
    tools: [],
  }),
  output: (): OutputNodeData => ({}),
};

// 새 노드 1개를 만든다 — id·type·position·기본 data를 한데 묶는 유일한 통로(팔레트 드롭 + seed가 공유).
// id 생성은 newId()(lib/utils) 한 곳에서만 — randomUUID + 평문 HTTP 폴백 로직을 공유(중복 제거).
// switch로 type을 좁혀(discriminated union) data가 각 노드 타입과 정확히 맞물리게 한다.
//   default: NodeType 밖의 값(미래 타입 누락·드래그 소스 위조)엔 undefined 노드 대신 명확히 throw.
export function createNode(type: NodeType, position: XYPosition): AppNode {
  const id = newId();
  switch (type) {
    case "input":
      return { id, type, position, data: NODE_DEFAULTS.input() };
    case "agent":
      return { id, type, position, data: NODE_DEFAULTS.agent() };
    case "output":
      return { id, type, position, data: NODE_DEFAULTS.output() };
    default:
      throw new Error(`createNode: 알 수 없는 노드 타입 "${String(type)}"`);
  }
}
