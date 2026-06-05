# 스트리밍 배관(SSE ↔ DB) 쉽게 이해하기

> ⚠️ **이 문서는 "나중 단계(SSE 타이핑 효과)" 참고용입니다. MVP에는 필요 없습니다.**
> MVP는 더 단순한 **폴링**(1초마다 GET)으로 노드 상태를 보여줍니다 → [Architecture.md](./Architecture.md) §7 "실행 배관(폴링 ↔ executor)".
> ChatGPT식 **글자 단위 타이핑 효과**를 추가하고 싶어질 때 이 문서를 펴보세요. 지금 당장 이해 못 해도 전혀 문제없습니다. 😌

> [Architecture.md](./Architecture.md) §7·§8의 SSE 배관을 **코딩 입문자용**으로 풀어 쓴 보충 문서.
> 목표: 실행(run) 한 번이 **브라우저로 실시간 스트리밍**되면서 동시에 **DB에 로그로 저장**되는 과정을
> "비유 → 그림 → 단계 → 함정 → 코드" 순서로 이해한다.

---

## 0. 왜 이 부분이 어려운가

평범한 API는 단순합니다. **요청 받고 → 답 하나 만들고 → 한 번에 응답.** 끝.

그런데 우리 실행(run)은 다릅니다:

1. LLM은 글자를 **조금씩(토큰)** 만들어 냅니다. 다 끝날 때까지 기다리지 않고 **나오는 즉시** 브라우저에 보여주고 싶다 → **실시간 스트리밍**.
2. 동시에 그 과정을 **DB에 로그로 남겨야** 한다 → 나중에 똑같이 **재생**.
3. 그런데 DB 작업(SQLModel 기본)은 **동기(synchronous)**, 스트리밍은 **비동기(async)**. 성격이 다른 둘을 한 흐름에서 섞어야 한다.

이 "**실시간 + 저장 + 동기/비동기 섞기**"가 입문자에게 가장 헷갈리는 지점입니다. 비유부터 천천히 갑시다.

---

## 1. 핵심 개념 5개 (등장인물)

| 개념 | 한 줄 설명 | 식당 비유 |
|---|---|---|
| **비동기**(async/await) | 기다리는 동안 멈추지 않고 다른 일을 양보 | 주문 넣고 진동벨 받고 자리에 앉기 |
| **SSE** | 서버→브라우저 **한 방향** 실시간 푸시 | 라디오 방송(서버가 계속 송출) |
| **`asyncio.Queue`** | 한쪽이 넣고 한쪽이 꺼내는 **줄(컨베이어 벨트)** | 주방↔홀 사이의 음식 패스 선반 |
| **백그라운드 task** | 응답과 **따로 도는** 실행기 | 주방에서 요리하는 셰프 |
| **동기 DB 세션** | DB를 잠깐 열어 쓰고 **바로 닫는** 짧은 작업 | 금고를 잠깐 열고 바로 잠그기 |

> 이 다섯이 어떻게 맞물리는지만 잡으면 이 장 전체가 풀립니다.

---

## 2. 전체 그림 (컨베이어 벨트 비유)

실행기(셰프)는 요리(LLM 토큰)를 **벨트(Queue)** 에 올리고, 홀 서버(응답 제너레이터)는 벨트에서 꺼내
**손님(브라우저)** 에게 가져다주면서, 동시에 **장부(DB)** 에도 적습니다.

```
[셰프 = executor]            [벨트 = asyncio.Queue]        [홀 서버 = StreamingResponse 제너레이터]
백그라운드 task                                              브라우저로 yield + DB 저장
     │                              │                                 │
     │  emit(frame) = queue.put ───▶│                                 │
     │  (토큰/상태/툴 프레임을 계속)  │── queue.get() ─────────────────▶│ ① 브라우저로 전송(SSE)
     │                              │                                 │ ② (토큰 외) DB에 LogEvent 저장
     │  끝나면 queue.put(None) ─────▶│  None(종료 표식) ──────────────▶│ → 루프 끝
     ▼                                                                ▼
 execute() 종료                                              연결 종료 + Run 마감(done/error)
```

핵심: **셰프와 홀 서버는 서로 다른 속도로 독립해서 돈다.** 둘을 잇는 게 벨트(Queue)입니다.
셰프가 토큰을 빨리 쏟아내도, 홀 서버는 자기 페이스로 하나씩 꺼내 손님에게 주고 장부에 적습니다.

---

## 3. 단계별 흐름

1. 브라우저가 `POST /api/runs/start`에 `{ pipeline_id, answers }`를 보낸다.
2. 핸들러가 **DB에 Run 1행을 만든다**(금고 잠깐 열고 닫기).
3. 핸들러가 **빈 벨트(`asyncio.Queue`)** 를 만든다.
4. 핸들러가 **셰프(executor)를 백그라운드 task로 출근**시킨다. 셰프의 `emit`은 곧 `queue.put(frame)`.
5. 핸들러가 **홀 서버(제너레이터)** 를 `StreamingResponse`로 브라우저에 연결한다.
6. 셰프가 노드를 돌며 프레임(상태/토큰/툴)을 벨트에 계속 올린다.
7. 홀 서버가 벨트에서 하나씩 꺼내 ① 브라우저로 `yield`, ② (토큰 외 이벤트면) DB에 `LogEvent` 저장.
8. 셰프가 끝나면(정상이든 예외든) 벨트에 **종료 표식(`None`)** 을 올린다.
9. 홀 서버가 `None`을 받으면 루프를 끝내고, **Run을 마감**(`done` 또는 `error`)한 뒤 연결을 닫는다.

---

## 4. 함정 3가지와 해결 (여기가 진짜 핵심)

### 함정 ① 벨트에 "끝" 표시가 없으면, 홀 서버가 **영원히 기다린다**

`queue.get()`은 "벨트에 뭔가 올 때까지" 기다립니다. 셰프가 일을 다 끝냈는데 아무 말도 안 하면,
홀 서버는 "다음 요리 언제 나오지?" 하며 **영원히 멈춥니다**(연결도 안 닫힘).

> **해결 — 종료 표식(sentinel):** 셰프가 끝나면 반드시 `queue.put(None)`을 한 번 올린다.
> 홀 서버는 `None`을 받으면 "아, 끝났구나" 하고 루프를 빠져나온다.

### 함정 ② 셰프가 쓰러지면(예외) **아무도 모른다**

노드 실행 중 예외가 나면, 그 예외를 잡지 않으면 백그라운드 task만 조용히 죽고 홀 서버는 또 무한 대기.

> **해결 — `try/finally`로 종료 표식 보장:** 셰프 코드를 `try` 안에 넣고,
> 예외가 나도 `finally`에서 **반드시 `queue.put(None)`** 을 올린다. 추가로 예외 직전에 `error` 프레임과
> **부분 결과**(지금까지 성공한 노드 출력, [Architecture.md](./Architecture.md) §7)를 함께 올려 손님에게 알린다.

### 함정 ③ 금고(DB 세션)를 **오래 열어두면 잠긴다**(SQLite lock)

SQLModel 기본 세션은 **동기**입니다. 스트리밍은 길게 도는 **비동기** 흐름이라, 세션 하나를 `await` 너머로
오래 들고 있으면 SQLite가 잠겨(lock) 다른 쓰기가 막힐 수 있습니다.

> **해결 — 짧게, 그리고 스레드풀로:**
> - DB는 **쓸 때마다 잠깐 열고 바로 닫는다**(세션을 스트림 전체에 끌고 다니지 않는다).
> - 동기 DB 함수를 비동기 흐름에서 부를 땐 `run_in_threadpool(save_log, ...)`로 감싼다
>   → 별도 스레드에서 돌려 **이벤트 루프를 막지 않는다**.

---

## 5. 주석 가득한 의사코드

> 실제 구현 전 **공식문서로 시그니처를 확인**하세요([Architecture.md](./Architecture.md) 부록 A). 아래는 흐름 이해용 뼈대입니다.

```python
from fastapi.concurrency import run_in_threadpool   # 동기 함수를 비동기에서 안전하게
import asyncio

@app.post("/api/runs/start")
async def start_run(body: StartBody):
    run = create_run(body.pipeline_id, body.answers)   # ① DB: Run 1행 (금고 잠깐 열고 닫기)
    queue: asyncio.Queue = asyncio.Queue()             # ② 벨트

    async def emit(frame):                             # 셰프가 부를 함수
        await queue.put(frame)                         #   = 벨트에 프레임 올리기

    async def run_executor():                          # ③ 셰프 (백그라운드)
        try:
            graph = load_graph(body.pipeline_id)       # 저장된 그래프 불러오기
            final = await execute(graph, body.answers, emit)
            await queue.put({"event": "done", "final_result": final})
        except Exception as e:                         # 함정 ②: 예외도 손님에게 알림
            partial = getattr(e, "partial_outputs", {})  # 부분 결과(§7)
            await queue.put({"event": "error", "error": str(e), "partial": partial})
        finally:
            await queue.put(None)                      # ★ 함정 ①·②: 종료 표식은 무조건!

    task = asyncio.create_task(run_executor())         # 셰프 출근

    async def stream():                                # ④ 홀 서버 (브라우저로 yield)
        seq, last = 0, None
        try:
            while True:
                frame = await queue.get()              # 벨트에서 하나 꺼내기(없으면 대기)
                if frame is None:                      # ★ 종료 표식이면 끝
                    break
                last = frame
                seq += 1
                yield sse_format(frame, seq)           # ① 브라우저로 전송(SSE)
                if should_persist(frame):              # ② §5·§8: 토큰 델타는 저장 안 함,
                    await run_in_threadpool(           #    노드 종료 시 최종텍스트 1행만 저장
                        save_log, run.id, seq, frame)  #    (함정 ③: 짧게 + 스레드풀)
            await run_in_threadpool(finalize_run, run.id, last)  # Run 마감(done/error)
        finally:
            task.cancel()                              # ★ 손님이 끊겨도 셰프 정리(고아 방지)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},  # §8
    )
```

---

## 6. 마지막 체크리스트

- [ ] 셰프(executor)는 **끝날 때 `finally`에서 `queue.put(None)`** 을 보장하는가? (함정 ①·②)
- [ ] 예외 시 `error` 프레임 + **부분 결과**를 올리는가? ([Architecture.md](./Architecture.md) §7)
- [ ] DB 저장은 **`run_in_threadpool`로 짧게** 하는가? 세션을 스트림 전체에 끌고 다니지 않는가? (함정 ③)
- [ ] 손님이 끊겨도 `task.cancel()`로 셰프를 정리하는가? (고아 task 방지)
- [ ] **토큰 델타는 DB에 저장하지 않고**, 노드 종료 시 최종 텍스트 1행만 저장하는가? (§5·§8)
- [ ] SSE 헤더 `Cache-Control: no-cache`, `X-Accel-Buffering: no`를 넣었는가? (§8)
