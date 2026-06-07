// 실행 전 점검(§8·§11) — 백엔드 graph.py:validate_graph(33-76)를 프론트 UX로 미러링한다.
// 위반 항목을 '친절한 한국어 한 줄'들의 배열로 돌려준다(빈 배열 = 통과). 막기 위함이 아니라
// 서버 왕복 전에 '미리 알려주기'가 목적 — 최종 게이트는 여전히 백엔드 422다(설계 §11).
import { isAgentNode, type AppNode } from "./nodeTypes";

export function validateGraph(nodes: AppNode[]): string[] {
  const problems: string[] = [];

  // ① Input·Output은 정확히 1개씩. (노드 0개여도 여기서 자연히 잡힌다 — 빈 그래프 별도 메시지 불필요.)
  const inputCount = nodes.filter((n) => n.type === "input").length;
  const outputCount = nodes.filter((n) => n.type === "output").length;
  if (inputCount !== 1) problems.push(`입력(Input) 노드는 1개여야 해요 (지금 ${inputCount}개).`);
  if (outputCount !== 1) problems.push(`결과(Output) 노드는 1개여야 해요 (지금 ${outputCount}개).`);

  const agents = nodes.filter(isAgentNode);

  // ② Agent label — 빈값(trim)·중복(raw 비교). AgentPanel·백엔드와 같은 판정 기준.
  //   ⚠ label은 타입상 string이지만, 복원된 그래프(EditorPage가 검증 없이 AppNode로 단언)엔
  //      없을 수 있어 `?? ""`로 방어한다(없으면 빈 이름으로 취급 → 아래 빈값 안내가 잡는다).
  //   ⚠ 빈 label은 백엔드 validate_graph가 '단일이면' 허용하지만(집계 키가 None으로 깨질 뿐),
  //      여기선 의도적으로 더 엄격히 막는다(설계 §11 = AgentPanel과 동일) — mirror 버그가 아니다.
  const labels = agents.map((a) => a.data.label ?? "");
  if (labels.some((l) => l.trim() === ""))
    problems.push("이름(label)이 비어 있는 에이전트가 있어요. 모두 이름을 지어주세요.");
  // 중복 검사: 빈 이름은 위에서 따로 안내했으니 빼고 본다. Set은 중복을 버리므로
  //   '고유 이름 개수(uniqueNames) ≠ 전체 이름 개수(named)'면 겹친 이름이 있었다는 뜻.
  const named = labels.filter((l) => l.trim() !== "");
  const uniqueNames = new Set(named);
  if (uniqueNames.size !== named.length)
    problems.push("에이전트 이름이 서로 겹쳐요. 이름은 모두 달라야 해요.");

  // ③ Agent model — 미선택이면 실행 시 백엔드가 거부한다.
  if (agents.some((a) => !a.data.model))
    problems.push("모델이 선택되지 않은 에이전트가 있어요. 모델을 골라주세요.");

  // ④ tools id는 여기서 검사하지 않는다(의도적) — 토글 UI(AgentPanel)는 TOOL_OPTIONS의 유효한
  //   id만 만들 수 있어 UI 조작으로는 잘못된 도구 id가 안 생긴다. 옛·가져온 그래프의 어긋난 id만
  //   위반인데, 그건 백엔드 validate_graph가 실행 시 막는다 → 여기에 dead check를 두지 않는다
  //   (②의 '의도적 판정'과 같은 맥락 — 백엔드 규칙이 늘었다고 무조건 미러링하진 않는다).

  return problems;
}
