// 아직 만들지 않은 화면이 라우트에서 가리킬 임시 자리표시자.
// (특정 경로 전용 화면이 아니라 범용 컴포넌트라서 pages/가 아닌 components/에 둔다.)
export default function Placeholder({ title }: { title: string }) {
  return <div className="p-8 text-steel">{title} — 이후 단계에서 구현 예정</div>;
}
