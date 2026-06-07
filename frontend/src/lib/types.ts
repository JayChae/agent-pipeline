// 백엔드 계약(schemas.py·models.py)을 그대로 옮긴 TS 타입.
// ⚠ 원칙 ④: 백엔드 필드명을 절대 바꾸지 않는다(이 파일이 프론트·백엔드의 "공통 언어").
import type { Node, Edge, Viewport } from "@xyflow/react";

// ── 그래프(React Flow toObject() 결과) ─────────────────────────
export type NodeType = "input" | "agent" | "output";

// React Flow v12 `toObject()`가 돌려주는 그래프 모양. 저장/불러오기에 쓴다.
export interface ReactFlowGraph {
  nodes: Node[];
  edges: Edge[];
  viewport: Viewport;
}

// 노드별 data 모양(백엔드가 읽는 키 그대로 — §8에서 상세).
// status·output은 "실행 중에만" 폴링으로 채우는 런타임 값(저장 시 제거 — §13).
// ⚠ React Flow v12는 노드 data가 `Record<string, unknown>`을 만족해야 한다(`Node<Data, ...>` 제약).
//   TS `interface`는 이를 자동 만족하지 못하고 `type` 별칭은 만족하므로 셋 다 type으로 둔다(공식 문서 권장).
// Input 노드는 설정이 없다 — 입력은 실행 시 자유 텍스트 한 덩어리로 들어온다(단순화 v3).
export type InputNodeData = {
  status?: NodeStatus;
  output?: unknown;
};
export type AgentNodeData = {
  label: string;
  model: string;
  systemPrompt?: string;
  userPrompt?: string;
  tools?: string[];        // 이 에이전트가 쓸 도구 id 목록(백엔드 TOOL_REGISTRY key)
  status?: NodeStatus;
  output?: unknown;
};
// ⚠ Input과 모양이 같지만(둘 다 런타임 필드뿐) 별도 타입으로 둔다 — 노드 판별(n.type)·
//   PropertyPanel remount key가 node-type 태그에 의존하지 데이터 모양이 아니다. 하나로 합치면 narrowing이 깨진다.
export type OutputNodeData = {
  status?: NodeStatus;
  output?: unknown;
};

// ── Pipeline CRUD ──────────────────────────────────────────────
export interface PipelineSummary {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}
export interface PipelineResponse extends PipelineSummary {
  graph: ReactFlowGraph | null;
}

// ── Run / 폴링 ─────────────────────────────────────────────────
// ⚠ "cancelled" 상태는 없다 — 취소/타임아웃도 "error"로 마감(§9).
export type RunStatus = "running" | "done" | "error";
export type NodeStatus = "running" | "done" | "error"; // 노드 1개의 상태

// done일 때만 채워지는, 이 노드가 호출한 도구 1건(백엔드 schemas.ToolCall 그대로).
export interface ToolCall {
  name: string; // 백엔드 tool id (TOOL_OPTIONS의 id와 일치 → 사람이 읽을 라벨로 매핑)
  args: Record<string, unknown>;
  result?: string | null;
}

export interface NodeState {
  status: NodeStatus;
  label?: string; // 실행 당시의 표시 이름(node_label) — 로그 상세가 UUID 대신 보여준다. 옛 실행엔 없을 수 있음
  output?: unknown; // done일 때만(Agent=텍스트str, Output=집계dict, Input=null)
  tokens?: number;
  cost?: number;
  duration_ms?: number;
  attempts?: number;
  message?: string; // error일 때 실패 사유
  tool_calls?: ToolCall[]; // 이 노드가 호출한 도구들(없으면 키 없음). 실행 화면에 노출
}

// final_result는 status에 따라 의미가 다르다(⚠ 오버로드):
//  - done    → { [agentLabel]: 결과 }  (Output에 '직접 연결된' Agent만)
//  - error   → { partial, failed_node }
//  - running → null
export type RunSuccessResult = Record<string, unknown>;
export interface RunFailureResult {
  partial: Record<string, unknown>;
  failed_node: string | null;
}

export interface RunStatusResponse {
  run_id: number;
  status: RunStatus;
  inputs: Record<string, unknown>; // 이 실행에 넣은 입력({input: "<자유 텍스트>"}) — RunView가 '입력'으로 보여준다
  final_result: RunSuccessResult | RunFailureResult | null; // status로 분기해 읽는다
  error: string | null;
  total_tokens: number;
  total_cost: number;
  nodes: Record<string, NodeState>; // since 이후 바뀐 노드만(없으면 전체)
  cursor: number; // 다음 폴링의 since로 그대로 넘긴다
}

// ── 로그 목록(GET /api/runs) ───────────────────────────────────
export interface RunSummary {
  id: number;
  pipeline_id: number;
  pipeline_name: string; // 서버가 Pipeline join으로 채움(삭제된 파이프라인도 보존)
  status: RunStatus;
  created_at: string; // naive UTC(formatUtc로 표시)
  finished_at: string | null;
  total_tokens: number;
  total_cost: number;
}
