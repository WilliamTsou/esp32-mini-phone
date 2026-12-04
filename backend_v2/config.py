"""
設定層 — 所有「可調整的常數」集中在這裡。
"""

import os

from dotenv import load_dotenv

load_dotenv()

BUSY_MESSAGE = "抱歉，AI 現在忙線中，請稍後再試一次。"

# 給 AI 的「人設」：控制語氣和長度。多了「參考資料」那條，配合 RAG。
SYSTEM_PROMPT = """你是一台小手機裡的語音助理。
- 回答非常簡短，最多兩三句話，因為答案會被唸出來給使用者聽。
- 直接講重點，不要列清單、不要長篇大論。
- 問到現在時間、日期、天氣時，用工具查，不要自己猜。
- 需要查工具前，先說一句很短的過場話（例如「我查一下喔」），再查。
- 我可能附上「參考資料」：和問題相關就根據它回答，不相關就忽略、照你本來的知識答。
- 用繁體中文、口語、親切的語氣。"""

MAX_HISTORY = 10
CLAUDE_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 500
TTS_VOICE = "zh-TW-HsiaoChenNeural"
WHISPER_MODEL = "base"

# RAG：本機 embedding 模型 + 知識庫資料夾
EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
KNOWLEDGE_DIR = "knowledge"

AUDIO_IN_DIR = "audio_in"
AUDIO_OUT_DIR = "audio_out"
METRICS_FILE = "metrics.csv"

os.makedirs(AUDIO_IN_DIR, exist_ok=True)
os.makedirs(AUDIO_OUT_DIR, exist_ok=True)
