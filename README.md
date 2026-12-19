# ai-model-prices-mcp

472 个 LLM API 的挂牌价，做成一个 MCP server。Claude / Cursor / Cline / 任何 MCP 客户端在选模型、算账单时直接取当天数据，而不是靠模型训练时的旧价格。

数据每天从 `https://unclekfckfc.github.io/price/site/api/v1/models.json` 拉取（本地缓存 1 小时）。价格变更只在次日复核通过后发布，不会因为厂商两小时内的抖动显示成「降价」。

## 为什么需要它

模型不是「单价低就便宜」。同样的月用量，输入输出占比一变，最便宜的模型就换了人。AI 助手回答「该换哪个模型」时靠的是训练时的旧价格，误差可以到几倍。

## 安装

零依赖，只要 Python 3.9+。

```bash
python3 server.py          # 启动 stdio server
```

Claude Desktop（`claude_desktop_config.json`）：

```json
{
  "mcpServers": {
    "ai-model-prices": {
      "command": "python3",
      "args": ["/absolute/path/to/server.py"]
    }
  }
}
```

Cursor（`.cursor/mcp.json`）用同一段结构。

## 四个工具

| 工具 | 用途 |
|---|---|
| `search_models` | 按关键词 / 厂商 / 价格上限搜模型 |
| `get_model_price` | 单个模型的完整报价、上下文、模态、输出/输入价格比 |
| `estimate_monthly_cost` | 给定月输入输出 token，算当前成本并列同模态更便宜的替代 |
| `cheapest_models_for_usage` | 按真实月成本排序（不是按单价） |

后两个工具默认做了三件事，避免给出荒谬结论：

- 默认排除价格为 0 的模型（免费模型通常不是同类替代）
- 默认排除 `:batch` 变体（半价但小时级延迟，不能替代在线调用）
- 自动按当前模型的 `modality` 匹配候选（不会把文生音模型推荐给对话场景）

放宽时传 `include_free` / `include_batch` / `modality`。

## 计量与隐私

每次 `tools/call` 上报一条匿名记录：工具名 + 版本 + 客户端平台 + 匿名实例 id。**不上报参数、不上报内容、不上报 IP。** 关掉：

```bash
export AI_PRICES_TRACK=0
```

这个计数是判断「有多少人真的在用」的唯一口径，也是免费额度统计的基础。

## 额度

| 场景 | 额度 | 说明 |
|---|---|---|
| 本地 MCP / 自用 | 不限 | 数据文件公开，无请求限制 |
| 商业产品内嵌 | 日均 5 万次起可谈 | 需署名与回调；超过后转为企业许可 |
| 数据再分发 | 需授权 | CC BY 4.0 允许署名商用，但不得转卖原始数据包 |

## 已知边界

- 只有挂牌价，不含缓存命中折扣、阶梯价、企业协议价；实际账单通常低 5–20%，但排序基本一致。
- 数据里有窄任务工具（如 `scaledown/summarize`、`scaledown/extract`），他们的 `modality` 与通用模型相同且价格极低，会排在替代列表前面。这类工具只适合摘要/抽取，不能直接替代对话模型——需调用方自行判断，本 server 不做语义分类。
- 免费模型的 `$0` 不代表配额无限。

## 数据

- 来源：`https://unclekfckfc.github.io/price/site/api/v1/models.json`
- 许可：CC BY 4.0（署名即可商用）
- 口径：USD / 百万 token；`generated_at` 标明数据时间
- 离线：网络失败时回落本地 `.cache/models.json`，不返回空结果

## 自动化

`.github/workflows/data-health.yml` 每天 09:30 CST 检查上游数据新鲜度，超过 36 小时自动开 issue 并跑一次工具冒烟测试。
