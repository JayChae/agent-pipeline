// 라우트 데이터 함수 모음 — loader(화면 진입 시 데이터 로딩) / action(데이터 변경).
// router.tsx는 "어떤 경로가 어떤 함수를 쓰는지"만 가리키고, 실제 로직은 여기에 둔다.
import type { ActionFunctionArgs, LoaderFunctionArgs } from "react-router-dom";
import { toast } from "sonner";

import * as api from "@/lib/api";
import { toMessage } from "@/lib/utils";

// 경로의 :id를 숫자로 바꾼다. 숫자가 아니면(예: /editor/abc) API에 NaN을 보내지 말고 404로
// 마감해 ErrorPage가 "찾을 수 없습니다"를 띄우게 한다. id를 받는 모든 라우트가 공유하는 가드.
const numericParam = (raw: string | undefined): number => {
  const id = Number(raw);
  if (Number.isNaN(id)) throw new Response(null, { status: 404 });
  return id;
};

// ── loaders ────────────────────────────────────────────────────
export const pipelinesLoader = () => api.listPipelines();

export const pipelineLoader = ({ params }: LoaderFunctionArgs) =>
  api.getPipeline(numericParam(params.pipelineId));

// ?pipeline_id=<숫자>가 있으면 그 파이프라인 실행만, 없거나 숫자가 아니면 전체(딥링크 전용 — 현재 UI엔 진입 링크 없음).
// ⚠ 빈 문자열("")은 Number("")===0이라 listRuns(0)로 새기 쉽다 → pid가 falsy(없음/빈값)면 NaN으로 두고 전체 폴백.
// (경로 :id가 아니라 '쿼리'라 잘못돼도 404 대신 관대하게 폴백 — numericParam 안 씀.)
export const runsLoader = ({ request }: LoaderFunctionArgs) => {
  const pid = new URL(request.url).searchParams.get("pipeline_id");
  const n = pid ? Number(pid) : NaN;
  return api.listRuns(Number.isNaN(n) ? undefined : n);
};

export const runLoader = ({ params }: LoaderFunctionArgs) =>
  api.getRun(numericParam(params.runId));

// ── actions ────────────────────────────────────────────────────
// 파이프라인 삭제. PipelinesPage의 fetcher.submit({id}, {action:"/"})가 이 action을 호출한다.
// redirect 없이 null 반환 → react-router가 "/"의 loader를 자동 재검증해 목록이 갱신된다.
export async function deletePipelineAction({ request }: ActionFunctionArgs) {
  const form = await request.formData();
  const id = Number(form.get("id"));
  try {
    await api.deletePipeline(id);
    toast.success("삭제되었습니다.");
  } catch (err) {
    toast.error(toMessage(err)); // 422/네트워크 메시지를 그대로 보여준다(§5-1)
  }
  return null;
}
