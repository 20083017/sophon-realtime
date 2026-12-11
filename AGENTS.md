# AGENTS.md

本文件用于约束在本仓库中工作的各类 AI Agent 的执行方式。
如果与更具体的目录级说明冲突，优先遵循离目标文件最近的说明文件。

## 1. 工作原则

- 先理解任务，再修改代码。
- 优先最小改动，避免无关重构。
- 优先复用现有实现，不重复造轮子。
- 保持与当前模块一致的风格、结构和错误处理方式。
- 不要因为“看起来可以优化”就扩大任务范围。

## 2. 开始修改前必须做的事

- 阅读与任务直接相关的代码、类型、配置和测试。
- 确认改动范围、调用方和潜在影响面。
- 如果任务涉及公共接口、配置项、构建流程或脚本，先检查上下游影响。
- 如果需求不明确，先缩小假设，再输出最保守方案。

## 3. 文件修改约束

- 只修改与任务直接相关的文件。
- 不要随意移动、拆分、合并或重命名文件。
- 不要修改与任务无关的注释、格式或字符串。
- 不要引入新的架构层，除非现有结构无法承载需求。
- 不要新增依赖，除非没有现有方案可复用且收益明确。

## 4. 编码要求

- 通用约定见[编码风格](.claude/rules/ecc/common/coding-style.md)。修改 Python 时按实际调用方选择规则。实现产品行为的模块（包括客户端、服务和插件）使用 [Python 产品开发规则](.claude/rules/python-development.md)，独立的诊断、基准和维护脚本使用 [Python 工具规则](.claude/rules/python-tooling.md)。
- 优先可读性和维护性，而不是炫技写法。
- 函数职责尽量单一，避免隐藏副作用。
- 保持数据流和控制流清晰。
- 处理边界条件、空值、异常路径和失败回退。
- 沿用现有命名风格、文件组织方式和模块边界。

### Cross-Platform Windows/Linux Hygiene

- Python 文本文件 I/O（`open`、`Path.read_text` / `write_text` / `open`）和 subprocess 文本流必须显式声明 `encoding="utf-8"`，不依赖系统代码页；二进制流保持二进制。仅原始外部命令诊断允许按需 `errors="replace"`，不得替换结构化协议或路径中的坏字节。
- 同步到 Linux 的代码、脚本和配置使用 LF；遵循根 `.gitattributes`，仅规范本次编辑文件，禁止批量重写历史证据。
- 本地 OS 路径使用 `pathlib.Path`；在 Windows 上构造远端 Linux 路径使用 `PurePosixPath` / 显式 POSIX join，不使用本地 `Path` / `os.path.join`。实际在 Linux 执行的文件系统操作仍使用 `Path`。
- 启动本地 Windows Python 工具前设置 `PYTHONUTF8=1`，使用已选解释器；Git Bash 示例：`PYTHONUTF8=1 py -3.14 ...`；PowerShell 示例：`$env:PYTHONUTF8='1'; py -3.14 ...`。这不替代显式编码，也不改变全局系统设置。

## 5. 测试与验证要求

- 改动逻辑时，优先更新或补充相关测试。
- 至少验证与改动直接相关的测试、构建或检查命令。
- 不要通过删除测试、注释断言、跳过检查来制造“通过”结果。
- 如果仓库没有自动化测试，也要至少做最小可证明验证。
- 若无法运行验证，必须明确说明原因、范围和风险。
- 所有 live test（ASR、模型推理、浏览器 smoke、延迟测量）必须针对新激活的目标代码；测试前必须核实驻留进程实际加载的包路径和源码身份，禁止使用陈旧 editable install，除非明确授权为 baseline 对照。严格遵守[规范工作流](.claude/workflows/sophon-workflow.md#live-test-activation-and-protected-service-restarts)的 Gate 1（仅激活）→ Gate 2（live test），不得混跑。

### Tag 1.5.0 驻留 baseline 与双模式边界

- 当前已观察到的驻留 S2S 服务为 Tag 1.5.0；保持其原样。未经单独授权，禁止重启、editable repoint、操作原生 PID 317902（9100/9800）、CUDA MPS 或现有 gateways 8780/8781。这些标识是观察快照，不是长期进程身份或操作授权；后续操作前必须重新核实，连接值仍保存在用户本地配置中。
- Live 默认始终为 `strict_v3`：保留 Tag 1.6.2+ 原生 `session.metadata.input_item_id` latch/receipt 校验，不得因 receipt 缺失而静默降级。仅显式选择 `legacy_tag_1_5` 才可针对已核实的驻留 Tag 1.5.0 进行顺序 baseline 诊断；只能推断当前顺序 turn 的归属，不能声称原生关联或 freshness。
- `legacy_tag_1_5` 的事件、诊断记录及对应 CHECK 必须带有 `gateway_inferred_1_5`，并标明 Tag 1.5.0 baseline diagnostic。该证据不能作为 native v3 barge-in/freshness、完整四跳关联或新代码激活验收。
- 这是上文显式 baseline 对照例外的限定用法，不是绕过 Gate 1 的新代码测试许可。任何 live baseline 仍须单独获得有界测试授权，核实 baseline 身份并使用独立测试 gateway；不得触碰现有 gateway 或将 baseline 成果升级为 v3 sign-off。本批仅允许规则/Live 本地修改、只读兼容性比较及离线验证，不授权 live/model/ASR/browser 执行。

## 6. 文档更新规则

- 当改动影响使用方式、配置方式、开发流程或公共接口时，同步更新相关文档。
- 仅更新与当前任务直接相关的文档，不要顺手全面改写。
- 文档应与最终代码一致，不写未来式描述。

## 7. 安全规则

- 禁止提交任何密钥、token、密码或敏感配置。
- 不要把测试账号、伪造凭据或内部地址写入仓库。
- 涉及用户输入、文件操作、命令执行、网络请求时，优先考虑安全边界。
- 不要弱化鉴权、授权、输入校验、速率限制或其他保护机制。
- 服务重启前必须补全并核实规范工作流中的受保护服务/干净重启白名单及 owner 授权；仅操作白名单内的本项目进程，禁止触碰共享基础设施或其他用户进程，禁止用 `tag/start.sh` 替代激活重启。

## 8. 提交结果时的输出要求

在说明改动结果时，尽量按以下结构组织：

- 改了什么
- 为什么这样改
- 影响了哪些文件或模块
- 做了哪些验证
- 还有哪些未验证项或风险
