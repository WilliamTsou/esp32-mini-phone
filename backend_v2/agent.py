"""
邏輯層 · Agent（代理）— 問答的「大腦迴圈」與對話記憶。

這一層負責的事，是 LLM 本身不會做、要靠我們寫程式才成立的：
  1. 代理迴圈（agentic loop）：AI 想用工具 → 我們執行 → 把結果交回 → AI 再想，
     直到它給出純文字答案為止。
  2. 對話記憶：記得前面講過的話（conversation），所以能接續上文（例如「那明天呢」）。

它只「指揮」別層：要講話找 llm，要執行工具找 tools。
它不知道 Claude 怎麼重試、edge-tts 怎麼發音——那是實作層的事。這就是分層。
"""

import config
import tools
from services import llm


# 對話記憶：記得前面講過的話。單一使用者，用一個全域清單就夠。
conversation: list[dict] = []


def ask_ai(question: str) -> str:
    """
    問 AI，回傳答案文字。會自動用工具、會記得上文。
    重試用完仍失敗時，llm.create 會丟 AIBusyError，由呼叫者（pipeline / 端點）接住。
    """
    # 這一輪的工作訊息 = 之前的記憶 + 這次的新問題
    messages = conversation + [{"role": "user", "content": question}]

    for _ in range(5):   # 最多 5 輪工具呼叫，避免無限迴圈（安全上限，不是正常值）
        msg = llm.create(messages)

        if msg.stop_reason == "tool_use":
            # AI 想呼叫工具：先把它的「我要用工具」訊息記下來
            messages.append({"role": "assistant", "content": msg.content})
            results = []
            for block in msg.content:
                if block.type == "tool_use":
                    print(f"[tool] 呼叫 {block.name} {block.input}")
                    out = tools.run_tool(block.name, block.input)
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": out,
                    })
            # 把工具結果交回給 AI，讓它繼續想
            messages.append({"role": "user", "content": results})
            continue

        # 沒有要用工具了 → 這就是最後的文字答案
        # content 可能夾著「思考區塊」，只挑 type == "text" 的接起來
        answer = "".join(b.text for b in msg.content if b.type == "text").strip()

        # 存進記憶（只存乾淨的一問一答，不存工具的來回細節），並修剪長度
        conversation.append({"role": "user", "content": question})
        conversation.append({"role": "assistant", "content": answer})
        del conversation[:-config.MAX_HISTORY]
        return answer

    return "抱歉，我想太久了，等等再問我一次。"
