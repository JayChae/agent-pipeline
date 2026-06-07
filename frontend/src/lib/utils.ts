import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"
import axios from "axios"
import type { ReactFlowGraph } from "@/lib/types"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

// 고유 id 한 개를 만든다 — createNode가 새 노드의 id를 만들 때 쓴다.
// randomUUID는 보안 컨텍스트(HTTPS·localhost)에서만 존재 → 평문 HTTP 대비 시각+난수 폴백.
export const newId = () =>
  crypto.randomUUID?.() ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`

// 백엔드 시각은 보통 타임존 없는 UTC(예 "2026-06-06T00:00:00") → 그대로 new Date()에 넣으면
// 로컬 시각으로 오해한다. 오프셋/Z가 없을 때만 "Z"를 붙여 UTC로 해석한다(formatUtc·formatDuration 공용).
const toUtc = (s: string) => (/[zZ]$|[+-]\d\d:?\d\d$/.test(s) ? s : s + "Z")

// UTC 시각을 한국 로캘로 표시(§5-1). null·빈값·파싱 불가 값은 "—"(로그 화면의 finished_at은 null일 수 있다 — types.ts).
export function formatUtc(s: string | null | undefined): string {
  if (!s) return "—"
  const d = new Date(toUtc(s))
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString("ko-KR")
}

// 소요시간 — 끝-시작(둘 다 naive UTC). 끝이 없거나(실행 중·미종료) 음수(클럭 스큐)·파싱 불가면 "—".
export function formatDuration(start: string | null | undefined, end: string | null | undefined): string {
  if (!start || !end) return "—"
  const ms = new Date(toUtc(end)).getTime() - new Date(toUtc(start)).getTime()
  if (Number.isNaN(ms) || ms < 0) return "—"
  const sec = Math.round(ms / 1000)
  return sec < 60 ? `${sec}초` : `${Math.floor(sec / 60)}분 ${sec % 60}초`
}

// v3에서 제거된 옛 설계 필드 — 옛 파이프라인을 다시 저장할 때 함께 지워, 죽은 키가 JSON에 남지 않게 한다.
const LEGACY_DATA_KEYS = ["inputSchema", "sampleInputs", "outputSchema", "fieldId", "retries"] as const

// 저장 직전 그래프 청소(§5-2·§13): 영속 그래프엔 '설계'만 남긴다(순수 함수, 원본 불변).
//  - data.status/output : 실행 중에만 폴링(7단계)이 채우는 런타임 값.
//  - data의 LEGACY_DATA_KEYS : v3 이전 그래프에만 남아 있는 죽은 필드(백엔드가 무시 — 청소).
//  - 노드 레벨 selected/dragging : 캔버스의 일시적 UI 상태(다시 열 때 '유령 선택' 방지).
//  - 엣지 animated : 실행 중에만 켜는 '데이터 흐름' 애니메이션(런타임 시각값 — 7단계).
export function stripRuntimeFields(graph: ReactFlowGraph): ReactFlowGraph {
  return {
    ...graph,
    nodes: graph.nodes.map((node) => {
      const data = { ...node.data }
      delete data.status
      delete data.output
      for (const key of LEGACY_DATA_KEYS) delete data[key]
      const cleaned = { ...node, data }
      delete cleaned.selected
      delete cleaned.dragging
      return cleaned
    }),
    edges: graph.edges.map((edge) => {
      const cleaned = { ...edge }
      delete cleaned.animated
      return cleaned
    }),
  }
}

// FastAPI 에러 detail은 두 가지 모양이다(§5-1):
//   - 우리 핸들러(404/422): { detail: "문자열" }
//   - 바디 검증 실패(422):  { detail: [{ loc, msg, type }, ...] }
// 둘 다 사람이 읽을 한 줄로 바꿔 토스트에 그대로 띄운다.
export function toMessage(
  err: unknown,
  fallback = "문제가 발생했습니다. 잠시 후 다시 시도해 주세요.",
): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail
    if (typeof detail === "string") return detail
    if (Array.isArray(detail)) {
      const msg = detail.map((d) => d?.msg).filter(Boolean).join(", ")
      if (msg) return msg
    }
  }
  return fallback
}

