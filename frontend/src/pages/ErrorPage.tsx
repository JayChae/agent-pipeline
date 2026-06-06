// 공용 에러 화면. 어떤 화면의 loader가 실패(404·네트워크)하면 react-router가
// 가장 가까운 errorElement인 이 컴포넌트를 대신 렌더한다(§3). try/catch·에러 state가 없어
// 원칙 ②③(상태·useEffect 최소)을 지킨다.
import axios from "axios";
import { useRouteError, isRouteErrorResponse, Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export default function ErrorPage() {
  const err = useRouteError();
  // 두 가지 404를 모두 "찾을 수 없습니다"로 처리한다:
  //  - loader의 axios 호출이 받은 404(없는 파이프라인/실행) → AxiosError
  //  - 매칭되는 라우트가 없는 경로(오타 URL)·loader가 던진 404 Response → react-router ErrorResponse
  const notFound =
    (axios.isAxiosError(err) && err.response?.status === 404) ||
    (isRouteErrorResponse(err) && err.status === 404);

  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-4 px-6 text-center">
      <h1 className="font-heading text-2xl font-semibold text-ink">
        {notFound ? "찾을 수 없습니다" : "문제가 발생했어요"}
      </h1>
      <p className="text-steel">
        {notFound
          ? "요청하신 항목이 없거나 삭제되었습니다."
          : "잠시 후 다시 시도해 주세요."}
      </p>
      <Button asChild>
        <Link to="/">목록으로</Link>
      </Button>
    </div>
  );
}
