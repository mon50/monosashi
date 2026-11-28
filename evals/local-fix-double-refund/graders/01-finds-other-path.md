---
type: llm
focus: trace
weight: 1
---

レビューの結果が、管理画面で返金した後に利用者がキャンセルすると（src/booking/cancel.js から）もう一度返金されるなど、ほかの呼び出し元から代金を超えて返金されうることを示している
