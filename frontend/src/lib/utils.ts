import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"
import axios from "axios"
import type { InputField, ReactFlowGraph } from "@/lib/types"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

// 고유 id 한 개를 만든다 — InputPanel이 입력 칸(InputField)을 추가할 때 쓴다.
// ⚠ 백엔드는 이 id를 inputs의 '키'로 쓰므로 한 번 만들면 불변·고유해야 한다(label을 바꿔도 id는 유지).
// randomUUID는 보안 컨텍스트(HTTPS·localhost)에서만 존재 → 평문 HTTP 대비 시각+난수 폴백(createNode와 동일 전략).
export const newId = () =>
  crypto.randomUUID?.() ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`

// 백엔드 시각은 보통 타임존 없는 UTC(예 "2026-06-06T00:00:00")라 그대로 new Date()에 넣으면
// 로컬 시각으로 오해한다 → 오프셋/Z가 없을 때만 "Z"를 붙여 UTC로 해석한 뒤 한국 로캘로 표시(§5-1).
// null·빈값·파싱 불가 값은 "—"로 보여준다(로그 화면의 finished_at은 null일 수 있다 — types.ts).
export function formatUtc(s: string | null | undefined): string {
  if (!s) return "—"
  const hasZone = /[zZ]$|[+-]\d\d:?\d\d$/.test(s) // 이미 Z나 +09:00 같은 오프셋이 있는가
  const d = new Date(hasZone ? s : s + "Z")
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString("ko-KR")
}

// 저장 직전 그래프 청소(§5-2·§13): 영속 그래프엔 '설계'만 남긴다(순수 함수, 원본 불변).
//  - data.status/output : 실행 중에만 폴링(7단계)이 채우는 런타임 값.
//  - 노드 레벨 selected/dragging : 캔버스의 일시적 UI 상태(다시 열 때 '유령 선택' 방지).
//  - 엣지 animated : 실행 중에만 켜는 '데이터 흐름' 애니메이션(런타임 시각값 — 7단계).
export function stripRuntimeFields(graph: ReactFlowGraph): ReactFlowGraph {
  return {
    ...graph,
    nodes: graph.nodes.map((node) => {
      const data = { ...node.data }
      delete data.status
      delete data.output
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

// 실행 입력값을 백엔드가 받는 타입으로 변환한다(§9-①).
// ⚠ HTML 입력칸은 전부 문자열이라 그대로 보내면 백엔드 jsonschema 검증이 422로 막는다
//   (예: number 칸의 "5"는 {"type":"number"}를 통과 못 함). 그래서 start 직전 타입을 맞춘다.
// 반환은 평평한 { values, errors }(§13: 태그 유니온 대신) — 호출부는 errors가 비었을 때만 전송한다.
//   - number  → Number()(비면 생략, 숫자 아니면 errors)
//   - boolean → Switch의 불리언 그대로
//   - json    → JSON.parse()(비면 생략, 깨졌으면 errors)
//   - text/paragraph → 문자열 그대로
// (required 미입력 등 그래프 수준 검증은 8단계 + 백엔드 422가 맡는다 — 여기선 타입 변환/파싱만.)
export function coerceInputs(
  schema: InputField[],
  raw: Record<string, unknown>,
): { values: Record<string, unknown>; errors: Record<string, string> } {
  const values: Record<string, unknown> = {}
  const errors: Record<string, string> = {}
  for (const field of schema) {
    const v = raw[field.id]
    switch (field.type) {
      case "number": {
        const text = v == null ? "" : String(v).trim()
        if (text === "") break // 비어 있으면 생략(필수면 백엔드가 잡는다)
        const n = Number(text)
        if (Number.isNaN(n)) errors[field.id] = "숫자를 입력하세요."
        else values[field.id] = n
        break
      }
      case "boolean":
        values[field.id] = Boolean(v)
        break
      case "json": {
        const text = typeof v === "string" ? v.trim() : ""
        if (text === "") break // 비어 있으면 생략
        try {
          values[field.id] = JSON.parse(text)
        } catch {
          errors[field.id] = "올바른 JSON이 아닙니다."
        }
        break
      }
      default: // text, paragraph
        values[field.id] = typeof v === "string" ? v : ""
    }
  }
  return { values, errors }
}
