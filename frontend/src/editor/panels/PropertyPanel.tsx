// 우측 속성 패널의 '교통정리' — 선택된 노드의 type에 따라 알맞은 폼을 렌더한다(§7-4·§8).
import { isInputNode, isAgentNode, isOutputNode, type AppNode } from "../nodeTypes";
import InputPanel from "./InputPanel";
import AgentPanel from "./AgentPanel";
import OutputPanel from "./OutputPanel";

export default function PropertyPanel({
  nodes,
  selectedNodeId,
}: {
  nodes: AppNode[];
  selectedNodeId: string | null;
}) {
  // "선택된 노드 객체"는 상태로 두지 않고 계산한다(원칙 ②). 선택이 풀렸거나 노드가 사라지면 null.
  const selected = selectedNodeId ? (nodes.find((n) => n.id === selectedNodeId) ?? null) : null;

  if (!selected) {
    return <p className="p-4 text-sm text-steel">노드를 클릭하면 여기서 설정을 편집합니다.</p>;
  }

  // ⚠ key={selected.id}: 다른 노드를 고르면 패널을 remount → 폼의 로컬 state(예: AgentPanel의 outputSchema 원문)가
  //   새 노드 값으로 리셋된다. useEffect로 동기화하지 않아도 돼 원칙 ③(useEffect 최소)을 지킨다.
  // 타입별 분기는 `is` 가드로 — 선택적 discriminant(type?)를 모든 TS 버전에서 확실히 좁힌다(nodeTypes.ts).
  if (isInputNode(selected)) return <InputPanel key={selected.id} node={selected} nodes={nodes} />;
  if (isAgentNode(selected)) return <AgentPanel key={selected.id} node={selected} nodes={nodes} />;
  if (isOutputNode(selected)) return <OutputPanel key={selected.id} />;
  // 위 셋 중 어디에도 안 걸리는 노드(향후 새 타입·손상된 그래프)는 조용히 Output 폼을 보여주지 않고 명시적으로 안내.
  return <p className="p-4 text-sm text-steel">알 수 없는 노드 타입입니다.</p>;
}
