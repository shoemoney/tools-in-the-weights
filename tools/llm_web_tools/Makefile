PREFIX ?= $(HOME)/.local/bin
BINS    = fetch_trending web_search readit
GOFLAGS_BUILD = -trimpath -ldflags="-s -w"

.PHONY: build install clean test vet

build:
	@mkdir -p bin
	@for b in $(BINS); do go build $(GOFLAGS_BUILD) -o bin/$$b ./cmd/$$b || exit 1; done
	@echo "built: $(addprefix bin/,$(BINS))"

install: build
	@mkdir -p $(PREFIX)
	@for b in $(BINS); do install -m 0755 bin/$$b $(PREFIX)/$$b || exit 1; done
	@echo "installed to $(PREFIX)"

clean:
	rm -rf bin

test:
	go test ./...

vet:
	go vet ./...
