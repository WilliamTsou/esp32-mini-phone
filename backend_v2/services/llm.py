"""
實作層 · LLM（大型語言模型）— 目前用 Claude。

對外露出：
  - create(messages): 帶著 system + 工具呼叫一次 Claude，內含「忙線自動重試」。
  - AIBusyError: 重試用完還是失敗時丟出的例外，讓上層能改口說「忙線中」。

這一層只負責「怎麼跟 Claude 講一句話、講不通怎麼重試」。
「要不要用工具、要不要記憶」那種邏輯不在這，在 agent 層。
換掉 Claude 改用別家，只改這個檔。
"""

import time

import anthropic

import config
import tools


class AIBusyError(Exception):
    """Claude 忙線或限流、重試多次仍失敗時丟出。"""


# 建立 Claude 客戶端（自動讀環境變數 ANTHROPIC_API_KEY，config 已先 load_dotenv）。
_claude = anthropic.Anthropic()


def create(messages: list[dict], max_retries: int = 4):
    """
    呼叫 Claude（帶工具），回傳完整的回應物件。
    遇到暫時性錯誤（限流、伺服器忙、連線斷）就「指數退避」重試：等 1、2、4… 秒再試。
    試滿還是失敗 → 丟 AIBusyError，讓上層決定怎麼對使用者交代。
    """
    for attempt in range(max_retries):
        try:
            return _claude.messages.create(
                model=config.CLAUDE_MODEL,
                max_tokens=config.MAX_TOKENS,
                system=config.SYSTEM_PROMPT,
                tools=tools.TOOLS,
                messages=messages,
            )
        except (anthropic.RateLimitError,
                anthropic.InternalServerError,
                anthropic.APIConnectionError) as e:
            wait = 2 ** attempt
            print(f"[ai] 暫時性錯誤（第 {attempt + 1}/{max_retries} 次），{wait}s 後重試… {e}")
            if attempt < max_retries - 1:
                time.sleep(wait)
            else:
                raise AIBusyError() from e
