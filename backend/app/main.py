from fastapi import FastAPI

# FastAPI 앱 객체. uvicorn이 "app.main:app"로 이 변수를 찾아 실행합니다.
app = FastAPI(title="agent-system")


# 서버가 살아있는지 확인하는 가장 단순한 라우트(검증용).
@app.get("/")
def health():
    return {"status": "ok"}
