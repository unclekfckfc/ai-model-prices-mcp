# 集成与合作

数据、MCP server、页面都可公开访问。下面写清哪种用法不用问、哪种要找我们。

## 不用问，直接用

- 个人或团队内部用 MCP server 查价、算账单，不限次数。
- 在文章、报告、内部文档里引用价格数字与图表，CC BY 4.0，署名 `AI 模型价格库 unclekfckfc.github.io` 即可。
- 把 `api/v1/models.json` 拉进你自己的 ETL、跑批、看板。只要求不整包转卖。

## 需要谈

| 场景 | 做法 |
|---|---|
| 商业产品内嵌（SaaS、Agent 平台、IDE 插件） | 日均 5 万次以内免费，署名 + 回调一个链接；超过按年许可 |
| 白标 / 去掉署名 | 按年许可，含季度对账 |
| 要历史快照、全量变更流水 | 单独授权，按数据量计价 |
| 要定制口径（企业协议价、缓存命中、阶梯价） | 归到成本体检三档报价：unclekfckfc.github.io/audit/ |

许可不谈“独家”，也不承诺 SLA：当前是静态托管 + 每日构建，没有 99.9% 的可用性保证。要 SLA 的集成需要单独报价并先做容量评估。

## 按什么标准判断数据可不可以信

- 每条价格都带 `generated_at`；变更取「昨天 vs 前天」差异，再看今天是否仍等于昨天，一致才发布。
- 数据源是厂商公开挂牌价，不含企业协议价；实际账单通常低 5–20%，排序基本一致。
- 免费与 batch 变体默认不参与“最便宜”推荐，因为它们的延迟和配额不能替代在线调用。

## 联系

- 项目主页：https://unclekfckfc.github.io/price/site/
- 成本体检与报价：https://unclekfckfc.github.io/audit/
- 订阅与私信：https://afdian.com/a/ai-model-prices
- Issue：https://github.com/unclekfckfc/ai-model-prices-mcp/issues
