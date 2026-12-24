//go:build blood

package clicontract

import (
	"bytes"
	"context"
	"encoding/json"
	"os/exec"
	"reflect"
	"syscall"
	"testing"
	"time"
)

func TestBloodConformance(t *testing.T) {
	forEachFixture(t, func(t *testing.T, f conformanceFixture) {
		run := func(t *testing.T, action string, argv ...string) (int, string, string) {
			t.Helper()
			ctx, cancel := context.WithTimeout(t.Context(), 15*time.Second)
			defer cancel()
			cmd := exec.CommandContext(ctx, "./examples/blood/fixture", append([]string{string(f.Document), action}, argv...)...)
			var out, diag bytes.Buffer
			cmd.Stdout, cmd.Stderr = &out, &diag
			if err := cmd.Run(); err != nil && (cmd.ProcessState == nil || ctx.Err() != nil) {
				t.Fatal(err)
			}
			code := cmd.ProcessState.ExitCode()
			if status, ok := cmd.ProcessState.Sys().(syscall.WaitStatus); ok && status.Signaled() {
				code = 128 + int(status.Signal())
			}
			return code, out.String(), diag.String()
		}
		code, doc, diag := run(t, "document")
		if code != 0 {
			t.Fatalf("render: %d: %s", code, diag)
		}
		if err := validateDocument(t, json.RawMessage(doc)); err != nil {
			t.Fatal(err)
		}
		var got, want map[string]any
		if err := json.Unmarshal(f.Document, &want); err != nil {
			t.Fatal(err)
		}
		if err := json.Unmarshal([]byte(doc), &got); err != nil {
			t.Fatal(err)
		}
		if flags, ok := want["common_flags"].(map[string]any); ok && len(flags) == 0 {
			delete(want, "common_flags")
		}
		if want["handler_owned_signals"] != true && want["signals"] == nil {
			want["signals"] = map[string]any{"SIGINT": float64(130), "SIGTERM": float64(143)}
		}
		if !reflect.DeepEqual(got, want) {
			t.Fatalf("rendered document differs: %s", doc)
		}
		for _, c := range f.Cases {
			t.Run(c.ID, func(t *testing.T) {
				c.signal(t)
				code, out, diag := run(t, c.Signal, c.Argv...)
				if code != c.Expect.Exit {
					t.Fatalf("exit %d want %d: %s %s", code, c.Expect.Exit, out, diag)
				}
				assertClass(t, "stdout", out, c.Expect.Stdout)
				assertClass(t, "stderr", diag, c.Expect.Stderr)
			})
		}
	})
}
