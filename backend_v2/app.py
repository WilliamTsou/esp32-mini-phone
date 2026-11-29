"""
介面層 · FastAPI 端點 — 只管「收請求、回結果」，不做業務邏輯。

端點：
  GET  /              健康檢查
  POST /ask           收文字 → 問 Claude → 回文字
  POST /speak         收文字 → 轉語音 → 回聲音
  POST /voice         收錄音 → 聽懂 → 問 Claude → 轉語音 → 回聲音（一次講完）
  POST /voice_stream  收錄音 → 聽懂 →（邊生成邊逐句合成）→ 逐段回聲音（V2.1 串流，第一句更快出聲）

跑起來（backend_v2/，先 conda activate esp32）：
    uvicorn app:app --reload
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


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str


@app.get("/")
def health_check():
    return {"status": "ok", "message": "後端活著！"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    """收文字 → 問 Claude → 回文字。"""
    try:
        return AskResponse(answer=agent.ask_ai(req.question))
    except llm.AIBusyError:
        return AskResponse(answer=config.BUSY_MESSAGE)


@app.post("/speak")
def speak(req: AskRequest):
    """收文字 → 轉語音 → 回聲音。"""
    audio = tts.text_to_speech(req.question)
    utils.save_audio(config.AUDIO_OUT_DIR, "speak", audio, ext="mp3")
    return StreamingResponse(utils.io_bytes(audio), media_type="audio/mpeg")


@app.post("/voice")
async def voice(audio: UploadFile = File(...)):
    """一次講完：錄音 → 聽懂 → 問 AI → 轉語音 → 回聲音。"""
    suffix = os.path.splitext(audio.filename or "")[1] or ".wav"
    audio_bytes = await audio.read()
    reply_audio, _, _ = pipeline.run_pipeline(audio_bytes, suffix)
    return StreamingResponse(utils.io_bytes(reply_audio), media_type="audio/mpeg")


@app.post("/voice_stream")
async def voice_stream(audio: UploadFile = File(...)):
    """
    V2.1 串流版：邊生成邊回傳語音，第一句話更快出聲。
    舊的 /voice 原封不動留著當對照組，benchmark 可以兩個都打、比第一次出聲的時間。
    """
    suffix = os.path.splitext(audio.filename or "")[1] or ".wav"
    audio_bytes = await audio.read()
    return StreamingResponse(
        pipeline.run_pipeline_stream(audio_bytes, suffix),
        media_type="audio/mpeg",
    )
