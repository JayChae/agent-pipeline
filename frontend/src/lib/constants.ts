// 화면 곳곳에서 쓰는 고정 선택지·기본값 모음.
import type {
  InputType,
  InputNodeData,
  AgentNodeData,
  OutputNodeData,
} from "@/lib/types";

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

// 팔레트에서 새 노드를 떨굴 때 채워 넣는 기본 data(4단계에서 사용).
// `satisfies`로 각 기본값이 타입과 맞는지 지금 검증해 둔다.
export const NODE_DEFAULTS = {
  input: { inputSchema: [], sampleInputs: {} } satisfies InputNodeData,
  agent: {
    label: "에이전트",
    model: "anthropic:claude-sonnet-4-6",
    systemPrompt: "",
    userPrompt: "",
    retries: 1,
  } satisfies AgentNodeData,
  output: {} satisfies OutputNodeData,
};
