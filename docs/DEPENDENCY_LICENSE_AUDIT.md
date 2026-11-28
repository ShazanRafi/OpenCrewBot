# Dependency and model license audit

Audit basis: installed locked JavaScript dependencies and the active Python environment on 26 November 2026. This is a repository compliance record, not legal advice. It does not replace checking provider terms or preserving notices in any redistributed package bundle.

## Results

- The upstream `LICENSE` is MIT and remains in the repository with attribution to Studio1 OSS.
- The locked Node dependency install passed pnpm's lockfile supply-chain policy check (876 entries). The installed tree contained 788 distinct package/version entries. Declared license metadata included MIT, ISC, Apache-2.0, BSD-2/3-Clause, 0BSD, BlueOak-1.0.0, CC0-1.0, CC-BY-4.0, MPL-2.0, Unlicense, Python-2.0, and permissive OR/AND expressions.
- One JavaScript package, `css-value@0.0.1`, omits a license field in `package.json`; its bundled README states MIT and includes the MIT notice. Retain that notice if redistributing the package.
- `@img/sharp-win32-x64@0.35.5` declares `Apache-2.0 AND LGPL-3.0-or-later`; it is an optional platform-specific dependency in the installed tree. Preserve its license files and review the LGPL terms if distributing the binary.
- The tree also includes `MPL-2.0` packages (`lightningcss`, `axe-core`) and `CC-BY-4.0` packages (`caniuse-lite`, `@promptbook/utils`). Preserve their bundled notices and attribution; comply with MPL source-disclosure terms if modifying MPL-covered source and distributing it.
- The active Python environment now contains 85 distributions; metadata showed permissive MIT, BSD, Apache, PSF, CNRI-Python, ISC, and Zlib/CC0 expressions. The single package without a license metadata field, `aiosqlite`, contains an MIT license file. Gemini-related packages include `google-auth` (Apache-2.0), `langchain-google-genai` (MIT), and `google-genai` (Apache-2.0). Direct workforce dependencies and versions are in `requirements.txt` and `docs/DEPENDENCIES_COSTS.md`.
- The workforce default is hosted Gemini 3.5 Flash-Lite, so no model weights are redistributed with this repository. Review Google's current Gemini API terms before commercial or redistributed use. Optional Qwen/Ollama deployments should check the license and notices for the exact model tag and quantization downloaded.

## Redistribution notes

The project does not vendor or bundle `node_modules`, the Python environment, or model weights in source control. Installing from the lockfile downloads third-party packages with their own notices. If a release bundles dependencies or a model, include required license texts and attributions, and review the exact versions and model artifact terms used in that release. Hosted services are governed by their providers' terms and are not covered by these package license findings.
