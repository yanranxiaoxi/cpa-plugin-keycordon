// SPDX-License-Identifier: Apache-2.0
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"sync"

	"gitlab.soraharu.com/XiaoXi/keycordon/sdk"
)

var version = "0.1.0"

// CPA ABI 1 uses snake_case for registration and Go field names for interceptors.
var registration = json.RawMessage(`{
 "schema_version":13,
 "metadata":{"Name":"KeyCordon","Version":"` + version + `","Author":"XiaoXi","GitHubRepository":"https://github.com/yanranxiaoxi/cpa-plugin-keycordon","Logo":"https://raw.githubusercontent.com/yanranxiaoxi/cpa-plugin-keycordon/main/assets/logo.png"},
 "capabilities":{
  "request_interceptor":true,"request_interceptor_omit_body_after":true,
  "request_lifecycle_plugin":true,"response_interceptor":true,
  "response_interceptor_omit_request_bodies":true,"response_stream_interceptor":true,
  "stream_chunk_omit_request_bodies_on_header_init":true
 }
}`)
var paths = map[string]string{
	"openai": "/v1/chat/completions", "openai-response": "/v1/responses",
	"claude": "/v1/messages", "gemini": "/v1beta/models/model:generateContent",
}

const before = "request.intercept_before"

type call struct {
	RequestID, SourceFormat string
	Body                    []byte
}
type result struct {
	Body         []byte `json:",omitempty"`
	Terminate    bool   `json:",omitempty"`
	StatusCode   int    `json:",omitempty"`
	ResponseBody []byte `json:",omitempty"`
}

type adapter struct {
	mu       sync.RWMutex
	engine   *sdk.Engine
	sessions sync.Map // CPA RequestID -> *sdk.Session
}

var plugin adapter

func (a *adapter) shutdown() {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.engine = nil
	a.sessions.Range(func(k, v any) bool { v.(*sdk.Session).Close(); a.sessions.Delete(k); return true })
}

func (a *adapter) rpc(method string, data []byte) (reply []byte) {
	defer func() {
		if recover() != nil {
			reply = failure(method)
		}
	}()
	v := a.dispatch(method, data)
	if v == nil {
		return failure(method)
	}
	reply, err := json.Marshal(struct {
		OK     bool `json:"ok"`
		Result any  `json:"result"`
	}{true, v})
	if err != nil {
		return failure(method)
	}
	return reply
}
func failure(method string) []byte {
	if method == before {
		return []byte(`{"ok":true,"result":{"Terminate":true,"StatusCode":503}}`)
	}
	return []byte(`{"ok":false,"error":{"code":"plugin_error","message":"keycordon unavailable"}}`)
}
func (a *adapter) dispatch(method string, data []byte) any {
	if method == "plugin.register" || method == "plugin.reconfigure" {
		var req struct {
			Version int `json:"schema_version"`
		}
		if json.Unmarshal(data, &req) != nil || req.Version < 13 {
			return nil
		}
		a.mu.Lock()
		defer a.mu.Unlock()
		if a.engine == nil {
			e, err := sdk.New()
			if err != nil {
				return nil
			}
			a.engine = e
		}
		return registration
	}
	a.mu.RLock()
	defer a.mu.RUnlock()
	if a.engine == nil {
		return nil
	}
	if method == "request.intercept_after" {
		return result{}
	}
	var q call
	if json.Unmarshal(data, &q) != nil {
		return nil
	}
	switch method {
	case before:
		if q.RequestID == "" {
			return reject(400)
		}
		path, ok := paths[q.SourceFormat]
		if !ok {
			return reject(415)
		}
		s, body, err := a.engine.Rewrite(context.Background(), path, q.Body)
		switch {
		case errors.Is(err, sdk.ErrTooLarge):
			return reject(413)
		case errors.Is(err, sdk.ErrInvalid):
			return reject(400)
		case errors.Is(err, sdk.ErrUnsupported):
			return reject(415)
		case err != nil:
			return reject(503)
		}
		if _, exists := a.sessions.LoadOrStore(q.RequestID, s); exists {
			s.Close()
			return reject(409)
		}
		return replacement(q.Body, body)
	case "request.complete":
		if s, ok := a.sessions.LoadAndDelete(q.RequestID); ok {
			s.(*sdk.Session).Close()
		}
		return result{}
	case "response.intercept_after", "response.intercept_stream_chunk":
		v, ok := a.sessions.Load(q.RequestID)
		if !ok || len(q.Body) == 0 {
			return result{}
		}
		s := v.(*sdk.Session)
		if method == "response.intercept_after" {
			return replacement(q.Body, s.RestoreJSON(q.Body))
		}
		return replacement(q.Body, s.RestoreChunk(q.Body))
	}
	return nil
}
func replacement(original, updated []byte) result {
	if bytes.Equal(original, updated) {
		return result{}
	}
	return result{Body: updated}
}
func reject(status int) result {
	return result{Terminate: true, StatusCode: status, ResponseBody: []byte(`{"error":{"message":"keycordon blocked request"}}`)}
}
