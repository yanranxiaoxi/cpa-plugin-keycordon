[English](./README.md) | [简体中文](./README.zh-Hans.md)

# KeyCordon

[KeyCordon 原项目](https://github.com/yanranxiaoxi/keycordon) · [GitHub Releases](https://github.com/yanranxiaoxi/cpa-plugin-keycordon/releases) · [GitLab Releases](https://gitlab.soraharu.com/XiaoXi/cpa-plugin-keycordon/-/releases)

[CLIProxyAPI](https://github.com/router-for-me/CLIProxyAPI)（CPA）v8 原生插件。在请求发往上游之前，[KeyCordon](https://github.com/yanranxiaoxi/keycordon) 会把检测到的密钥等敏感信息替换为占位符。如果模型在回复中原样返回占位符，插件会在客户端收到回复前还原原值，普通和流式响应均支持。

这是请求拦截插件，不是模型提供方。继续使用现有的提供方和凭据即可，无需另行登录、配置主密钥或启动独立的 KeyCordon 服务。

**CPA 本身会收到原始请求。** 如果要求密钥在进入 CPA 之前就被替换，请改用部署在 CPA 前面的 [KeyCordon 独立代理](https://github.com/yanranxiaoxi/keycordon)。

## 快速开始

### 1. 安装

请使用支持原生插件的 CPA v8（C ABI 1，RPC schema 13 或更高版本）。先备份配置，将以下设置合并到现有 `plugins` 节点，重启 CPA，再到管理面板 CPAMC 的插件商店安装并启用 `keycordon`。

```yaml
plugins:
  enabled: true
  store-sources:
    - https://cpa.registry.soraharu.com/registry.json
```

同一插件**只选一个来源**。如需切换通道，替换上面的地址即可。

| 通道 | 插件源 | 支持平台 |
|---|---|---|
| 正式版（GitLab） | `https://cpa.registry.soraharu.com/registry.json` | Linux、macOS 12+、Windows，各支持 amd64 和 arm64 |
| GitHub Releases | `https://cpa.registry.soraharu.com/github/registry.json` | 与正式版相同的六个平台 |
| Nightly（GitLab） | `https://cpa.registry.soraharu.com/nightly/registry.json` | 仅 Linux amd64 |

<details>
<summary>手动安装</summary>

按 **CPA 进程所在环境**的系统和架构下载 ZIP，而不是按浏览器所在电脑选择。用同一版本的 `checksums.txt`（GitHub）或 `SHA256SUMS`（GitLab）核对 SHA-256。Linux 预编译包需要 glibc 2.17 或更高版本，不支持 musl。

只将动态库解压到 CPA 配置的插件目录，保留原文件名：Linux 使用 `keycordon.so`，macOS 使用 `keycordon.dylib`，Windows 使用 `keycordon.dll`。合并以下配置并重启 CPA：

```yaml
plugins:
  enabled: true
  configs:
    keycordon:
      enabled: true
      priority: 100
```

</details>

### 2. 验证脱敏和还原

使用本地回显服务作为上游，只发送**合成的测试令牌**，不要使用真实凭据。检查上游收到的是占位符而不是令牌；上游原样返回占位符后，客户端应收到原来的测试令牌。仅凭插件加载成功的日志，或客户端看到原文，无法判断脱敏是否生效。

[集成测试脚本](https://github.com/yanranxiaoxi/cpa-plugin-keycordon/blob/main/smoke.py) 会启动临时 CPA 进程，自动检查这两个环节。在干净的源码仓库根目录执行，测试插件目录只放 `plugins/keycordon.so`：

```sh
python3 smoke.py /absolute/path/to/cli-proxy-api
```

## 支持范围与限制

| 客户端 API | CPA 来源格式 |
|---|---|
| OpenAI Chat Completions | `openai` |
| OpenAI Responses | `openai-response` |
| Anthropic Messages | `claude` |
| Gemini GenerateContent | `gemini` |

- **请求范围**：仅处理进入拦截器的 JSON 请求。其他来源格式进入拦截器时返回 HTTP 415。尚未验证 WebSocket 和文件上传路径。检测依赖规则，可能漏掉部分敏感信息。
- **请求隔离**：每个请求使用独立的内存映射。CPA 须提供唯一的 `RequestID`，并在请求结束时调用 `request.complete` 释放映射。新请求无法还原上一轮的占位符。
- **流式响应**：按顺序传入完整 JSON 块或只有一行 `data:` 的完整 SSE 事件。占位符可以跨多个增量片段。由于 CPA 没有在流结束时补写内容的回调，末尾未完成的占位符前缀（甚至单个 `<`）可能丢失。
- **日志与旁路**：请关闭正文日志，并检查哪些插件能读取原始请求或还原后的回复。若 CPA 跳过插件或插件加载失败，原文仍可能发往上游。避免在同一路径上重复脱敏。

## 排错与升级

| 现象 | 处理方法 |
|---|---|
| 找不到插件或插件未生效 | 检查动态库文件名、架构、libc、插件总开关和 `configs.keycordon.enabled`，然后重启 CPA。 |
| HTTP 400、413 或 415 | 检查请求 ID、JSON 对象、解码后正文大小（上限 16 MiB）及来源格式。 |
| KeyCordon 返回 HTTP 503 | 检查 SDK 初始化和扫描错误。扫描失败时，拦截器会拒绝请求，不会转发原文。 |
| 回复中仍有占位符 | 确认模型原样返回了占位符、请求 ID 未改变，且响应分片按顺序到达。 |

手动升级时，先停止 CPA，替换动态库后重启，再做一次回显测试。回退时恢复原动态库和配置。停用插件后将不再提供脱敏保护。

## 开发与验证范围

插件负责 CPA ABI、协议映射和请求生命周期。[KeyCordon SDK](https://github.com/yanranxiaoxi/keycordon/tree/main/sdk) 负责检测、改写、隔离和还原。以下为 Linux 示例，需要 Go 1.26.12+、CGO 和 C 编译器：

```sh
export GOPRIVATE=gitlab.soraharu.com CGO_ENABLED=1
go mod download
go vet ./...
go test -race ./...
mkdir -p plugins
go build -trimpath -buildmode=c-shared -ldflags='-s -w -X main.version=0.0.0-dev' -o plugins/keycordon.so .
```

Python 3 集成测试使用本地模拟上游，覆盖 OpenAI Chat Completions 的普通回复、流式回复及占位符拆成两个分片的情况。其他三种格式经过 SDK 测试，尚未做同等范围的端到端验证。

推送 `main` 发布 Nightly。受保护的 `vX.Y.Z` 标签会将六个平台的 ZIP 上传至 GitLab Generic Packages。GitLab Releases 引用这些文件，GitHub Releases 发布经 SHA-256 校验的相同文件。

KeyCordon 正式包上传后，插件流水线与 cpa-gate 重建并行启动。插件流水线会升级 SDK、测试并构建六个平台，再原子推送 `main` 和下一个补丁标签。插件项目须在 Settings → CI/CD → Job token permissions 允许本项目的 `CI_JOB_TOKEN` 推送。此推送不再启动标签流水线，发布由本次下游流水线完成。重复触发同一核心版本会复用已有标签；若 GitHub 发布失败，重试对应作业即可。

## 许可证

[Apache-2.0](./LICENSE)。再分发前请查阅[第三方声明](./THIRD-PARTY-NOTICES.md)。
