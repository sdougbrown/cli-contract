package completion

import (
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"testing"

	cc "github.com/sdougbrown/cli-contract"
)

const fixture = `{
 "schema":"cli-contract/cli-schema/v1", "name":"tool", "version":"1.0",
 "common_flags":{"format":{"kind":"string","default":"","usage":"output format"}},
 "commands":{"store":{"use":"store","short":"user's [store]: \\ $(touch INJECTED)","url_positional":false,
 "flags":{"verbose":{"kind":"bool","default":false,"short":"v","usage":"verbose"}},
 "subcommands":{"send":{"use":"send [ARG...]","short":"send it","url_positional":false,
 "positionals":[{"name":"ARG","variadic":true}],"no_interspersed":true,
 "flags":{"mode":{"kind":"string","short":"m","default":"","usage":"user's [mode]: \\ $(touch INJECTED)"},
 "tag":{"kind":"repeat","default":[],"usage":"labels"}},
 "input_rules":[{"type":"requires","field":"mode","when":{"op":"in","field":"mode","values":["fast","two words","user's","$(touch INJECTED)"]}},
 {"type":"enabledWhen","field":"format","when":{"op":"eq","field":"format","value":"json"}}]}}}}
}`

func generate(t *testing.T, shell string) string {
	t.Helper()
	doc, err := cc.ParseSchemaDocument([]byte(fixture))
	if err != nil {
		t.Fatal(err)
	}
	script, err := Generate(doc, shell, "")
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(script, "__complete") {
		t.Fatal("dynamic completion")
	}
	path := filepath.Join(t.TempDir(), "_tool")
	if err := os.WriteFile(path, []byte(script), 0600); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestShells(t *testing.T) {
	for _, shell := range []string{"bash", "fish", "zsh"} {
		t.Run(shell, func(t *testing.T) {
			path := generate(t, shell)
			if _, err := exec.LookPath(shell); err != nil {
				t.Skipf("%s unavailable", shell)
			}
			if out, err := exec.Command(shell, "-n", path).CombinedOutput(); err != nil {
				t.Fatalf("%v: %s", err, out)
			}
			run := func(args ...string) string {
				cmd := exec.Command(shell, args...)
				cmd.Dir = filepath.Dir(path)
				out, err := cmd.CombinedOutput()
				if err != nil {
					t.Fatalf("%v: %s", err, out)
				}
				if _, err := os.Stat(filepath.Join(cmd.Dir, "INJECTED")); !os.IsNotExist(err) {
					t.Fatal("executed schema data")
				}
				return strings.TrimSuffix(string(out), "\n")
			}
			switch shell {
			case "fish":
				out := run("--no-config", "-c", `source ./_tool; complete -C 'tool store send --'`)
				if !strings.Contains(out, `user's [mode]: \ $(touch INJECTED)`) {
					t.Errorf("fish changed the literal flag description: %q", out)
				}
				for _, flag := range []string{"--mode", "--verbose", "--format"} {
					if !strings.Contains(out, flag+"\t") {
						t.Errorf("missing %s: %q", flag, out)
					}
				}
				if out := run("--no-config", "-c", `source ./_tool; complete -C 'tool store send --mode=f'`); out != "--mode=fast" {
					t.Errorf("choice: %q", out)
				}
			case "zsh":
				out := run("-f", "-c", `compdef() { fn=$1; }; source ./_tool; words=(tool store send ''); CURRENT=4; PREFIX=''; compadd() { printf '%s\n' "${candidates[@]}"; }; "$fn"`)
				if !strings.Contains(out, "--mode") {
					t.Fatalf("zsh candidates: %q", out)
				}
			case "bash":
				complete := func(words ...string) []string {
					out := run(append([]string{"--noprofile", "--norc", "-c", `source ./_tool; spec=$(complete -p tool); read -r _ _ fn _ <<< "$spec"; COMP_WORDS=(tool "$@"); COMP_CWORD=$#; "$fn"; printf '%s\n' "${COMPREPLY[@]}"`, "test"}, words...)...)
					if out == "" {
						return nil
					}
					return strings.Split(out, "\n")
				}
				for _, tc := range []struct {
					line string
					want []string
				}{
					{"st", []string{"store"}}, {"--v", []string{"--version"}}, {"help store ", []string{"send"}},
					{"--format store store -v s", []string{"send"}}, {"store send --mode=f", []string{"--mode=fast"}},
					{"store send --mode = t", []string{"two words"}}, {"store send -m u", []string{"user's"}},
					{"store send --format ", []string{"json"}}, {"store --format --", nil},
					{"store send --mode ", []string{"fast", "two words", "user's", "$(touch INJECTED)"}},
					{"store send --mode fast --m", nil}, {"store send --tag a --t", []string{"--tag"}},
					{"store send -- --", nil}, {"store send x --", nil}, {"store send --v", []string{"--verbose"}},
				} {
					if got := complete(strings.Split(tc.line, " ")...); !slices.Equal(got, tc.want) {
						t.Errorf("%q: got %q want %q", tc.line, got, tc.want)
					}
				}
			}
		})
	}
}

func TestUnsafeNames(t *testing.T) {
	for _, name := range []string{"", "--bad", "bad\ncommand", "$(touch file)", "*"} {
		if _, err := Generate(&cc.SchemaDocument{}, "zsh", name); err == nil {
			t.Errorf("accepted %q", name)
		}
	}
}
