PYTHON ?= python3
VERSION ?= preview

.PHONY: setup generate check build

setup:
	$(PYTHON) -m pip install -r requirements-dev.txt
	$(PYTHON) scripts/install_klfc.py

generate:
	$(PYTHON) scripts/generate.py --png

check:
	$(PYTHON) scripts/generate.py --check
	$(PYTHON) -m unittest discover -s tests -v

build: check
	$(PYTHON) scripts/build.py --version "$(VERSION)"
	$(PYTHON) scripts/verify_build.py --version "$(VERSION)"
