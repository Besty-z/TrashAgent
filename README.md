# TrashAgent

> AI Agent 垃圾分类投放终端系统 · 底座版 v0.1

## 1. 项目定位

TrashAgent 是面向集中投放点的垃圾分类终端系统。**一个终端服务一组垃圾桶**，感知、控制器和输出设备由终端共享，不为每个桶重复建设硬件。

当前版本只实现系统底座与抽象层：

- 事件驱动消息总线。
- 三类核心 Agent 的空实现骨架。
- 模拟/硬件两套传感器适配接口。
- 模型、输出设备、日志、指标和存储端口。
- SQLite 默认事件存储。
- 可注册、可绑定事件触发的扩展钩子。

分类业务当前采用规则策略，基础感知归一化为字段透传；模型推理、真实硬件驱动和前端页面尚未实现。

## 2. 系统边界

### 2.1 系统内部

- 接收并追踪终端事件。
- 协调 PerceptionAgent、DecisionAgent、MonitorAgent。
- 提供统一感知事件、决策事件和动作指令契约。
- 通过适配器连接模拟输入或真实设备。
- 记录事件链路、结构化日志和基础指标。
- 分发扩展钩子并隔离插件异常。

### 2.2 系统外部

- 摄像头、人体感应、称重等传感器。
- ESP32 或其他终端控制器。
- 门体、舵机、语音和告警设备。
- 可选的模型推理服务。
- 后续可替换的数据库、审计和指标后端。

外部依赖只能通过 `adapters` 或 `storage` 接入，不进入 `core`。

### 2.3 核心约束

1. **模块间只通过事件通信**：Agent、传感器和业务服务不直接互相调用。
2. **core 不依赖外部 SDK**：只允许标准库和 Pydantic。
3. **模式不改变领域契约**：模拟与硬件模式共用同一套事件和 Agent。
4. **决策不操作设备**：DecisionAgent 只发布动作事件，输出适配器负责执行。
5. **能力通过钩子扩展**：新增功能注册处理器和触发事件，不修改核心决策流。
6. **失败显式化**：禁止把设备状态未知、模型不可用或执行超时当作成功。

## 3. 运行模式

| 模式 | 传感器适配器 | 执行目标 | 当前状态 |
| --- | --- | --- | --- |
| `simulation` | `SimulatedSensorAdapter` | `SimulatedOutputDeviceAdapter` 确认动作完成 | 可运行，注入模拟帧即可走完整决策闭环 |
| `hardware` | `HardwareSensorAdapter` | 真实输出适配器 | 仅生命周期骨架，不读写硬件 |

两种模式实现同一个 `SensorAdapter` 接口，并发布相同的 `SensorFrameReceivedEvent`。模式由 `.env` 中的 `TRASH_AGENT_RUN_MODE` 选择。

硬件模式当前不会声明设备已连接；具体厂商 SDK、串口/GPIO/相机驱动和真实执行器在后续迭代接入。

## 4. 架构分层

```text
传感器适配器 ── SensorFrameReceivedEvent ──► 消息总线
                                                   │
PerceptionAgent ───────────────► PerceptionNormalizedEvent
                                                   │
DecisionAgent ─────────────────► ActionRequestedEvent
                                                   │
输出设备适配器 ───────────────► ActionCompletedEvent

MonitorAgent  ◄── 全量事件
EventStoreService ◄── 全量事件
HookService ◄── 全量事件 / HookRequestedEvent
HookActionConsumer ◄── HookCompletedEvent ──► ActionRequestedEvent / MetricRecordedEvent
```

### 4.1 目录结构

```text
TrashAgent/
├── .env.example
├── pyproject.toml
├── README.md
├── trash_agent/
│   ├── __main__.py
│   ├── app.py
│   ├── config/
│   │   └── settings.py
│   ├── core/
│   │   ├── domain/
│   │   │   └── enums.py
│   │   ├── ports/
│   │   │   └── repositories.py
│   │   ├── agent.py
│   │   ├── bus.py
│   │   ├── events.py
│   │   ├── hooks.py
│   │   ├── models.py
│   │   ├── observability.py
│   │   └── records.py
│   ├── agents/
│   │   ├── perception.py
│   │   ├── decision.py
│   │   └── monitor.py
│   ├── adapters/
│   │   ├── sensors/
│   │   │   ├── base.py
│   │   │   ├── simulated.py
│   │   │   └── hardware.py
│   │   ├── models/
│   │   │   └── base.py
│   │   ├── outputs/
│   │   │   ├── base.py
│   │   │   └── simulated.py
│   │   └── observability/
│   │       ├── logging.py
│   │       └── metrics.py
│   ├── services/
│   │   ├── event_store.py
│   │   └── hooks.py
│   ├── extensions/
│   │   ├── hooks/
│   │   │   ├── __init__.py
│   │   │   └── defaults.py
│   │   ├── _coerce.py
│   │   ├── hook_consumer.py
│   │   └── registry.py
│   └── storage/
│       └── sqlite/
│           └── repository.py
└── tests/
    ├── test_adapters.py
    ├── test_agents.py
    ├── test_app.py
    ├── test_bus.py
    ├── test_events.py
    ├── test_hook_consumer.py
    ├── test_hook_extensions.py
    ├── test_hooks.py
    └── test_storage.py
```

### 4.2 职责说明

| 层 | 职责 | 依赖边界 |
| --- | --- | --- |
| `core` | 领域枚举、事件契约、Agent 基类、总线、仓储和可观测端口 | 不导入适配器、存储实现或第三方 SDK |
| `agents` | 三类 Agent 的事件入口和业务占位函数 | 只依赖 `core` |
| `adapters` | 隔离传感器、模型、输出设备、日志和指标实现 | 通过 `core` 端口与总线接入 |
| `services` | 事件持久化投影、钩子事件分发 | 只通过事件协作，通过端口访问基础设施 |
| `extensions` | 钩子注册与触发绑定 | 不进入核心决策调用链 |
| `storage` | SQLite 事件仓储，后续可替换 MySQL | 实现 `core` 的 Repository 端口 |
| `config` | 环境变量、`.env` 和运行参数 | 只在组合根读取 |
| `app.py` | 创建对象、注册订阅、控制启停 | 唯一允许引用各层具体实现的组合根 |

## 5. 事件契约与消息总线

### 5.1 统一事件信封

所有消息都继承 `EventBase`，包含：

- `event_id`：事件唯一 ID。
- `event_type`：事件枚举。
- `schema_version`：契约版本。
- `occurred_at`：带时区时间，统一转换为 UTC。
- `correlation_id`：业务链路关联 ID。
- `source`：事件来源。
- `payload`：强类型 Pydantic 载荷。

事件和载荷均设置 `extra="forbid"`，避免 silently 接收未知字段。完整定义见 [core/events.py](trash_agent/core/events.py)。

### 5.2 事件枚举

| `EventType` | 事件类 | 载荷类 |
| --- | --- | --- |
| `system.started` | `SystemStartedEvent` | `SystemStartedPayload` |
| `system.stopped` | `SystemStoppedEvent` | `SystemStoppedPayload` |
| `sensor.frame_received` | `SensorFrameReceivedEvent` | `SensorFramePayload` |
| `perception.normalized` | `PerceptionNormalizedEvent` | `PerceptionPayload` |
| `action.requested` | `ActionRequestedEvent` | `ActionRequestedPayload` |
| `action.completed` | `ActionCompletedEvent` | `ActionCompletedPayload` |
| `health.check_requested` | `HealthCheckRequestedEvent` | `HealthCheckRequestedPayload` |
| `health.check_completed` | `HealthCheckCompletedEvent` | `HealthCheckCompletedPayload` |
| `metric.recorded` | `MetricRecordedEvent` | `MetricRecordedPayload` |
| `error.reported` | `ErrorReportedEvent` | `ErrorReportedPayload` |
| `hook.requested` | `HookRequestedEvent` | `HookRequestedPayload` |
| `hook.completed` | `HookCompletedEvent` | `HookCompletedPayload` |

`decode_event` 可根据 `event_type` 将存储文档恢复为强类型事件，供后续回放使用。

### 5.3 总线语义

`AsyncioMessageBus` 是进程内异步总线：

- 支持按事件类型订阅和全量订阅。
- 串行分发保证同一订阅者的事件顺序。
- 每个处理器独立超时，异常转换为 `ErrorReportedEvent`。
- 外部发布者在队列满时等待，形成背压。
- 总线处理器内部发布衍生事件时，队列满会快速失败并打点，避免工作线程等待自身排空造成死锁。
- `join()` 等待已入队事件及其衍生事件处理完成。
- `stop()` 先排空队列，再结束工作线程。

总线不自动去重，订阅处理器必须基于 `event_id` 或业务命令 ID 保持幂等。

## 6. Agent 角色

| Agent | 订阅 | 当前职责 | 后续职责 |
| --- | --- | --- | --- |
| `PerceptionAgent` | `SensorFrameReceivedEvent` | 归一化传感器帧并输出 `PerceptionNormalizedEvent` | 按模态注入归一化策略 |
| `DecisionAgent` | `PerceptionNormalizedEvent` | 规则决策并输出 `ActionRequestedEvent` | 替换为模型策略、融合多模态 |
| `MonitorAgent` | 全量事件 | 接收事件并调用监控占位函数 | 健康检查、指标、异常上报 |

`PerceptionAgent` 当前做字段透传并单独抽取置信度；`DecisionAgent` 按 `WasteCategory` 映射投放口，输出开门、记录、语音或告警指令。二者都不直接操作设备，动作由输出适配器异步执行。基类统一处理订阅和生命周期，异常边界集中在消息总线。

## 7. 适配器与存储

### 7.1 适配器端口

| 端口 | 关键能力 | 当前实现 |
| --- | --- | --- |
| `SensorAdapter` | `start`、`stop`、`publish_frame` | 模拟骨架、硬件骨架 |
| `ModelAdapter` | `name`、`health_check` | 仅抽象接口，无推理实现 |
| `OutputDeviceAdapter` | 消费 `ActionRequestedEvent`，输出执行结果 | `SimulatedOutputDeviceAdapter` 确认完成 |
| `StructuredLogger` | `debug/info/warning/error` | 标准库 JSON 日志适配器 |
| `MetricsSink` | `increment/gauge` | 内存指标实现 |

`SensorAdapter.publish_frame` 负责把任意数据源转换为统一事件，感知 Agent 不需要知道数据来自模拟器、ESP32 还是摄像头。

`OutputDeviceAdapter` 只处理声明支持的动作，执行结果通过 `ActionCompletedEvent` 返回，不向 DecisionAgent 直接回调。

### 7.2 Repository 与 SQLite

- `Repository[T]`：通用 `add/get` 端口。
- `EventRepository`：增加按 `correlation_id` 回溯事件的方法。
- `SqliteEventRepository`：默认实现，使用标准库 `sqlite3`。
- 同步数据库调用通过 `asyncio.to_thread` 执行，避免阻塞事件循环。
- 事件按 `event_id` 幂等写入。
- 后续 MySQL 只需实现同一组端口方法，不修改 Agent 或服务契约。

## 8. 可观测性

- 每个发布事件都输出单行 JSON 日志，包含完整事件信封。
- 总线自动增加 `events.published` 指标。
- 队列拒绝和错误队列溢出具有独立指标。
- 处理器异常和超时转换为统一错误事件。
- `MonitorAgent` 预留健康检查、业务埋点和异常上报入口。

日志和指标均通过 `core` 端口注入，后续可替换为文件、终端或远端实现。

## 9. 扩展钩子

内置钩子（`trash_agent/extensions/hooks/`，均为纯处理器，不持有总线或设备引用）：

- `HUMAN_PRESENCE_WAKEUP`：人体感应唤醒，绑定 `sensor.frame_received` 且模态为 `human_presence`。
- `BAG_TEAR_DETECTION`：破袋识别，绑定 `sensor.frame_received` 且模态为 `camera`。
- `POINTS`：正确投放积分，绑定已分类的 `perception.normalized`。
- `TTS`：按分类结果生成语音引导话术，绑定已分类的 `perception.normalized`。
- `ALARM`：把错误上报转换为告警，绑定 `error.reported`。

### 9.1 固定契约

- 入参：`HookInput(hook_name, correlation_id, source_event_id, data)`。
- 出参：`HookOutput(hook_name, status, reason, data)`。
- 状态：`SUCCESS`、`FAILED`、`SKIPPED`。

### 9.2 注册与触发

`HookRegistry.register` 接收处理器、`trigger_events`、`condition` 和 `timeout_seconds`：

- `trigger_events`：可触发该钩子的事件类型集合。
- `condition`：可选触发条件 `Event -> bool`，按事件载荷进一步筛选（例如只处理 `human_presence` 帧）。
- `timeout_seconds`：该钩子独立的执行超时，超时返回 `FAILED(reason="hook_timeout")`；未设置则沿用总线处理器超时。

`HookService` 监听全量事件，通过 `matching_hooks` 按事件类型与条件命中触发绑定，自动发布 `HookRequestedEvent`，执行后发布 `HookCompletedEvent`。

内置钩子由 `register_default_hooks(registry, timeout_seconds=...)` 统一注册，组合根启动时自动装配，无需修改核心决策流。

新增能力只需：

1. 实现 `HookInput -> HookOutput` 处理器。
2. 注册钩子名称、触发事件、触发条件和超时。
3. 如需消费结果，订阅 `HookCompletedEvent`（或复用 `HookActionConsumer`）。

不需要修改 PerceptionAgent 或 DecisionAgent 的核心流程。插件异常会被封装为 `FAILED`，不允许直接改写核心状态。

### 9.3 结果消费端

`HookActionConsumer` 订阅 `HookCompletedEvent`，把成功结果映射为标准契约，闭环扩展能力：

| 钩子 | 结果 |
| --- | --- |
| `TTS` | `ActionRequestedEvent`（`VOICE_PROMPT`） |
| `ALARM` | `ActionRequestedEvent`（`ALARM`） |
| `HUMAN_PRESENCE_WAKEUP` | `ActionRequestedEvent`（`VOICE_PROMPT` 欢迎语） |
| `POINTS` | `MetricRecordedEvent`（`points.awarded`） |
| `BAG_TEAR_DETECTION` | `MetricRecordedEvent`（`bag.tear_detected`） |

动作事件由输出设备适配器执行，指标事件由指标后端采集；消费端只发布事件，不直接操作设备。

## 10. 配置

配置文件示例见 [.env.example](.env.example)。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `TRASH_AGENT_RUN_MODE` | `simulation` | `simulation` 或 `hardware` |
| `TRASH_AGENT_TERMINAL_ID` | `terminal-01` | 单终端标识 |
| `TRASH_AGENT_SENSOR_SOURCE` | `generic` | 硬件来源追踪标识 |
| `TRASH_AGENT_MODEL_BASE_URL` | 空 | 可选模型服务地址 |
| `TRASH_AGENT_MODEL_NAME` | 空 | 可选模型逻辑名 |
| `TRASH_AGENT_LOG_LEVEL` | `INFO` | `DEBUG/INFO/WARNING/ERROR` |
| `TRASH_AGENT_SQLITE_PATH` | `data/trash_agent.db` | SQLite 文件路径 |
| `TRASH_AGENT_BUS_QUEUE_SIZE` | `1024` | 有界事件队列容量 |
| `TRASH_AGENT_HANDLER_TIMEOUT_SECONDS` | `5.0` | 单个事件处理器超时 |
| `TRASH_AGENT_HOOK_TIMEOUT_SECONDS` | `3.0` | 单个钩子处理器独立超时，留空则沿用总线超时 |

模型地址当前只保存配置，不发起推理请求。硬件地址、厂商协议和凭据不写入代码。

## 11. 环境、安装与运行

### 11.1 环境前置

- Python 3.11+。
- Git。
- 模拟模式不需要 GPU、硬件驱动或外部服务凭据。
- 硬件模式需要目标设备、厂商驱动和相应权限；当前版本尚未实现驱动。

### 11.2 依赖

运行时直接依赖：

- `pydantic>=2.7,<3`。
- `pydantic-settings>=2.2,<3`。

开发依赖：

- `pytest>=8,<9`。
- `pytest-asyncio>=0.23,<1`。

异步总线、SQLite、JSON 日志和指标底座均使用 Python 标准库，没有引入 Web 框架、模型 SDK 或硬件 SDK。

### 11.3 Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m trash_agent
```

启动后终端等待事件，按 `Ctrl+C` 停止。停止事件会先完成分发和持久化，再关闭总线。

运行测试：

```powershell
.\.venv\Scripts\python.exe -m pytest
```

切换硬件骨架模式：

```dotenv
TRASH_AGENT_RUN_MODE=hardware
TRASH_AGENT_SENSOR_SOURCE=generic
```

该模式只验证适配器生命周期，不连接真实设备。

## 12. 开发迭代路线

### 一期：系统底座

- [x] 单终端边界与模拟/硬件双模式抽象。
- [x] DDD 风格目录和依赖约束。
- [x] Pydantic 事件枚举与全部消息契约。
- [x] 有界异步消息总线、超时和异常事件。
- [x] Agent 抽象基类与三个 Agent 占位骨架。
- [x] 传感器、模型、输出设备、日志和指标适配端口。
- [x] `.env` 配置、模型地址和日志等级。
- [x] Repository 抽象与 SQLite 默认实现。
- [x] 结构化事件日志、发布指标和错误打点。
- [x] 固定入参/出参的钩子注册、事件触发和异常隔离。
- [x] 启动编排、优雅停止和基础测试。

### 二期：插件化新增能力

- [x] 人体感应唤醒钩子。
- [x] 破袋识别钩子。
- [x] 积分钩子。
- [x] TTS 语音钩子。
- [x] 告警钩子。
- [x] 钩子触发条件配置化和独立超时策略。
- [x] 基于 `HookCompletedEvent` 的扩展能力消费端。

### 三期：分类决策闭环

- [x] 传感器帧归一化为 `PerceptionNormalizedEvent`（字段透传 + 置信度抽取）。
- [x] 规则决策：`WasteCategory` → 投放口映射，输出开门、记录、语音与告警。
- [x] 模拟输出设备适配器，确认动作完成并闭环 `ActionCompletedEvent`。
- [ ] 感知归一化按模态注入策略（摄像头 / 称重 / 人体感应）。
- [ ] 模型推理接入 `ModelAdapter`，替换规则决策。
- [ ] 真实硬件驱动（串口 / GPIO / 摄像头）与硬件输出设备。
- [ ] 终端管理前端或远程运维接口。
