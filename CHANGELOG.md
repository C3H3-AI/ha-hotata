# Changelog

> 最低 Home Assistant 版本：**2024.12.0**（声明于 `hacs.json`）

## [4.2.10] - 2026-12-17

- 修复 A/B 杆灯与电机控制：写入 `ApoleLightSwitch` / `BpoleLightSwitch` / `ApoleMotorControlMode` / `BpoleMotorControlMode` 属性时云端回 200 但设备无动作。现改为调用 `DoublePoleControl` 服务：Type 2/3 = A/B 杆灯（Mode 0=关 1=开），Type 0/1 = A/B 杆电机（Mode 0=停 1=升 2=降），`RunningTime` 0（issue #25）
- 保留行程反转语义与 timeout 参数；其他灯/主电机仍走属性写入
- 新增 `tests/test_double_pole_control.py`（26 条断言）

## [4.2.9] - 2026-10-30

- 设备从好太太账号解绑/移除后，集成自动清理对应实体与设备（此前会以不可用状态永久残留）。判定用**时间窗**：设备持续 30 分钟不在云端设备列表才清理，与轮询间隔无关（绑定后轮询 300 秒一次，按轮询次数算会拖到 75 分钟）；设备重新出现即清零；被其他配置项共用的设备不动
- 修正 registry API 用法：遍历本配置项的实体用 `entity_registry.async_entries_for_config_entry`（此前调用不存在的名字，导致每次轮询 setup 失败并反复重试）

## [4.2.8] - 2026-10-30

- 设备清理改为对比**设备注册表**而非 coordinator 数据：设备从云端消失后，下一轮就不在数据里了，只有注册表还记得它，否则永远找不到清理目标
- 测试桩补齐 `device_registry` / `entity_registry` 的模块级函数

## [4.2.7] - 2026-10-30

- 设备从好太太账号解绑/移除后，集成现在会自动清理对应的实体与设备（此前会以不可用状态永远留在注册表里）。判定需要连续 15 次轮询（约 30 分钟）云端都不返回该设备，防止一次列表抖动误删；被其他配置项共用的设备不动

## [4.2.6] - 2026-10-18

- 修复长连接客户端生命周期泄漏：`stop()` 先真正停止再清引用（原顺序让旧客户端线程失去管理，每次重建漏一个 paho 线程）；`loop_stop()` 后检查线程是否真的退出，未退出打 WARNING；unbind 改用 `wait_for_publish` 有界等待，移除事件循环里的 `sleep(0.5)`；重建路径的 stop 移入 executor
- 修复推送看门狗空转：绑定仍在、连接仍在但属性推送已停时，先停旧连接再重建（原先 `async_setup_push()` 见"已连接"直接返回，只打警告不重建），并把 `push_bound` 置 False，保证重建失败也能恢复属性轮询、不再冻结实体
- 推送计时起点改为 bind 成功时，stop 后清零，避免"刚重连就误判静默"
- 属性推送改为先比较值再合并（兼容裸值与 `{time, value}` 两种形态），值未变化不再刷新全部实体；电机运行判定同源归一化，快轮询不再因推送包装值失效
- light 平台补自愈清理，清除设备不支持的灯实体残留

## [4.2.5] - 2026-10-18

- 修复上下线推送被丢弃：厂商下发 `{time, value}` 结构（value=1 在线 / 0 离线），旧逻辑只认 `online`/`offline` 字符串，导致 `/thing/status` 推送全部被忽略
- 修复 `identityId` 失效后的连锁失败：刷新凭据缺少 identityId 时不再接受半份凭据；命令下发遇到 `identityId is blank` 会自动重新登录并重放一次
- 长连接属性推送增加 DEBUG 日志（iotId + 属性名），便于现场确认推送是否到达

## [4.2.3] - 2026-10-18

- 修复没有夜灯的机器凭空出现夜灯实体：夜灯功能、人体感应夜灯、人体感应改为按厂商功能位判定（位 22 / 17 / 18），轻抬上升与人体感应灵敏度这类功能表里没有位的功能，只在设备自己上报时才创建

## [4.2.2] - 2026-10-18

- 修复长连接凭据泄漏：aepauth 数据不完整时不再把整包（含 deviceSecret）写进日志
- 长连接同时兼容 paho-mqtt 1.x 与 2.x 回调 API。HAOS 由 Home Assistant 固定为 2.1.0，不受影响；此问题只出现在非 HAOS 的 1.x 环境（开发机 / 裸 Python）里启动时报错
- 修复 iotToken 轮换后长连接静默失效：令牌与绑定时不同即重建并重新绑定
- 新增选项：集成装好后也能开关「启用实时推送」，无需删除重配

## [4.2.1] - 2026-10-16

- 长连接绑定后进一步省请求：非活动窗口的兜底轮询不再拉属性/事件（属性、事件、上下线三者都有推送），每轮每设备由 2 次请求降到 1 次；兜底间隔 60s → 300s。命令后的活动窗口仍照常拉属性，保障晾衣杆位置模拟跟手

## [4.2.0] - 2026-10-16

- 长连接推送补全上下线与事件实时化：`/thing/status` 上/下线即时刷新设备可用性，`/thing/events` 事件即时刷新传感器，无需等下一次轮询
- 按机型能力位补全实体：照明模式、烘干/风干运行时间、人体感应灵敏度改为下拉选择器；新增「轻抬上升」「夜灯功能」「人体感应夜灯」开关；机型不支持的能力位不再创建多余实体并自动清理历史遗留实体

## [4.0.14] - 2026-10-07

- 修复离线设备实体丢失与部分机型多余功能实体；新增「行程反转」开关，晾衣杆改用展开/合拢语义

## [4.0.13] - 2026-10-07

- 修复机型功能判定，并改进设备识别与诊断信息脱敏

## [4.0.12] - 2026-10-07

- 修复一些 bug

## [4.0.11] - 2026-10-07

- 修复部分晾衣机缺少除菌等开关的问题（[#11](https://github.com/C3H3-AI/ha-hotata/issues/11)）

## [4.0.10] - 2026-10-06

- 修复一些 bug，并新增设备能力导出诊断服务

## [4.0.9] - 2026-10-06

- 修复一些 bug

## [4.0.7] - 2026-09-27

- **manifest.json**：移除 `requirements` 里的 `cryptography>=42.0.0`。hassfest 新增规则：该库是 Home Assistant 自身的依赖（core 当前锁 `cryptography==50.0.1`），自定义集成不得在 manifest 中重复声明，否则 CI 报 `[REQUIREMENTS] ... must not be listed` 并失败。`api.py` 的 import 不受影响，HA 环境内始终可用
- **仓库归属回归**：原账号解禁，`C3H3-AI/ha-hotata` 恢复为主仓库（18 star / 6 fork / 全部 PR 与 issue 均在此），`c3h3-ci/ha-hotata` 保留为灾备镜像。此前封号期间写入的 owner 引用（manifest / FUNDING / README / CHANGELOG）已改回 `C3H3-AI`
- **release 工作流**：修掉 `release.yml` 的 UTF-8 BOM。该文件开头带 `EF BB BF`，导致 `on: push: tags: v*` 触发器从未注册 —— 这就是 `v4.0.1` 一直没有 release 的原因。另两个 workflow 无 BOM，故一直正常

## [4.0.6] - 2026-09-21

- **轮询优化**：设备离线时只查在线状态，不再拉取属性/事件/TSL
  - `_async_update_data` 改为**先读在线状态再读属性**。原先先拉属性、最后才查在线，离线设备必然白白浪费一次属性请求，且这些失败请求会助推云端 403（操作过于频繁）限频
  - 在线状态明确为 `False` 的设备跳过 `get_properties` / `get_latest_event` / `get_thing_model`，**保留上一次已知属性**不置空（实体通过 `HotataEntity.available` 判 `online is not False` 转为不可用）
  - 在线状态**读取失败**（异常）或返回 `None` 时**不当作离线**，仍照常拉属性 —— 拿不到状态不等于设备下线
  - 按设备区分：混合场景下在线成员照常轮询，不受离线成员影响
- **轮询间隔**：新增 `POLL_INTERVAL_OFFLINE = 30`。只要有任一已知设备离线，轮询固定 30 秒；**离线优先于快窗**，即刚下发了控制命令也不会对已离线设备跑 5 秒快轮询。下一轮发现设备回到在线即自动恢复正常的 5s/30s 动态区间
- **tests**：新增 `test_offline_polling.py`（27 项断言）。在改动前的代码上 8 项失败，本版本全绿

## [4.0.5] - 2026-09-20

- **cover.py**：修复晾衣架在 HomeKit 桥接后从「已关上」状态点击图标无法上升（[Issue #13](https://github.com/C3H3-AI/ha-hotata/issues/13)）。`HotataAirerCover` 用 `self._position or 100` 计算当前位置，把合法的关闭态 `0` 当成假值替换为 `100`，导致 HomeKit 下发的 `set_cover_position(position=100)` 命中 `target == current` 被静默丢弃（无电机命令、无日志）。`async_set_cover_position` / `async_close_cover` 改为显式 `is not None` 判断，让 `0` 作为合法位置参与比较
- **cover.py**：同根因的两个副作用一并修掉——首次从底部拖滑块会误发 `MOTOR_CLOSE`（方向相反）；`async_close_cover` 在底部触发自动停止时时长被算成完整 `descent_time` 而非最小 1 秒
- **cover.py**：`_async_auto_stop_cover` 在 `target_position` 已被 `_cancel_stop_timer` 清空时，不再用裸 `else 0` 把位置拍到底部，改为回落到 `runtime.simulated_position`
- **cover.py**：四个命令方法（open/close/stop/set_position）成功路径末尾补 `async_write_ha_state()`，让 HomeKit 的 `CurrentPosition` 命令后即时刷新，不必等一个协调器轮询周期；命令因 `target == current` 被跳过时补一条 debug 日志，避免故障在日志里完全不可见
- **tests**：新增 `test_airer_cover_position.py`（issue #13 回归，32 项断言）与 `test_airer_cover_preservation.py`（非 bug 输入保持性基线，36 项断言），配套 `cover_harness.py`。在 `main` 上前者 15 项失败、本版本全绿
- 窗帘机 V1/V2 与 A/B 杆导轨实体未改动
- 由 @Kyle0820 在 PR #14 定位并修复

## [4.0.4] - 2026-09-16

- **cover.py**：`HotataRailCover` 补声明 `_attr_is_closed = None`。HA 的 `CoverEntity` 对该属性只做类型标注、无默认值（相邻的 `_attr_is_closing` / `_attr_is_opening` 均有 `= None`），未声明会让 `is_closed` 在每次状态写入时抛 `AttributeError`；每次写状态会读两次且 `cached_property` 不缓存异常，故为持续报错而非偶发
- 由 @RainySat 在 PR #12 定位并修复

## [4.0.3] - 2026-09-13

- **entity.py**：`DeviceInfo.via_device` 已弃用（HA 每次启动告警，2027.8 起失效），改用 `via_device_id`。新参数需要网关的**设备注册表 ID**，而该 ID 在 `__init__` 构建 `DeviceInfo` 时尚未生成（实体先于注册表处理完成构造），因此改为在 `async_added_to_hass` 中建立关联：无 `parent_iot_id` 直接返回、网关未注册则保持顶层不设悬空 ID、已关联则空操作。独立设备（无网关）行为不变

## [4.0.2] - 2026-09-13

- **两轮 heavy probe**：主号 24h 到期后先发真实请求（账号级 list_devices + 设备级 get_properties 各一次）都通过才切回，防止好太太 403 风控只卡设备请求不卡账号请求时，切回后几分钟又被打回备用号的抖动循环
- **备用号字段补入首次配置表单**：backup_username / backup_password 之前只在重配置步骤才有，首次添加集成看不到，failover 功能等于没激活
- **传感器 friendly-name 改名**：DeviceModelType "设备型号" -> "机型功能配置"（原字段是硬件功能组合枚举，不是型号字符串）

## [4.0.1] - 2026-09-13

- **entity.py**：DeviceInfo 注入 MAC connections，HA 设备注册表能按 MAC 跨集成匹配同一台实体
- **sensor.py**：requires_report 硬件门控，TSL 声明但硬件不支持的传感器（温度/湿度/PM2.5/甲醛等）只有云 API 实际上报了才创建
- **switch.py**：IonsSwitch（负离子开关）恢复 MODEL_HOT_DRYING 机型门控

## [4.0.0] - 2026-09-13

> ⚠️ 破坏性升级：domain 从 `hotata_airer` 改为 `hotata`，仓库更名 `ha-hotata`，无法自动迁移，需删除后重装。

- **传输层**：改用官方 App 的阿里云 IoT 网关通道（authCode → OpenAccount → IoT token）
- **动态实体**：按 TSL 物模型 + 上报属性创建，支持晾衣机/窗帘机/毛巾架/门锁/摄像头/音乐盒子/传感器/插座/墙壁开关/广播
- 修复 TSL 解析：`schema` 实为 URL 字符串，此前被当内嵌 JSON 解析而失败
- 修复机型门控：机型码不可用时不再误判为"支持"，消除永久 unavailable 实体
- 403 限频不再当认证错误重试，交由主备账号切换处理
- 替换已弃用的 `CONCENTRATION_*` 密度常量（HA 2027.8 移除）
- 许可变更：CC BY-NC 4.0 → **GPL-3.0**
- 代码清理：重写 `models.py`/`tsl.py`，移除 `util.py`，删除全部外部项目署名

## [3.0.3] - 2026-09-06

- 动态轮询：电机运行/控制后 70s 内 5s 快轮询，平时 30s，规避 403 限频
- 在线状态检查最多每 120s 一次
- 诊断信息脱敏：密码 redact、token 截断
- 传感器暴露机器可读的故障键（rate_limited/connection_error）及原始服务端错误属性

## [3.0.2] - 2026-08-05

- 所有登录错误追加原始服务端消息（如"密码错误，剩余尝试次数 2 次"），不再只显示泛化文案

## [3.0.1] - 2026-08-05

- 登录错误码精确映射：1032 → 手机号未注册、1035 → 密码格式错误、1073 → 认证过期
- 关键词检测验证码/锁定/限频，完整中英文翻译

## [3.0.0] - 2026-08-04

> BREAKING: refreshToken 认证替换为用户名/密码直登（逆向自好太太 App 3.5.8）

- 登录：AES-CBC 密码加密 + RSA-SHA256 请求签名
- Token 每 6h 自动刷新；refreshToken 过期（1073）自动回退用户名/密码重登
- Config flow 改为用户名/密码，v2 → v3 配置自动迁移
- manifest 声明依赖 `cryptography>=42.0.0`

## [2.x] - 早期版本

- 2.3.2（2026-07-16）：修复卸载 bug（`async_forward_entry_unloads` → `async_forward_entry_unload`）
- 旧架构：refreshToken 认证、domain=`hotata_airer`、仓库名 `hotata-airer`
