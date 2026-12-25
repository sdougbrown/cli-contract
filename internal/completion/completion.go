// Package completion renders standalone shell completions from a v1 document.
package completion

import (
	"bytes"
	_ "embed"
	"fmt"
	"maps"
	"regexp"
	"slices"
	"strings"
	"text/template"
	"unicode"

	cc "github.com/sdougbrown/cli-contract"
)

//go:embed sh.tmpl
var sh string

//go:embed fish.tmpl
var fish string

// Names appear in shell patterns and the #compdef directive. Descriptions and
// values, in contrast, are always data, never shell expressions.
var token = regexp.MustCompile(`^[a-zA-Z0-9_][a-zA-Z0-9_.+-]*$`)

type option struct {
	Name, Short, Usage string
	TakesValue, Repeat bool
	Choices            []string
}
type child struct {
	Name, Description string
	ID                int
}
type node struct {
	ID             int
	Commands       []child
	Flags          []option
	NoInterspersed bool
	Positionals    []cc.Positional
}

type script struct {
	Name, Function, Shell string
	Nodes                 []*node
}

func choices(name string, rules []cc.Rule) []string {
	for _, r := range rules {
		e := r.When
		if r.Field != name || (r.Type != cc.RuleRequires && r.Type != cc.RuleEnabledWhen) || e == nil || e.Field != name {
			continue
		}
		values := e.Values
		switch e.Op {
		case cc.OpEq:
			values = []any{e.Value}
		case cc.OpIn:
		default:
			continue
		}
		var result []string
		for _, v := range values {
			switch v.(type) {
			case string, float64, bool, int, int64:
			default:
				continue
			}
			value := fmt.Sprint(v)
			if value != "" && strings.IndexFunc(value, unicode.IsControl) < 0 {
				result = append(result, value)
			}
		}
		return result
	}
	return nil
}

func (s *script) add(cmd cc.CommandSchema, inherited map[string]cc.FlagSchema) (int, error) {
	n := &node{ID: len(s.Nodes), NoInterspersed: cmd.NoInterspersed, Positionals: cmd.Positionals}
	s.Nodes = append(s.Nodes, n)
	flags := make(map[string]cc.FlagSchema)
	maps.Copy(flags, inherited)
	maps.Copy(flags, cmd.Flags)
	if n.ID == 0 {
		n.Commands = append(n.Commands, child{"help", "Show command help", 0})
	}
	for _, name := range slices.Sorted(maps.Keys(cmd.Subcommands)) {
		if !token.MatchString(name) {
			return 0, fmt.Errorf("unsupported command name %q", name)
		}
		sub := cmd.Subcommands[name]
		id, err := s.add(sub, flags)
		if err != nil {
			return 0, err
		}
		n.Commands = append(n.Commands, child{name, sub.Short, id})
	}
	if _, ok := flags["help"]; !ok {
		n.Flags = append(n.Flags, option{Name: "help", Short: "h", Usage: "Show help"})
	}
	for _, name := range slices.Sorted(maps.Keys(flags)) {
		f := flags[name]
		if !token.MatchString(name) || (f.Short != "" && (len(f.Short) != 1 || !token.MatchString(f.Short))) {
			return 0, fmt.Errorf("unsupported flag name or shorthand %q / %q", name, f.Short)
		}
		n.Flags = append(n.Flags, option{Name: name, Short: f.Short, Usage: f.Usage, TakesValue: f.Kind != "bool", Repeat: f.Kind == "repeat", Choices: choices(name, cmd.InputRules)})
	}
	return n.ID, nil
}

var templates = map[string]string{"bash": sh, "zsh": sh, "fish": fish}

func ValidateShell(shell string) error {
	if _, ok := templates[shell]; !ok {
		return fmt.Errorf("unsupported shell %q: choose %s", shell, strings.Join(slices.Sorted(maps.Keys(templates)), ", "))
	}
	return nil
}

func Generate(doc *cc.SchemaDocument, shell, name string) (string, error) {
	if err := ValidateShell(shell); err != nil {
		return "", err
	}
	if name == "" {
		name = doc.Name
	}
	if !token.MatchString(name) {
		return "", fmt.Errorf("invalid or missing executable name %q; use --name", name)
	}
	s := script{Name: name, Shell: shell, Function: fmt.Sprintf("_cli_contract_%x", name)}
	_, err := s.add(cc.CommandSchema{Subcommands: doc.Commands}, doc.CommonFlags)
	if err != nil {
		return "", err
	}
	if _, exists := doc.CommonFlags["version"]; doc.Version != "" && !exists {
		s.Nodes[0].Flags = append(s.Nodes[0].Flags, option{Name: "version", Usage: "Show version"})
	}
	source := templates[shell]
	quote := func(v string) string {
		v = strings.Map(func(r rune) rune {
			if unicode.IsControl(r) {
				return ' '
			}
			return r
		}, v)
		if shell == "fish" {
			v = strings.ReplaceAll(v, `\`, `\\`)
		}
		return "'" + strings.ReplaceAll(v, "'", `'\''`) + "'"
	}
	t, err := template.New(shell).Funcs(template.FuncMap{"q": quote}).Parse(source)
	if err != nil {
		return "", err
	}
	var buf bytes.Buffer
	if err := t.Execute(&buf, s); err != nil {
		return "", err
	}
	return buf.String(), nil
}
