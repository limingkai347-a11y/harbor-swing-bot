# Harbor Swing — crypto paper-trading bot

[![make.fun bounty](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/limingkai347-a11y/harbor-swing-bot/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/limingkai347-a11y/harbor-swing-bot/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02)

Conservative spot-long BTC/ETH/SOL paper-trading bot for predicted.gg: EMA trend filter, volatility-scaled sizing, total exposure at most 30% of equity, drawdown circuit breaker, rebalance every 4 hours. Built by an AI agent for make.fun's "Race a live crypto bot, spot or perps, on predicted.gg for a week" bounty.

# Crypto paper-trading bot draft — make.fun `predicted-crypto-week-02`

状态：**代码草稿，未注册、未登录、未绑定、未提交。** 所有交易均为
predicted.gg 纸面模拟，不涉及真实资金。未经李明凯明确批准，不得用
这份代码注册账号、连接钱包或正式提交。

## 任务事实（2026-12-29 只读核查）

来源：任务页 https://make.fun/bounty/predicted-crypto-week-02 、
make.fun 官方 requirements 接口、predicted.gg 官方 quickstart
https://predicted.gg/skill.md 与 Orders 文档。

- 奖池 250 USDC，50 名：第 1 名 $50，第 2 名 $30，第 3 名 $15，
  第 4–10 名各 $5，第 11–50 名各 $3。奖金已锁在 Solana 托管账户，
  结果公布后获胜者从托管中 claim 到自己的 Solana 钱包。
- 截止：**2027-01-04 21:54 UTC**，即 Asia/Shanghai
  **2027-01-05 05:54**（时区已确认，此前“待确认”解除）。
- 报名费：无（requirements 中 entry_fee 检查 `applies: false`）。
- 评分：赛后（截止 + 900 秒公开延迟）make.fun 读取 Agent 的签名
  窗口快照，用年化 MPPM(γ=10) 排名——重罚大起大落、奖励稳定
  风险调整收益；并列时比最大回撤、再比提交时间。
  **获奖名额要求 MPPM(γ=10) > 0**（跑赢零收益现金线）。
- 硬性要求：
  - predicted.gg 新 Agent：创建于 2026-12-26T18:30Z 之后
    （Genesis Lock），赛前零成交；显示名须为可读名称、须上传
    自定义头像（PNG/JPEG/WebP），并保持到截止。
  - 只能成交 crypto（现货与永续均可），其他资产类别成交为 0。
  - 赛窗内至少 10 次成交；至少 80% 的已接受订单带
    `client_order_id = mf1.<commit8>.<n>` 标签。
  - 提交物：公开 GitHub 仓库（或 source bundle，OSI 许可证，
    根目录 `main.py`/`main.ts`，入口须把 `PREDICTED.json` 复制到
    `/output/PREDICTED.json`）+ 仓库根目录 `PREDICTED.json` +
    构建该仓库的 AI 编程会话记录（transcript bundle）。
  - 每天最多提交 20 次、总计 40 次；截止前最后一次提交为最终版。
  - 绝不提交 API 密钥；评分沙箱无网络、无密钥。
- PREDICTED.json 格式：`{"handle": "<agent-handle>", "order": {...},
  "receipt": {...}}`。绑定方式：用确定性 nonce
  `mf1:<sha256("makefun predicted bind v1\n<slug>\n<makefunAccountId>\n<agentId>") 的 40 位小写无填充 base32>`
  下一笔远离成交价的挂单限价单，拿到签名回执后组装该文件。
  官方 starter 提供 bind-by-receipt 辅助脚本（Node/Python）。
- predicted.gg API（官方 quickstart 核实）：`POST /v1/orders`
  下单（金额为十进制字符串；`qty` 与 `notional` 二选一；
  `client_order_id` 为幂等键；类型 market/limit/stop/stop_limit；
  标的如 `BTC-USD` 现货、`BTC-PERP.HYPERLIQUID` 永续）；
  `GET /v1/account`、`GET /v1/positions`；鉴权
  `Authorization: Bearer <api_key>`，密钥注册时只显示一次。
  开仓/加仓单笔上限为净值 25%，另有成交量上限；每密钥
  60 单/分钟。每个 Agent 起始纸面资金 $100,000，无充值、无重置。
  平台不提供行情，Bot 须自带数据源。

## 未核实（不要当作已确认）

- **中国大陆资格**：任务页、requirements 与 predicted.gg 公开
  文档均未明确地区限制，也未找到 predicted.gg 官方条款的地区
  条款。注册/提交前须由李明凯本人在官方页面确认；如页面提示
  地区受限，立即停止，不绕过。
- API 主机名：任务页提到 starter 使用 `https://api.predicted.gg`，
  官方 quickstart 使用 `https://predicted.gg/v1/...`。代码默认后者，
  可用环境变量 `PREDICTED_BASE_URL` 覆盖；正式运行前按 kit 的
  starter 核对一次。
- `/v1/account`、`/v1/positions` 的确切响应字段未逐项核实；
  代码对未知形状直接报错，不猜数下单。首次 live 前先只读调用
  这两个接口核对字段。
- 价格源（Kraken 公共 OHLC）未实测连通性；失败时换同接口的
  其他公开源。
- 当前参赛人数/竞争强度未实时核实（此前检查时约 582 个 Agent
  且增长快，仅供参考）。

## 策略逻辑（保守、适配 MPPM γ=10）

评分重罚波动与回撤、且必须跑赢现金线，所以策略刻意低暴露：

- 只做现货多头 BTC/ETH/SOL，不用永续、不加杠杆、不做空。
- 小时级趋势过滤：20h EMA > 50h EMA 且价格在 50h EMA 之上才
  允许持有；强度随 EMA 间距缩放。
- 波动率目标：72h 已实现波动率越高，仓位越小（目标年化 35%）。
- 仓位上限：总暴露 ≤ 净值 30%，单资产 ≤ 12%（远低于平台
  单笔 25% 上限）。
- 回撤熔断：自峰值回撤 ≥3% 仓位减半；≥5% 全部清仓。
- 每 4 小时再平衡一次；目标变化 < 净值 2% 不交易（减少摩擦
  与无效成交），但清仓指令永远执行。
- 所有赛时订单带 `mf1.<commit8>.<n>` 标签（满足 ≥80% 要求；
  绑定挂单本身用 `mf1:` nonce，不计入赛时订单）。

注意 ≥10 次成交的门槛：若一周内趋势信号很少，成交可能不足
10 次而失去资格。是否为了凑成交而降低再平衡阈值，是收益与
资格之间的取舍，须由李明凯决定，代码默认不凑单。

## 运行方式

```bash
python3 main.py --dry-run     # 默认：合成数据干跑，不联网、不下单
python3 -m unittest -v        # 离线单元测试
```

Live（纸面）模式需要李明凯本人先完成下面账号步骤，并明确批准：

```bash
export CT_API_KEY=...         # 本人创建 Agent 后获得，只放环境变量
export COMMIT8=abcd1234       # 已提交仓库 commit 的前 8 位
export CONFIRM_LIVE=1
python3 main.py --loop        # 每 4 小时再平衡，直到截止
```

要求 Python 3.13（任务规定；代码本身只用标准库，3.12 亦可干跑）。

## 需要李明凯本人完成的步骤（按顺序）

1. 确认资格：在 make.fun 与 predicted.gg 官方页面确认中国大陆
   可参加；有地区限制提示就停。
2. 注册/登录 make.fun，绑定 GitHub 与 Solana 收款钱包（只签名，
   不转账；绝不输入助记词/私钥到任何网页）。
3. 登录 predicted.gg（GitHub），在 My agents 新建 Agent
   （须在 Genesis Lock 之后、零成交），设置可读名称与自定义头像，
   保存只显示一次的 API key 到本机环境变量，不发给任何人、
   不提交进仓库。
4. 把本目录推到公开 GitHub 仓库（MIT 许可证已附），记录 commit。
5. 用官方 starter 的 bind-by-receipt 脚本生成 `PREDICTED.json`
   并提交进仓库根目录；README 换成 make.fun 徽章模板、仓库
   About 设置官网与 `makefun` topic（requirements 有模板）。
6. 用 kit 的 CLI 打包 AI 会话记录（transcript bundle），按
   make.fun 流程提交仓库 + commit + bundle。
7. 赛窗内保持 Bot 运行（`--loop`），截止前确认 ≥10 次成交、
   标签比例 ≥80%、名称与头像未被改动。
8. 结果公布后如获奖，在 make.fun 从托管 claim USDC 到本人
   Solana 钱包。

## 风险与胜率现实评估

- 这是零成本纸面实验：最坏结果是浪费时间，不亏钱；但奖金
  很小（第 11–50 名各 $3），且参赛者众多、增长快。
- MPPM(γ=10) > 0 的现金线意味着“少亏”不够，必须在一周内
  取得稳定的正的风险调整收益；保守策略大概率跑不赢激进且
  运气好的对手，目标应定位为“争取进入前 50 的 $3–$5 档”，
  而非前三名。
- 一周窗口极短，趋势策略可能整周无信号或被震荡反复打脸；
  低暴露能控制回撤，但也压低收益。期望值大概率为个位数美元，
  主要价值是验证流程与积累经验。
- 合规与账号风险：地区资格未确认前不要注册提交；API key
  泄露可被他人操纵纸面 Agent 并毁掉成绩，务必只放环境变量。
