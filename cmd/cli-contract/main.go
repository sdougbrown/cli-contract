// Command cli-contract checks a CLI against the cli-contract specification.
//
//	cli-contract check <target...> [--schema-file <path>]
//	cli-contract completion <shell> [target...] [--schema-file <path>]
//	cli-contract schema
//
// The checker reads the target's schema document, derives the cases the
// declared surface implies, and runs them against the binary as a black box.
// Exit 0 means every case passed, 1 means at least one failed, and 2 means the
// check could not run. A check that could not run still separates the two
// causes in its error envelope: a malformed invocation reports usage, while a
// target that failed or hung is an operational failure.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"

	"github.com/sdougbrown/cli-contract"
	"github.com/sdougbrown/cli-contract/internal/check"
	"github.com/sdougbrown/cli-contract/internal/completion"
	"github.com/sdougbrown/cli-contract/internal/envelope"
)

// version is the checker's own version line; release builds set it.
var version = "dev"

func main() {
	os.Exit(clicontract.Run(app(), adapter{}, os.Args[1:], os.Stdout, os.Stderr))
}

// adapter writes the report as one JSON value and maps a failed check to the
// operational exit code, so a conformance failure is distinguishable from a
// check that never ran.
type adapter struct{}

func (adapter) ErrorResult(command string, err error) any {
	// A caller mistake is the only usage class. A target that failed or hung
	// is not the caller's fault and keeps the internal default.
	code := "internal"
	var target *check.TargetError
	var usage *clicontract.UsageError
	switch {
	case errors.As(err, &target):
		// A broken or hanging target is an operational failure; the internal
		// default is the honest class.
	case errors.As(err, &usage):
		code = "usage"
	}
	return envelope.Error(command, code, err)
}

func (adapter) Write(w io.Writer, result any) error {
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	return enc.Encode(result)
}

func (adapter) ExitCode(inv clicontract.Invocation, result any, handlerErr error) int {
	if handlerErr != nil {
		// A handler failure means the check never produced a verdict: a caller
		// mistake and a broken target alike exit 2. Only a completed run can
		// fail a case (1).
		return 2
	}
	report, ok := result.(check.Report)
	if ok && !report.OK {
		return clicontract.ExitOperational
	}
	return clicontract.ExitOK
}

func (adapter) Deadline(ctx context.Context, inv clicontract.Invocation) (context.Context, context.CancelFunc) {
	return ctx, func() {}
}

func (adapter) BeforeHandler(inv clicontract.Invocation, stderr io.Writer) {}

func (adapter) Validate(inv clicontract.Invocation) error { return nil }

// classifyCheckError decides whose failure stopped the check. A target-side
// failure keeps its own type so the adapter can report a broken target;
// anything else is the caller's own input — an unreadable --schema-file or a
// document the caller supplied that does not parse — and is a usage error.
func classifyCheckError(err error) error {
	var target *check.TargetError
	if errors.As(err, &target) {
		return err
	}
	return &clicontract.UsageError{Message: err.Error()}
}

func app() *clicontract.App {
	var self *clicontract.App
	schemaFlags := []clicontract.Flag{
		{Name: "schema-file", Kind: clicontract.String, Usage: "read the schema document from a file instead of running the target's schema command"},
		{Name: "schema-command", Kind: clicontract.String, Usage: "command that prints the schema document", Default: "schema"},
	}
	self = &clicontract.App{
		Name:      "cli-contract",
		Version:   version,
		RootShort: "check a CLI against the cli-contract specification",
		Commands: []*clicontract.Command{
			{
				Name:        "check",
				Short:       "run the conformance cases a CLI's schema document implies",
				Positionals: []clicontract.Positional{{Name: "TARGET", Required: true, Variadic: true}},
				Flags:       schemaFlags,
				Output:      clicontract.Output{Mode: clicontract.OutputJSON, SuccessExitCodes: []int{0}},
				Handle: func(ctx context.Context, inv clicontract.Invocation, _ io.Writer) (any, error) {
					target := inv.Args
					doc, err := check.LoadDocument(ctx, target, inv.Flags["schema-file"], inv.Flags["schema-command"])
					if err != nil {
						return nil, classifyCheckError(err)
					}
					results, err := check.Run(ctx, target, check.Derive(doc))
					if err != nil {
						return nil, classifyCheckError(err)
					}
					return check.Report{
						Target: target,
						Schema: doc.Schema,
						OK:     check.AllOK(results),
						Cases:  results,
					}, nil
				},
			},
			{
				Name:        "completion",
				Short:       "generate static shell completions for bash, zsh or fish",
				Positionals: []clicontract.Positional{{Name: "SHELL", Required: true}, {Name: "TARGET", Variadic: true}},
				Flags:       append(schemaFlags, clicontract.Flag{Name: "name", Kind: clicontract.String, Usage: "executable name to complete (default: schema name)"}),
				Output:      clicontract.Output{Mode: clicontract.OutputRaw, SuccessExitCodes: []int{0}},
				Raw: func(ctx context.Context, inv clicontract.Invocation, stdout io.Writer) error {
					shell := inv.Args[0]
					if shell != "bash" && shell != "zsh" && shell != "fish" {
						return clicontract.UsageErrorf("unsupported shell %q: choose bash, zsh or fish", shell)
					}
					if len(inv.Args) == 1 && inv.Flags["schema-file"] == "" {
						return clicontract.UsageErrorf("provide a target or --schema-file")
					}
					doc, err := check.LoadDocument(ctx, inv.Args[1:], inv.Flags["schema-file"], inv.Flags["schema-command"])
					if err != nil {
						return classifyCheckError(err)
					}
					body, err := completion.Generate(doc, shell, inv.Flags["name"])
					if err != nil {
						return clicontract.UsageErrorf("%v", err)
					}
					_, err = io.WriteString(stdout, body)
					return err
				},
			},
			{
				Name:  "schema",
				Short: "print this tool's schema document",
				Raw: func(ctx context.Context, inv clicontract.Invocation, stdout io.Writer) error {
					enc := json.NewEncoder(stdout)
					enc.SetIndent("", "  ")
					doc, err := self.SchemaDocument()
					if err != nil {
						return err
					}
					return enc.Encode(doc)
				},
				Output: clicontract.Output{Mode: clicontract.OutputRaw, SuccessExitCodes: []int{0}},
			},
		},
	}
	return self
}
