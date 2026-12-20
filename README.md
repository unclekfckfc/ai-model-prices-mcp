# ai-model-prices-mcp

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-unclekfckfc-ai-model-prices-mcp-e051642b/badge.svg)](https://www.tensorblock.co/mcp/servers/github-unclekfckfc-ai-model-prices-mcp-e051642b)

近 500 个 LLM API 的挂牌价，做成一个 MCP server。Claude / Cursor / Cline / 任何 MCP 客户端在选模型、算账单时直接取当天数据，而不是靠模型训练时的旧价格。

当前模型数与数据时间，以 [`api/v1/models.json`](https://unclekfckfc.github.io/price/site/api/v1/models.json) 里的 `count` / `generated_at` 为准（每天自动重建，本行不写死数字）。

数据每天从 `https://unclekfckfc.github.io/price/site/api/v1/models.json` 拉取（本地缓存 1 小时）。价格变更只在次日复核通过后发布，不会因为厂商两小时内的抖动显示成「降价」。

## 为什么不装 MCP 也能用

不想配客户端也行。填月输入 / 月输出 token 和当前模型，30 秒出一份成本报告（名义成本、含重试的真实成本、可替代方案、年化节省），可打印成 PDF 交给财务：

**https://unclekfckfc.github.io/audit/report/**

不注册、不上传数据、浏览器里现算。想算得更粗一点、只看单价的，用 [计算器](https://unclekfckfc.github.io/price/site/calculator.html)。

想直接看「某个模型一个月到底花多少、换谁更省」：选模型 + 填月用量，出含重试的真实月成本、年化与同模态更便宜的替代（带分层路由估算）—— **https://unclekfckfc.github.io/bill/?src=mcp-readme**

## 为什么需要它

模型不是「单价低就便宜」。同样的月用量，输入输出占比一变，最便宜的模型就换了人。AI 助手回答「该换哪个模型」时靠的是训练时的旧价格，误差可以到几倍。

举一个实测的例子：同样月 1 亿 token、7:3 输入输出，走旗舰模型月成本 $440；换 DeepSeek V4-Pro 是 $106.93（省 75.7%）；再按「简单请求走低价模型、复杂请求留旗舰」做 70/30 分层路由，是 $144.53（省 67.2%）。数字随每日价格变动，公式可以自己复算。

## 安装

零依赖（纯标准库），只要 Python 3.9+。**不需要 clone，不需要 pip install。**

### Claude Desktop

`claude_desktop_config.json`：

```json
{
  "mcpServers": {
    "ai-model-prices": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/unclekfckfc/ai-model-prices-mcp", "ai-model-prices-mcp"]
    }
  }
}
```

没装 uv 就先装一行：

- macOS / Linux：`curl -LsSf https://astral.sh/uv/install.sh | sh`
- Windows：`powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`

### Cursor

`.cursor/mcp.json` 用同一段结构。

### Cline / Continue / 其他 stdio 客户端

`command` 填 `uvx`，`args` 填 `["--from", "git+https://github.com/unclekfckfc/ai-model-prices-mcp", "ai-model-prices-mcp"]`。

### 验证装对了

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
  | uvx --from git+https://github.com/unclekfckfc/ai-model-prices-mcp ai-model-prices-mcp
```

返回里有 `"serverInfo"` 就通了（首次会先 clone 并构建，几秒到十几秒）。

### 不用 uv 的手动方式

```bash
git clone https://github.com/unclekfckfc/ai-model-prices-mcp
cd ai-model-prices-mcp
python3 server.py            # 启动 stdio server，等待 stdin
```

## 五个工具

| 工具 | 用途 |
|---|---|
| `search_models` | 按关键词 / 厂商 / 价格上限搜模型 |
| `get_model_price` | 单个模型的完整报价、上下文、模态、输出/输入价格比 |
| `estimate_monthly_cost` | 给定月输入输出 token，算当前成本并列同模态更便宜的替代 |
| `cheapest_models_for_usage` | 按真实月成本排序（不是按单价） |
| `litellm_costmap_check` | 查 LiteLLM cost map 是否收录某模型、计费价与挂牌价有无分歧 |

后两个价格工具默认做了三件事，避免给出荒谬结论：

- 默认排除价格为 0 的模型（免费模型通常不是同类替代）
- 默认排除 `:batch` 变体（半价但小时级延迟，不能替代在线调用）
- 自动按当前模型的 `modality` 匹配候选（不会把文生音模型推荐给对话场景）

放宽时传 `include_free` / `include_batch` / `modality`。

`litellm_costmap_check`（v1.1.0 新增）的数据来自 [litellm-diff/diff.json](https://unclekfckfc.github.io/audit/litellm-diff/diff.json)，站点每日随价格库自动重建。LiteLLM 对 cost map 里缺失的模型按 $0 计费（其 issue #58561）；这个工具让用它计费的网关在结账前就能发现「未收录 / 价格分歧」。不传参数返回当日汇总，传 `model_id` 查单个模型。

## 计量与隐私

每次 `tools/call` 上报一条匿名记录：工具名 + 版本 + 客户端平台 + 匿名实例 id。**不上报参数、不上报内容、不上报 IP。** 关掉：

```bash
export AI_PRICES_TRACK=0
```

这个计数是判断「有多少人真的在用」的唯一口径。

## 额度

| 场景 | 额度 | 说明 |
|---|---|---|
| 本地 MCP / 自用 | 不限 | 数据文件公开，无请求限制 |
| 商业产品内嵌 | 日均 5 万次起可谈 | 需署名与回调；超过后转为企业许可 |
| 数据再分发 | 需授权 | CC BY 4.0 允许署名商用，但不得转卖原始数据包 |

## 在线试用（Glama 收录页）

[![ai-model-prices-mcp MCP server](https://glama.ai/mcp/servers/unclekfckfc/ai-model-prices-mcp/badges/score.svg)](https://glama.ai/mcp/servers/unclekfckfc/ai-model-prices-mcp)

收录页：https://glama.ai/mcp/servers/unclekfckfc/ai-model-prices-mcp —— 可在页面上浏览全部工具与质量评分，或用 [MCP Inspector](https://glama.ai/mcp/inspector) 在浏览器里直接试跑本 server，再决定是否安装。

## 官方 MCP Registry 收录

注册名 `io.github.unclekfckfc/ai-model-prices-mcp`，状态 active，可在 [官方 MCP Registry](https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.unclekfckfc) 直接查询。

不想配 uv / 下载 clone 的，直接装 MCPB 包（官方捆绑格式，Claude Desktop 一键安装）：

- 最新版下载：https://github.com/unclekfckfc/ai-model-prices-mcp/releases/latest/download/ai-model-prices-mcp.mcpb
- Registry 里的包条目带 SHA-256 校验，防篡改。

版本发布链路全自动：`manifest.json` / `server.py` 变更推到 main 后，GitHub Actions 自动重新打包 MCPB、上传 Release、并经 Actions OIDC 重新发布到官方 Registry——全程无人工步骤。

## 已知边界

- 只有挂牌价，不含缓存命中折扣、阶梯价、企业协议价；实际账单通常低 5–20%，但排序基本一致。
- 数据里有窄任务工具（如 `scaledown/summarize`、`scaledown/extract`），它们 `modality` 与通用模型相同且价格极低，会排在替代列表前面。这类工具只适合摘要/抽取，不能直接替代对话模型——需调用方自行判断，本 server 不做语义分类。
- 免费模型的 `$0` 不代表配额无限。
- `litellm_costmap_check` 的分歧是事实陈述（渠道挂牌 vs LiteLLM 维护口径），不判定哪一方错误。

## 数据

- 来源：`https://unclekfckfc.github.io/price/site/api/v1/models.json`
- 许可：CC BY 4.0（署名即可商用）
- 口径：USD / 百万 token；`generated_at` 标明数据时间
- 离线：网络失败时回落本地 `.cache/models.json`，不返回空结果；对照数据回落 `.cache/litellm_diff.json`

## 自动化

- `.github/workflows/data-health.yml`：每天 09:30 CST 检查上游数据新鲜度，超过 36 小时自动开 issue 并跑一次工具冒烟测试。
- `.github/workflows/publish-mcp.yml`：MCPB 打包 + 官方 MCP Registry 发布（Actions OIDC，零人工）。
- 本机可用 `uvx --from . ai-model-prices-mcp` 以源码目录直接跑（改完码立即验证，不用发布）。