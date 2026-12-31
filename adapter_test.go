// SPDX-License-Identifier: Apache-2.0
package main

import (
	"bytes"
	"encoding/json"
	"testing"
)

func TestABI(t *testing.T) {
	a := new(adapter)
	defer a.shutdown()
	if !bytes.Contains(a.rpc("plugin.register", []byte(`{"schema_version":12}`)), []byte(`"ok":false`)) {
		t.Fatal("unsupported version accepted")
	}
	if !bytes.Contains(a.rpc("plugin.register", []byte(`{"schema_version":16}`)), []byte(`"request_interceptor":true`)) {
		t.Fatal("registration failed")
	}
	invoke := func(method string, q call) result {
		b, _ := json.Marshal(q)
		var r struct {
			OK     bool
			Result result
		}
		if err := json.Unmarshal(a.rpc(method, b), &r); err != nil || !r.OK {
			t.Fatalf("bad reply: %v", err)
		}
		return r.Result
	}
	for format := range paths {
		q := call{RequestID: format, SourceFormat: format, Body: []byte(`{}`)}
		if r := invoke(before, q); r.Terminate {
			t.Fatalf("%s: %d", format, r.StatusCode)
		}
		if r := invoke(before, q); !r.Terminate || r.StatusCode != 409 {
			t.Fatal("duplicate ID")
		}
		invoke("request.complete", q)
		if _, ok := a.sessions.Load(format); ok {
			t.Fatal("not released")
		}
	}
	if r := invoke(before, call{RequestID: "a", SourceFormat: "unknown"}); !r.Terminate || r.StatusCode != 415 {
		t.Fatal("unknown format")
	}
	if r := invoke(before, call{RequestID: "a", SourceFormat: "openai", Body: []byte(`{`)}); !r.Terminate || r.StatusCode != 400 {
		t.Fatal("bad JSON")
	}
	a.shutdown()
	if r := invoke(before, call{}); !r.Terminate || r.StatusCode != 503 {
		t.Fatal("inactive adapter")
	}
}
