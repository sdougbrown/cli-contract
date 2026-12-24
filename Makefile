.PHONY: test verify vet test-go conformance conformance-go

test: test-go
conformance: conformance-go

conformance-go:
	go test . -run '^TestConformanceFixtures$$'

test-go:
	go test ./...

verify: vet test

vet:
	go vet ./...
