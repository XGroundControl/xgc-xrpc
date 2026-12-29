package httpx

import (
	"bufio"
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

func TestCPPEventStreamInterop(t *testing.T) {
	binary := os.Getenv("XGC2_XRPC_EVENTS_INTEROP_SERVER")
	if binary == "" {
		t.Skip("build the C++ event peer and set XGC2_XRPC_EVENTS_INTEROP_SERVER")
	}
	// t.TempDir() can exceed the Unix socket pathname limit on long test paths.
	dir, err := os.MkdirTemp("", "xrpc-ev-")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(dir) })
	sock := filepath.Join(dir, "service.sock")
	ctx, cancel := context.WithTimeout(t.Context(), 10*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, binary, sock)
	input, err := cmd.StdinPipe()
	if err != nil {
		t.Fatal(err)
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err = cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer func() {
		input.Close()
		if err := cmd.Wait(); err != nil {
			t.Error(err)
		}
	}()
	line, err := bufio.NewReader(output).ReadString('\n')
	if err != nil || line != "READY\n" {
		t.Fatalf("C++ peer start: %q, %v", line, err)
	}
	events, err := SubscribeEvents(ctx, nil, httpRef("unix", sock), "/events", "expired")
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []Event{{Type: EventReset, Data: []byte("{}")}, {ID: "one", Type: "snapshot", Data: []byte("{\n\"n\":1}")}, {ID: "two", Type: "snapshot", Data: []byte("{\"n\":2}")}} {
		got := next(t, events)
		if got.Err != nil || got.Type != want.Type || got.ID != want.ID || string(got.Data) != string(want.Data) {
			t.Fatalf("C++ event %+v, expected %+v", got, want)
		}
	}
}
