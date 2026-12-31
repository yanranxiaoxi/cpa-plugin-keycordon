// SPDX-License-Identifier: Apache-2.0
package main

/*
#include <stdint.h>
#include <stdlib.h>
typedef struct { void *ptr; size_t len; } buffer;
extern int kcCall(char*, uint8_t*, size_t, buffer*);
extern void kcFree(void*, size_t);
extern void kcShutdown(void);
typedef struct {
 uint32_t version;
 int (*call)(char*, uint8_t*, size_t, buffer*);
 void (*release)(void*, size_t);
 void (*shutdown)(void);
} pluginAPI;
static inline void setup(pluginAPI *p) {
 *p = (pluginAPI){1, kcCall, kcFree, kcShutdown};
}
*/
import "C"
import "unsafe"

func main() {}

//export cliproxy_plugin_init
func cliproxy_plugin_init(_ unsafe.Pointer, p *C.pluginAPI) C.int {
	if p == nil {
		return 1
	}
	C.setup(p)
	return 0
}

//export kcFree
func kcFree(ptr unsafe.Pointer, _ C.size_t) { C.free(ptr) }

//export kcShutdown
func kcShutdown() { plugin.shutdown() }

//export kcCall
func kcCall(method *C.char, data *C.uint8_t, n C.size_t, out *C.buffer) C.int {
	if out == nil || method == nil || (n != 0 && data == nil) || uint64(n) > uint64(^uint(0)>>1) {
		return 1
	}
	*out = C.buffer{}
	reply := plugin.rpc(C.GoString(method), unsafe.Slice((*byte)(unsafe.Pointer(data)), int(n)))
	out.ptr = C.CBytes(reply)
	out.len = C.size_t(len(reply))
	return 0
}
