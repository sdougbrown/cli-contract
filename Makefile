.PHONY: test verify vet test-go conformance conformance-go

test: test-go test-python test-typescript test-blood
conformance: conformance-go conformance-python conformance-typescript conformance-blood

.PHONY: test-blood conformance-blood
test-blood: conformance-blood
	blood test
	blood check
	blood lint
	blood build demo.main --dev -o examples/blood/demo
	go run ./cmd/cli-contract check ./examples/blood/demo

conformance-blood:
	blood pkg fetch
	blood build fixture.main --dev -o examples/blood/fixture
	go test -count=1 -tags blood . -run '^TestBloodConformance$$'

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

verify: vet test test-release

.PHONY: test-release release-go release-blood release-python release-typescript
test-release:
	python3 scripts/test_release.py

release-go release-blood release-python release-typescript:
	python3 scripts/release.py $(@:release-%=%)

vet:
	go vet ./...
