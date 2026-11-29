"""
設定層 — 所有「可調整的常數」集中在這裡。

為什麼要有這一檔：
  設定（用哪個模型、哪個聲音、記幾則對話）散在程式各處，要改很難找。
  全部集中在這，改一個地方就好，別層只管「讀」設定、不自己寫死。

這一層不依賴任何別的檔（最底層），所以誰都能安心 import 它。
"""

import os

from dotenv import load_dotenv

# 一開機就把 .env 裡的金鑰讀進環境變數（ANTHROPIC_API_KEY）。
# 放在設定層最上面，確保之後 llm 層建立 Claude 客戶端時金鑰已經就位。
load_dotenv()

# AI 忙線／限流、重試用完還是失敗時，統一給使用者看／聽到的這句話。
BUSY_MESSAGE = "抱歉，AI 現在忙線中，請稍後再試一次。"

# 給 AI 的「人設」：控制語氣和長度。答案短 → LLM 和 TTS 都快。
SYSTEM_PROMPT = """你是一台小手機裡的語音助理。
- 回答非常簡短，最多兩三句話，因為答案會被唸出來給使用者聽。
- 直接講重點，不要列清單、不要長篇大論。
- 問到現在時間、日期、天氣時，用工具查，不要自己猜。
- 需要查工具前，先說一句很短的過場話（例如「我查一下喔」「稍等」），再查。
- 用繁體中文、口語、親切的語氣。"""

# 最多記得幾則訊息（一問一答算兩則）。超過就丟掉最舊的。
MAX_HISTORY = 10

# 用哪個 Claude 模型。Haiku 最快最便宜，很適合語音助理。
# 若報「model 不存在」，跑 tests/list_models.py 查最新型號改這裡。
CLAUDE_MODEL = "claude-haiku-5-5"

# 一次回答最多幾個 token（約略 = 字數上限，避免答太長）。
MAX_TOKENS = 500

# edge-tts 的聲音。zh-TW-HsiaoChenNeural = 台灣中文女聲。
# 換男聲：zh-TW-YunJheNeural；大陸腔：zh-CN-XiaoxiaoNeural。
TTS_VOICE = "zh-TW-HsiaoChenNeural"

# Whisper 語音辨識模型大小。base 夠用；要更準改 "small"（但更慢）。
WHISPER_MODEL = "base"

# 聲音存放資料夾 + 基準線記錄檔。
AUDIO_IN_DIR = "audio_in"
AUDIO_OUT_DIR = "audio_out"
METRICS_FILE = "metrics.csv"

# 一開機就把資料夾準備好（沒有就建，已存在不報錯）。
os.makedirs(AUDIO_IN_DIR, exist_ok=True)
os.makedirs(AUDIO_OUT_DIR, exist_ok=True)
