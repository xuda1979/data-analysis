# research-agents — 交易绝对创新方向 × 10 智能体

每个子文件夹 = 一个可独立孵化的交易研究智能体（agent）。每个 agent 的 spec 包含：任务声明、创新点、数据源、系统架构、MVP 路线、成败门控、风险。

## 索引

| # | 方向 | 文件夹 | 一句话 |
|---|------|--------|--------|
| 1 | SEC 披露「战略间隙」审计 | [sec_disclosure_gap_audit/](sec_disclosure_gap_audit/README.md) | 语义复杂度+披露时机熵 → 提前捕捉内幕套利/基本面恶化信号 |
| 2 | 跨资产「一句话意图」执行 | [cross_asset_intent_execution/](cross_asset_intent_execution/README.md) | 自然语言 → 组合构建 → 跨交易所执行，一个保证金池 |
| 3 | 自主进化策略 + 防过拟合 | [evolving_strategy_agent/](evolving_strategy_agent/README.md) | LLM 写策略、自回测自淘汰，随机验证日防作弊 |
| 4 | 多智能体市场微观结构沙盘 | [market_microstructure_sandbox/](market_microstructure_sandbox/README.md) | NASDAQ 级 ABM 模拟，先验证再上实盘 |
| 5 | 供应链 AIS 船舶数据 | [ais_supply_chain_sentinel/](ais_supply_chain_sentinel/README.md) | 港口滞留时间 → 缺货/涨价 → 多空对冲信号 |
| 6 | 财报电话会议摘要落差套利 | [earnings_call_delta_agent/](earnings_call_delta_agent/README.md) | 「管理层原话 vs 专家精炼」语义落差 |
| 7 | 央行鹰鸽信号提前押注 | [central_bank_whisper/](central_bank_whisper/README.md) | LLM 解析央行讲话，扩展至全球央行+汇债联动 |
| 8 | 商品市场认知智能体 ABM | [commodity_abm_sandbox/](commodity_abm_sandbox/README.md) | 原油/天然气期限结构套利预演沙盘 |
| 9 | 投资者情绪 × IPO 周期 | [sentiment_ipo_cycle/](sentiment_ipo_cycle/README.md) | 情绪指数与 IPO 供给交叉 → 逆向布局 |
| 10 | LLM 共识分歧反杀 | [llm_consensus_dissenter/](llm_consensus_dissenter/README.md) | 三模型纪律性的 Dissent 时刻 = 转折点信号 |

## 通用原则（所有 agent 遵守）

1. **先预注册，后测量**：每只策略在测量前写入名称、假设、门控阈值，附带 sha256 指纹。
2. **样本外纪律**：任何信号放行必须通过严格 OOS 验证 + 随机验证日防作弊。
3. **不臆造数据**：所有数据源为公开/可爬取；假设需标注 [HYPOTHESIS] 待验证。
4. **失败也要留档**：否定结果写回 DEAD_IDEAS 式记录，防止重复试错。
5. **相关性拆解**：任何多信号组合先做相关性矩阵，避免「伪分散」。
