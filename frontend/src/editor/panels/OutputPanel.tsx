// 결과(Output) 노드 패널 — 설정할 게 없다. 무엇을 하는 노드인지 설명만 보여준다(§8-3).
import { NODE_META } from "@/lib/constants";
import { InfoPanel } from "./parts";

export default function OutputPanel() {
  return (
    <InfoPanel
      title={`${NODE_META.output.label} 노드`}
      summary={
        <>
          이 노드는 <b>여기에 직접 연결된</b> 에이전트들의 결과를 한데 모읍니다.
        </>
      }
      detail="중간 단계 결과는 캔버스의 각 노드에서, 최종 실행 결과는 Run 서랍에서 확인하세요."
    />
  );
}
