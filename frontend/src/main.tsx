import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router-dom'
import './index.css'
import '@xyflow/react/dist/style.css' // 노드 캔버스 CSS — 없으면 노드가 안 보인다(§13)
import { router } from '@/router'
import { Toaster } from '@/components/ui/sonner'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
    {/* 전역 토스트 — 라우트 밖에 둬 어디서든(예: 삭제 action) 메시지를 띄울 수 있다 */}
    <Toaster richColors position="top-center" />
  </StrictMode>,
)
