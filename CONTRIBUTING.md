# Contributing

Report bugs, ask questions, and suggest improvements through GitHub issues.
Please do not report security vulnerabilities in public issues; follow
[SECURITY.md](SECURITY.md) instead.

Contributors with permission to create a branch in this repository can propose
changes through a pull request against `main`. If you don't have that permission,
open an issue to discuss your contribution with the maintainers.

1. Create a branch in this repository and make a focused change.
2. Follow the relevant lab instructions and [supply chain rules](docs/supply-chain.md).
   Use synthetic data, and never commit credentials or local `.env` files.
3. Run the checks relevant to your change. For documentation site changes, see
   the [site instructions](website/README.md). Before opening a pull request, run
   `python .github/scripts/check_deps.py`.
4. Open a pull request against `main` describing your change and the checks you ran.
   Address review feedback and the required checks before merging.

## Contributor License Agreement

All contributions are subject to Microsoft's
[Contributor License Agreement](https://cla.opensource.microsoft.com/).

## Code of conduct

All contributors must follow the
[Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
