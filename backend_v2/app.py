"""
介面層 · FastAPI 端點 — 只管「收請求、回結果」，不做任何業務邏輯。

這一層薄薄的：把 HTTP 請求轉交給下面的層（agent / pipeline / tts），拿到結果再包成回應。
業務邏輯（怎麼問 AI、怎麼串流程）都不在這，所以看端點就能一眼看懂「這台後端對外提供什麼」。

端點：
  GET  /        健康檢查
  POST /ask     收文字 → 問 Claude → 回文字
  POST /speak   收文字 → 轉語音 → 回聲音
  POST /voice   收錄音 → 聽懂 → 問 Claude → 轉語音 → 回聲音（完整一條龍）

跑起來（在 backend/，先 conda activate esp32）：
    1. pip install -r requirements.txt
    2. .env 裡放 ANTHROPIC_API_KEY=你的金鑰
    3. uvicorn app:app --reload
打開 http://127.0.0.1:8000/docs 測試。
"""

import os

from fastapi import FastAPI, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import config
import utils
import agent
import pipeline
from services import tts, llm

app = FastAPI(title="ESP32 語音助理後端")


# ---- 資料形狀（Pydantic：自動檢查進來的 JSON 對不對）----
class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str


# ---- 端點 ----
@app.get("/")
def health_check():
    return {"status": "ok", "message": "後端活著！"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    """收文字 → 問 Claude → 回文字。忙線重試用完就回友善訊息。"""
    try:
        return AskResponse(answer=agent.ask_ai(req.question))
    except llm.AIBusyError:
        return AskResponse(answer=config.BUSY_MESSAGE)


@app.post("/speak")
def speak(req: AskRequest):
    """收文字 → 轉語音 → 回聲音。單獨測發聲用。"""
    audio = tts.text_to_speech(req.question)
    utils.save_audio(config.AUDIO_OUT_DIR, "speak", audio, ext="mp3")
    return StreamingResponse(utils.io_bytes(audio), media_type="audio/mpeg")


@app.post("/voice")
async def voice(audio: UploadFile = File(...)):
    """完整一條龍：錄音 → 聽懂 → 問 AI → 轉語音 → 回聲音。"""
    suffix = os.path.splitext(audio.filename or "")[1] or ".wav"
    audio_bytes = await audio.read()
    reply_audio, _, _ = pipeline.run_pipeline(audio_bytes, suffix)
    return StreamingResponse(utils.io_bytes(reply_audio), media_type="audio/mpeg")
