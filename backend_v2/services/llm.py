"""
實作層 · LLM（大型語言模型）— 目前用 Claude。

對外露出：
  - create(messages): 「一次講完」版，帶 system + 工具呼叫一次 Claude，內含忙線自動重試。
  - astream(messages): 「串流」版，邊生成邊吐 token（給 V2.1 的 /voice_stream 用）。
  - AIBusyError: 重試用完仍失敗時丟出的例外。

為什麼有兩個客戶端：
  - 一般端點（/ask）用「同步」客戶端 _claude。
  - 串流端點是 async 的，要用「非同步」客戶端 _aclaude，才能在裡面 await。
換掉 Claude 改用別家，只改這個檔。
"""

import time

import anthropic

import config
import tools


class AIBusyError(Exception):
    """Claude 忙線或限流、重試多次仍失敗時丟出。"""


# 同步客戶端：給 /ask、/speak、/voice 那種「一次講完」的端點用。
_claude = anthropic.Anthropic()

# 非同步客戶端：給 /voice_stream 串流用（async 環境才能 await 它）。
# 兩個都自動讀環境變數 ANTHROPIC_API_KEY（config 已先 load_dotenv）。
_aclaude = anthropic.AsyncAnthropic()


def create(messages: list[dict], max_retries: int = 4):
    """
    「一次講完」版：呼叫 Claude（帶工具），回傳完整回應物件。
    遇到暫時性錯誤就指數退避重試；試滿仍失敗 → 丟 AIBusyError。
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


def astream(messages: list[dict]):
    """
    「串流」版：回傳一個串流情境管理器。用法：
        async with llm.astream(msgs) as stream:
            async for text in stream.text_stream:   # 每吐一小段文字
                ...
            final = await stream.get_final_message()  # 收尾，拿完整訊息（看 stop_reason）
    注意：串流版先不做自動重試（串到一半要重試很複雜），錯誤由上層處理。
    """
    return _aclaude.messages.stream(
        model=config.CLAUDE_MODEL,
        max_tokens=config.MAX_TOKENS,
        system=config.SYSTEM_PROMPT,
        tools=tools.TOOLS,
        messages=messages,
    )
