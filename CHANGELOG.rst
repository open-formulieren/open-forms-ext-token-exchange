=========
Changelog
=========

0.6.0 (29-12-2026)
==================

Feature and maintenance release.

* Reworked plugin behaviour to only replace ``auth`` for submissions meeting all
  criteria for token exchange.
* Fixed CI pipeline following Github's Ubuntu 26.04 rollout.
* Hardened CI builds.
* Address updated Ruff linter warnings.
* Fixed CI following the JSON-based cache and frontend toolchain updates in Open Forms.

0.5.0 (21-11-2025)
==================

* Fixed compatibility with Open Forms 3.3.x.
* Removed unused (testing) tools and code.
* Switched to Ruff from black + isort.
* Switched to Trusted Publishing to PyPI.
* Updated CI pipelines.

0.4.0 (08-11-2023)
==================

* Upgraded base image to bullseye
* Removed Docker files for CI and refactored so that we don't use Open Forms test images in CI.
* Added code coverage
* Added a label field to the token exchange configuration model

0.3.0 (24-11-2022)
==================

* Upgrade to Python 3.10
* Removed tox
