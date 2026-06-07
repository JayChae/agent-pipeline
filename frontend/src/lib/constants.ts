// 화면 곳곳에서 쓰는 고정 선택지·기본값 모음.
import type { XYPosition } from "@xyflow/react";
import { LogInIcon, BotIcon, LogOutIcon, type LucideIcon } from "lucide-react";

import type {
  InputType,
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

// 입력 칸 타입(InputPanel Select용 — graph.py ALLOWED_INPUT_TYPES와 1:1).
export const INPUT_TYPES: { value: InputType; label: string }[] = [
  { value: "text", label: "한 줄 텍스트" },
  { value: "paragraph", label: "여러 줄 텍스트" },
  { value: "number", label: "숫자" },
  { value: "boolean", label: "예/아니오" },
  { value: "json", label: "JSON(자유 형식)" },
];

// AgentPanel의 outputSchema "프리셋 버튼"(D4) — 자주 쓰는 출력 스키마를 한 번에 채워준다.
// 비개발자가 JSON을 손으로 쓰는 부담을 덜기 위함. 3종은 Architecture §4의 1차 use case 예시 그대로.
// ⚠ 백엔드 agent_factory 규칙: outputSchema 최상위 type은 반드시 "object".
export const OUTPUT_SCHEMA_PRESETS: { label: string; schema: object }[] = [
  {
    label: "재질문 생성",
    schema: {
      type: "object",
      properties: {
        missing_info: { type: "string" },
        followup_questions: { type: "array", items: { type: "string" } },
      },
      required: ["missing_info", "followup_questions"],
    },
  },
  {
    label: "정보 추출",
    schema: {
      type: "object",
      properties: {
        fields: { type: "object", additionalProperties: { type: "string" } },
      },
      required: ["fields"],
    },
  },
  {
    label: "충분성 검토",
    schema: {
      type: "object",
      properties: {
        is_sufficient: { type: "boolean" },
        notes: { type: "string" },
      },
      required: ["is_sufficient", "notes"],
    },
  },
];

// 캔버스 드래그&드롭이 노드 타입을 실어 나르는 dataTransfer MIME 키 — Palette(setData)·Canvas(getData)가 공유.
// ⚠ 한 곳에만 두는 이유: 양쪽이 그냥 문자열이라 한쪽 오타는 타입 오류 없이 모든 드롭을 조용히 깨뜨린다.
export const RF_DRAG_MIME = "application/reactflow";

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
// ⚠ 호출할 때마다 '새' 객체를 반환하는 함수로 둔다 — 고정 객체로 두면 inputSchema·sampleInputs 같은
//   중첩 배열/객체가 여러 노드에서 같은 인스턴스를 공유해, 한 곳을 제자리 변경하면 전부 오염된다.
//   반환 타입(`: InputNodeData`)을 명시해 각 기본값이 타입과 맞는지 컴파일 시 검증한다(satisfies 대체).
export const NODE_DEFAULTS = {
  input: (): InputNodeData => ({ inputSchema: [], sampleInputs: {} }),
  agent: (): AgentNodeData => ({
    label: NODE_META.agent.label,
    model: "anthropic:claude-sonnet-4-6",
    systemPrompt: "",
    userPrompt: "",
    retries: 1,
  }),
  output: (): OutputNodeData => ({}),
};

// 새 노드 1개를 만든다 — id·type·position·기본 data를 한데 묶는 유일한 통로(팔레트 드롭 + seed가 공유).
// id 생성은 newId()(lib/utils) 한 곳에서만 — randomUUID + 평문 HTTP 폴백 로직을 InputField 생성과 공유(중복 제거).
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
