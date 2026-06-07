// 앱의 라우트 지도. "어떤 경로 → 어떤 화면 + 어떤 데이터 함수"만 가리킨다(로직은 lib/routeData.ts).
// 4개 화면 모두 데이터는 loader로 선행 로딩(useEffect 0 — 원칙 ③).
// 루트는 path 없는 레이아웃 라우트로 errorElement만 둔다 → 자식 loader가 throw하면
// 가장 가까운 이 errorElement(공용 ErrorPage)가 대신 렌더된다(§3·§6).
import { createBrowserRouter } from "react-router-dom";

import ErrorPage from "@/pages/ErrorPage";
import PipelinesPage from "@/pages/PipelinesPage";
import EditorPage from "@/pages/EditorPage";
import LogsPage from "@/pages/LogsPage";
import RunDetailPage from "@/pages/RunDetailPage";
import {
  pipelinesLoader,
  pipelineLoader,
  runsLoader,
  runLoader,
  deletePipelineAction,
} from "@/lib/routeData";

export const router = createBrowserRouter([
  {
    errorElement: <ErrorPage />,
    children: [
      {
        path: "/",
        element: <PipelinesPage />,
        loader: pipelinesLoader,
        action: deletePipelineAction, // 카드 삭제(§10-1)
      },
      {
        path: "/editor/new",
        element: <EditorPage />, // 빈 캔버스(loader 없음). 그래프 복원은 6단계에서 :pipelineId에 붙인다.
      },
      {
        path: "/editor/:pipelineId",
        element: <EditorPage />, // 6단계: loader가 가져온 그래프를 EditorPage가 복원한다.
        loader: pipelineLoader,
      },
      {
        path: "/runs",
        element: <LogsPage />,
        loader: runsLoader,
      },
      {
        path: "/runs/:runId",
        element: <RunDetailPage />,
        loader: runLoader,
      },
    ],
  },
]);
