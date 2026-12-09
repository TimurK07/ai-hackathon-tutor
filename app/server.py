"""HTTP-сервис репетитора: POST /tutor.

Запуск: uvicorn app.server:app --host 0.0.0.0 --port 8000
"""

from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.tutor import Tutor

app = FastAPI(title="AI Tutor")
tutor = Tutor()


class TutorRequest(BaseModel):
    id: str | int | None = None
    subject: str
    language: str
    task: str
    correct_answer: str
    student_answer: str


@app.get("/demo", response_class=FileResponse)
def demo():
    return FileResponse(Path(__file__).with_name("demo.html"), media_type="text/html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tutor")
def answer(req: TutorRequest, response: Response):
    parsed, raw = tutor.answer(req.model_dump())
    if raw.startswith("ERROR:"):
        response.headers["X-Tutor-Backend-Error"] = "1"
    if parsed is None:
        # формат сломан: возвращаем пустой ответ, проверка засчитает 0
        return {"diagnosis": "", "hint_steps": [], "check_question": ""}
    return parsed.to_dict()
