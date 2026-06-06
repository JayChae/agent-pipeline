// 프로젝트의 '유일한' 네트워크 계층. 모든 백엔드 호출은 여기를 거친다.
// 화면(loader/action)은 아래 함수만 부르고, axios를 직접 쓰지 않는다.
import axios from "axios";
import type {
  PipelineSummary,
  PipelineResponse,
  ReactFlowGraph,
  RunStatusResponse,
  RunSummary,
} from "@/lib/types";

// baseURL: 개발 기본은 백엔드(localhost:8000). 배포 시 .env의 VITE_API_BASE_URL로 덮어쓴다.
// (백엔드 CORS가 localhost:5173을 허용 중이라 별도 설정 없이 바로 통신된다 — 설계서 §5-1)
// ⚠ `||`를 쓴다(`??` 아님): VITE_API_BASE_URL=""(빈 문자열)도 기본값으로 떨어지도록.
export const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000",
});

// 응답에서 .data만 꺼내 쓰도록 인터셉터로 한 번에 언래핑.
http.interceptors.response.use((res) => res.data);

// ⚠ 인터셉터가 res.data(=실제 본문)를 돌려주지만, axios 타입은 여전히 AxiosResponse라고
//   믿는다. 그 한 줄의 어긋남을 이 `request` 한 곳에서만 흡수(`as unknown as`)한다.
//   그래서 아래 4개 래퍼는 `http.get(...)` 호출이 정상 타입 검사를 받는다(오타가 컴파일 에러로 잡힘).
const request = <T>(p: Promise<unknown>) => p as unknown as Promise<T>;

const get = <T>(url: string, config?: object) => request<T>(http.get(url, config));
const post = <T>(url: string, body?: unknown) => request<T>(http.post(url, body));
const put = <T>(url: string, body?: unknown) => request<T>(http.put(url, body));
const del = <T = void>(url: string, config?: object) =>
  request<T>(http.delete(url, config));

// ── Pipeline CRUD ──────────────────────────────────────────────
export const listPipelines = () => get<PipelineSummary[]>("/api/pipelines");

export const getPipeline = (id: number) =>
  get<PipelineResponse>(`/api/pipelines/${id}`);

export const createPipeline = (body: {
  name: string;
  description?: string | null;
  graph: ReactFlowGraph;
}) => post<PipelineResponse>("/api/pipelines", body);

export const updatePipeline = (
  id: number,
  body: { name?: string; description?: string | null; graph?: ReactFlowGraph },
) => put<PipelineResponse>(`/api/pipelines/${id}`, body);

export const deletePipeline = (id: number) => del(`/api/pipelines/${id}`);

// ── Run ────────────────────────────────────────────────────────
export const startRun = (body: {
  pipeline_id: number;
  inputs: Record<string, unknown>;
}) => post<{ run_id: number }>("/api/runs/start", body);

// since=-1 이면 전체 노드 상태, 이후엔 직전 cursor를 넘겨 '바뀐 노드만' 받는다(§5-3).
export const getRun = (id: number, since = -1) =>
  get<RunStatusResponse>(`/api/runs/${id}`, { params: { since } });

export const cancelRun = (id: number) =>
  post<{ cancelled: boolean }>(`/api/runs/${id}/cancel`);

export const listRuns = (pipelineId?: number) =>
  get<RunSummary[]>(
    "/api/runs",
    pipelineId == null ? undefined : { params: { pipeline_id: pipelineId } },
  );
