import { Button } from "@/components/ui/button"

// 1단계 셋업 검증용 임시 화면 (2단계에서 라우터로 교체)
function App() {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-4">
      <h1 className="text-2xl font-semibold text-ink">셋업 검증</h1>
      <div className="flex gap-3">
        <Button className="bg-brand-green">bg-brand-green 버튼</Button>
        <Button>기본 버튼(primary)</Button>
      </div>
    </div>
  )
}

export default App
