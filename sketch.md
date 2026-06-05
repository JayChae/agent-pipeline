# agent-system

마우스 드래그 앤 드롭으로 Pydantic AI 에이전트와 툴을 배치·연결하고, 복잡한 LLM 워크플로우를 시각적으로 설계·실행하는 웹 기반 노드 에디터 시스템

https://pydantic.dev/docs/ai/overview

## 핵심 기능 목록 (Core Features)

### 드래그 앤 드롭 캔버스 UI

- 에이전트 노드, 프롬프트 노드, 툴(함수) 노드를 화면에 배치.

- 노드와 노드를 마우스 화살표로 연결하여 데이터의 흐름(Workflow)을 정의.

### 동적 에이전트 생성기 (Dynamic Agent Builder)

- UI에서 입력한 값(예: LLM 모델 종류, 시스템 프롬프트, 출력 구조)을 바탕으로 백엔드에서 Pydantic AI의 Agent 인스턴스를 실시간으로 생성.

### 그래프 실행 엔진 (Graph Execution Engine)

- 시각적으로 연결된 파이프라인을 분석하여 순차적, 혹은 병렬로 에이전트를 구동.

- Pydantic AI의 내부 라이브러리인 pydantic-graph와 완벽히 매핑되어 작동.

### 실시간 로그 및 스트리밍 시각화

- 에이전트가 현재 어떤 툴을 호출하고 있는지, 어떤 생각을 하고 있는지(Reasoning), 최종 답변은 무엇인지 UI 노드 위에 실시간 상태(State)로 표시.

### 시뮬레이션 플레이그라운드

입력값을 넣어서 출력값을 확인해 가면서 워크플로우를 유지 보수 및 고도화하는 기능 필요.

## 기술 스택 (Tech Stack)

### 프론트엔드 (Frontend)

- React + Vite
- @xyflow/react (React Flow): 고성능 노드 에디터 구현에 사용 (드래그 앤 드롭, 연결선, 노드 상태 관리).
- tailwindcss: 빠른 UI 스타일링.
- shadcn ui (선택)
- typescript

### 백엔드 (Backend)

- Pydantic AI & Pydantic graph
- fastAPI

## 구성

### 사이드 메뉴 (https://ui.shadcn.com/docs/components/radix/sidebar)

- 파이프 -> 에이전트 워크플로우 리스트 페이지
- 로그 -> 실시간 로그 및 결과 페이지

### 파이프 페이지

- 데이터 테이블 (https://ui.shadcn.com/docs/components/radix/data-table)
  - 만든 파이프라인(에이전트 워크플로우) 리스트
  - 새로 만들기
  - 수정하기
  - 검색
  - 필터
  - 페이지네이션

### 파이프 에디터

- 왼쪽 사이드 메뉴
  - 추출용 에이전트
  - 생성형 에이전트
  - 등등 노드 종류 -> 드래그해서 대시보드에 드랍하면 생성
- 대시보드
  - 노드 연결 및 편집
- 오른쪽 사이드 메뉴
  - 노드 내용 수정
- 플레이그라운드

### 로그 페이지

- 실시간 로그 및 결과

## 1차 목표

우리 회사 서비스는 고객에게 소장 작성을 위한 질문을 던지고 고객에게 답변을 받음.
각 질문별로 처리하는 에이전트를 만들어서 하나의 질문지에 대해 재질문을 생성하는 파이프라인을 구축.
