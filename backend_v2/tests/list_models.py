"""
列出你的 Anthropic 帳號能用的 Claude 模型，以及它們的 API 名稱（id）。

什麼時候用：main.py 報「model 不存在（NotFoundError）」時，跑這支查正確型號，
把印出來的 id 填回 main.py 的 CLAUDE_MODEL。

用法（在 backend/，先 conda activate esp32）：
    python tests/list_models.py
"""

import anthropic
from dotenv import load_dotenv

load_dotenv()                    # 讀 .env 裡的 ANTHROPIC_API_KEY
client = anthropic.Anthropic()   # 自動用那把金鑰

# client.models.list() 回一個清單，.data 是裡面的每個模型
for m in client.models.list().data:
    print(m.id, "-", m.display_name)
