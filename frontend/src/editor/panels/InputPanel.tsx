// 입력(Input) 노드 패널 — 설정할 게 없다. 입력은 실행할 때 텍스트 한 덩어리로 넣는다(단순화 v3).
import { NODE_META } from "@/lib/constants";
import { InfoPanel } from "./parts";

export default function InputPanel() {
  return (
    <InfoPanel
      title={`${NODE_META.input.label} 노드`}
      summary={
        <>
          이 노드는 워크플로우의 <b>시작 입력</b>입니다. 따로 설정할 건 없습니다.
        </>
      }
      detail={`실행할 때 플레이그라운드에서 입력 텍스트를 적습니다. 항목이 여러 개면 텍스트 안에서 "사고 일시 → 작년쯤"처럼 직접 라벨을 달아 적으면 됩니다.`}
    />
  );
}
