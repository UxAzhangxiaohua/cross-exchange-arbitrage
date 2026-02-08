# Cross-Arb (WebSocket-First, Modular)

这个仓库现在包含三套能力：

1. 通用跨所监控引擎（Binance + OKX）
2. 已整合的 `edgeX + Lighter` 套利执行引擎（基于你给的开源项目思路重构）
3. 前端可视化看板（Binance/OKX/edgeX/Lighter 的价差与 funding 差）

重点是做成可替换模块，后续性能瓶颈时可以只替换 `execution/venues`，不动 `analytics/risk/observability`。

## 1. 模块边界（按你图里建议）

```text
src/
  venues/         # 交易所适配层（行情/下单/回报）
  analytics/      # 信号计算（纯计算，易迁移到 Rust/Go）
  execution/      # 下单编排（maker -> hedge）
  risk/           # 仓位与净敞口约束
  observability/  # 延迟与指标观测
  runtime/        # 运行时组装
  services/       # 对外 WS 推送网关
```

## 2. edgeX + Lighter 集成说明

已集成并模块化拆分的核心逻辑：
- `edgeX` 做 maker（post-only）
- `Lighter` 做 hedge（aggressive limit）
- 全流程含风控与延迟观测
- 对外通过本地 WS 推送 `bbo / signal / execution / risk / latency`

对应代码：
- `src/venues/edgex.py`
- `src/venues/lighter.py`
- `src/analytics/spread_engine.py`
- `src/execution/maker_taker.py`
- `src/risk/position_guard.py`
- `src/observability/latency.py`
- `src/runtime/edgex_lighter_runtime.py`

## 3. 为什么这样更方便后期提性能

当出现性能瓶颈时，可以按层替换：
- 先替换 `execution/*`（下单关键路径）为 Rust/Go 微服务
- 再替换 `venues/*`（极低延迟网关）
- `analytics/risk/observability` 继续复用，接口不变

也就是“语言可插拔，核心协议不变”。

## 4. 安装

基础依赖（本仓库）

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

edgeX + Lighter 依赖（上游 SDK）

```bash
pip install -r requirements.edgex_lighter.txt
```

## 5. 配置

- 通用引擎配置：`config/config.yaml`
- edgeX + Lighter 配置：`config/edgex_lighter.yaml`
- 看板配置：`config/monitor_dashboard.yaml`

先把 `config/edgex_lighter.yaml` 里的：
- `venues.edgex.contract_id`

改成真实值，再配置环境变量：

```env
EDGEX_ACCOUNT_ID=...
EDGEX_STARK_PRIVATE_KEY=...
API_KEY_PRIVATE_KEY=...
LIGHTER_ACCOUNT_INDEX=...
LIGHTER_API_KEY_INDEX=...
```

## 6. 启动

### A. 通用跨所监控（Binance + OKX）

```bash
cross-arb -c config/config.yaml
```

### B. edgeX + Lighter 模块化执行引擎

```bash
cross-arb-edgex-lighter -c config/edgex_lighter.yaml
```

### C. 四交易所可视化看板（WS + HTTP）

```bash
cross-arb-dashboard -c config/monitor_dashboard.yaml
```

默认地址：
- Dashboard HTTP: `http://127.0.0.1:8088`
- Dashboard WS: `ws://127.0.0.1:9988`

说明：
- 默认展示 `BTC / ETH / SOL` 三个币种
- 价差使用净值口径：`gross_spread_bps - 2 * (buy_taker + sell_taker)`，已包含开仓和平仓 taker 手续费
- 前端只显示每个币种的 `max spread`，`Funding Diff` 只显示正值机会
- 图表是四条线（Binance/OKX/edgeX/Lighter）展示所选币种的中间价轨迹
- `edgeX` 若未配置 `contract_id` 会自动降级为 ticker BBO 兜底，不会整块空白

## 7. 客户端订阅

默认本地 WS：`ws://127.0.0.1:9876`

```bash
python examples/ws_client.py
```

## 8. 延迟观测点（按你图里的 4 点）

当前已输出这些阶段指标：
1. `ws_message_to_parsed`
2. `parsed_to_signal`
3. `signal_generated_to_order_sent`
4. `order_sent_to_maker_fill`

后续你可以再加一段 `hedge_order_sent_to_fill`，就能完整看到 maker/hedge 两腿端到端。
