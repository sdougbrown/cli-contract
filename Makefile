.PHONY: test verify vet test-go conformance conformance-go

test: test-go test-python
conformance: conformance-go conformance-python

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
