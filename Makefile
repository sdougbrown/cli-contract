.PHONY: test verify vet test-go conformance conformance-go

test: test-go test-python test-typescript
conformance: conformance-go conformance-python conformance-typescript

.PHONY: test-typescript conformance-typescript
test-typescript:
	cd typescript && npm test
	go run ./cmd/cli-contract check ./examples/typescript/demo.mjs

conformance-typescript:
	cd typescript && npm run build && node --test tests/conformance.mjs

.PHONY: test-python conformance-python
test-python:
	python -m pytest -q python/tests
	go run ./cmd/cli-contract check ./examples/python/demo

conformance-python:
	python -m pytest -q python/tests/test_conformance.py

conformance-go:
	go test . -run '^TestConformanceFixtures$$'

test-go:
	go test ./...

verify: vet test

vet:
	go vet ./...
