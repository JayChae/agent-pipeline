import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"
import axios from "axios"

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
