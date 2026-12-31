# CPA Plugin · Keycordon

CLIProxyAPI 原生插件，C ABI 1、RPC schema ≥13。仅处理 ABI、协议映射、错误转译和请求生命周期。密钥检测、策略、请求改写、请求级隔离和响应还原均由 `gitlab.soraharu.com/XiaoXi/keycordon/sdk` 执行。没有本地 replace，不依赖 CPA 源码或独立 Keycordon 服务。

在 CPA 插件商店添加 `https://cpa.registry.soraharu.com/registry.json` 并搜索 Keycordon。或从 [GitLab](https://gitlab.soraharu.com/XiaoXi/cpa-plugin-keycordon/-/releases) / [GitHub](https://github.com/yanranxiaoxi/cpa-plugin-keycordon/releases) 下载对应 ZIP，校验 SHA-256。可用 `oras pull ghcr.io/yanranxiaoxi/cpa-plugin-keycordon:0.1.0` 获取整套文件。

## 构建

Go 1.26.12+、CGO 和目标平台 C 编译器。依赖固定到 Keycordon SDK 提交 `f384a79f186b`。

```sh
export GOPRIVATE=gitlab.soraharu.com CGO_ENABLED=1
go mod download
go test -race ./...
mkdir -p plugins
go build -trimpath -buildmode=c-shared -ldflags='-s -w' -o plugins/keycordon.so .
python3 smoke.py /path/to/cli-proxy-api
```

推送 main 发布 Linux amd64 Nightly；受保护的 vX.Y.Z 标签构建 Linux、macOS、Windows 的 amd64 和 arm64 包，发布至 GitLab Generic Packages、GitHub Releases 和 GHCR。

## 启用

只将与宿主架构、libc 匹配的动态库放入可信目录，合并 CPA 配置并重启：

```yaml
plugins:
  enabled: true
  dir: /opt/cliproxyapi/plugins
  configs:
    keycordon:
      enabled: true
      priority: 100
```

用测试上游确认收到占位符；不要仅以 loaded 日志为准。回滚时禁用插件并重启。不要把该动态库当成 cpa-gate 容器中的静态程序，也不建议在同一路径重复脱敏。

## 范围

- 映射 openai、openai-response、claude、gemini；其他进入请求拦截器的格式返回 415。依赖宿主提供唯一 RequestID、按序的响应回调和 request.complete。重载保留活跃会话，卸载清理。每请求独立，无跨轮映射。
- 只处理到达拦截器的 JSON。宿主已看到原文，请关闭正文日志；宿主禁用、未加载或绕过插件时无法保证阻断。未验证 WebSocket、上传等其他路径。若需在 CPA 之前保护原文，保留前置代理。
- 每块应为完整 JSON 或单行 data 的完整 SSE 事件；支持跨 delta 占位符。尾部未完成前缀可能在结束时丢失，宿主没有最终补写回调。
- smoke.py 启动临时 CPA 与模拟上游，用随机合成数据验证普通、流式和跨分片 OpenAI Chat 请求。测试插件目录只放本插件。可选 `python3 smoke.py --gate /path/to/keycordon /path/to/config.yaml` 验证代理契约；该模式使用随机端口监听所有网卡，限隔离测试环境。
