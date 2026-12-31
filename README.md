[English](./README.md) | [简体中文](./README.zh-Hans.md)

# KeyCordon

[KeyCordon on GitHub](https://github.com/yanranxiaoxi/keycordon) · [GitHub Releases](https://github.com/yanranxiaoxi/cpa-plugin-keycordon/releases) · [GitLab Releases](https://gitlab.soraharu.com/XiaoXi/cpa-plugin-keycordon/-/releases)

A native [CLIProxyAPI](https://github.com/router-for-me/CLIProxyAPI) (CPA) v8 plugin that replaces detected secrets in AI requests with placeholders before forwarding them upstream. If the model echoes a placeholder, [KeyCordon](https://github.com/yanranxiaoxi/keycordon) restores the original value in the response to the client, including streamed replies.

This is a request interceptor, not a model provider. Keep your existing provider and credentials. You do not need a separate KeyCordon service, a master key or another sign-in.

**CPA receives the original request.** If secrets must never reach CPA itself, use the [standalone KeyCordon proxy](https://github.com/yanranxiaoxi/keycordon) in front of CPA instead.

## Quick start

### 1. Install

Use CPA v8 with native plugin support (C ABI 1, RPC schema 13 or later). Back up your configuration. Merge these settings into the existing `plugins` section, restart CPA, then install and enable `keycordon` in the CPAMC plugin store.

```yaml
plugins:
  enabled: true
  store-sources:
    - https://cpa.registry.soraharu.com/registry.json
```

Choose **one source** for this plugin. To switch channels, replace the URL above.

| Channel | Source | Platforms |
|---|---|---|
| Stable (GitLab) | `https://cpa.registry.soraharu.com/registry.json` | Linux, macOS 12+ and Windows, each on amd64 and arm64 |
| GitHub Releases | `https://cpa.registry.soraharu.com/github/registry.json` | Same six platforms as Stable |
| Nightly (GitLab) | `https://cpa.registry.soraharu.com/nightly/registry.json` | Linux amd64 only |

<details>
<summary>Install manually</summary>

Download the ZIP for the **CPA process**, not the computer running your browser. Check its SHA-256 against `checksums.txt` (GitHub) or `SHA256SUMS` (GitLab) from the same release. Linux builds require glibc 2.17+ and do not support musl.

Extract only the library into the configured plugin directory. Keep its name: `keycordon.so` on Linux, `keycordon.dylib` on macOS or `keycordon.dll` on Windows. Merge the following settings and restart CPA:

```yaml
plugins:
  enabled: true
  configs:
    keycordon:
      enabled: true
      priority: 100
```

</details>

### 2. Verify both sides

Use a local echo upstream and a **synthetic** test token, never a real credential. The upstream should see a placeholder instead of the token. When it echoes the placeholder, the client should receive the original test token. A successful load message or an unchanged client response alone does not prove that masking worked.

The [smoke test](https://github.com/yanranxiaoxi/cpa-plugin-keycordon/blob/main/smoke.py) automates this check with a temporary CPA process. Run it in a clean checkout with only `plugins/keycordon.so` in the test plugin directory:

```sh
python3 smoke.py /absolute/path/to/cli-proxy-api
```

## Coverage and limits

| Client API | CPA source format |
|---|---|
| OpenAI Chat Completions | `openai` |
| OpenAI Responses | `openai-response` |
| Anthropic Messages | `claude` |
| Gemini GenerateContent | `gemini` |

- **Scope:** Only JSON requests that reach the interceptor are covered. Other source formats reaching it return HTTP 415. WebSocket and file upload paths have not been verified. Detection is rule-based and may miss secrets.
- **Isolation:** Each request has its own in-memory mapping. CPA must supply a unique `RequestID` and call `request.complete` to release it. A placeholder from a previous turn cannot be restored in a new request.
- **Streaming:** Send complete JSON chunks or complete SSE events with a single `data:` line, in order. A placeholder can span several deltas. An incomplete prefix at the end of the stream, even a final `<`, may be lost because CPA has no final write callback.
- **Logging:** Disable body logging and review other plugins that can read requests or restored responses. If CPA skips or fails to load the plugin, it can still forward the original request. Avoid masking the same traffic twice.

## Troubleshooting and upgrades

| Symptom | What to check |
|---|---|
| Plugin missing or inactive | Check the library name, architecture, libc, global plugin switch and `configs.keycordon.enabled`. Restart CPA. |
| HTTP 400, 413 or 415 | Check the request ID, JSON object, decoded body size (16 MiB limit) and source format. |
| HTTP 503 from KeyCordon | Check SDK initialization and scan errors. The interceptor rejects a failed scan rather than forwarding the original body. |
| Placeholder remains visible | Check that the model echoed it exactly, the request ID is unchanged and chunks arrive in order. |

For a manual upgrade, stop CPA, replace the library and restart. Repeat the echo test. To roll back, restore the previous library and configuration. Disabling the plugin removes its protection.

## Development and test scope

The plugin handles the CPA ABI, protocol mapping and request lifecycle. The [KeyCordon SDK](https://github.com/yanranxiaoxi/keycordon/tree/main/sdk) handles detection, rewriting, isolation and restoration. Linux example with Go 1.26.12+, CGO and a C compiler:

```sh
export GOPRIVATE=gitlab.soraharu.com CGO_ENABLED=1
go mod download
go vet ./...
go test -race ./...
mkdir -p plugins
go build -trimpath -buildmode=c-shared -ldflags='-s -w -X main.version=0.0.0-dev' -o plugins/keycordon.so .
```

The Python 3 smoke test covers OpenAI Chat Completions with a local mock upstream: a regular reply, a streamed reply and a placeholder split across two deltas. The other three formats have SDK tests, not equivalent end-to-end coverage.

Pushes to `main` publish Nightly builds. Protected `vX.Y.Z` tags publish six ZIPs to GitLab Generic Packages. GitLab Releases link to them; GitHub Releases receive the same archives after SHA-256 verification.

After a KeyCordon release, this pipeline runs in parallel with the cpa-gate rebuild. It updates the SDK, tests and builds six targets, then atomically pushes `main` and the next patch tag. Enable Git pushes with the project’s own `CI_JOB_TOKEN` under Settings → CI/CD → Job token permissions. These pushes do not start tag pipelines, so the downstream pipeline publishes directly. Retries reuse the tag for the same SDK. Retry the GitHub job separately if needed.

## License

[Apache-2.0](./LICENSE). See [third-party notices](./THIRD-PARTY-NOTICES.md) before redistributing.
