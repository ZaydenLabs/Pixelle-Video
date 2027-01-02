# Pixelle-Video — Zayden Labs Edition for Windows

This index supplements the original notices. Keep the accompanying license files, copyright statements and disclaimers. The terms for each work apply separately. No endorsement is implied.

## Application

[Pixelle-Video](https://github.com/ATH-MaaS/Pixelle-Video) by Pixelle.AI and upstream contributors. Copyright (C) 2025 AIDC-AI. See `Pixelle-Video/LICENSE` and `Pixelle-Video/NOTICE` for the Apache License 2.0 and original attributions. [Zayden Labs](https://github.com/ZaydenLabs/Pixelle-Video) maintains this independent fork with agent providers, templates, UI and portable packaging changes. Packaging omits a credential default from the distributed copy of `api_services/image_processor.py`. Upstream's historical component list is supplemented by the installed versions below.

## Runtime and libraries

- CPython Embedded 3.14.11 x64. See `python/LICENSE.txt` including **Additional Conditions for this Windows binary build**. The packaging changes the import path file, enables site processing and adds application dependencies. The interpreter binaries are supplied unchanged. See [PSF licensing](https://docs.python.org/3.14/license.html) and [Windows embedding](https://docs.python.org/3.14/using/windows.html#the-embeddable-package).
- Standalone VC++ runtime DLLs are excluded. Zayden Labs restored the system MSVCP140.dll import name in the staged NumPy, pandas and PyArrow binaries. See Windows-terms.txt for the CPython Windows binary conditions, which still apply to linked code. Microsoft Distributable Code is subject to the Windows terms in that file and the applicable [Microsoft distribution terms](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files). This index grants no additional rights in Microsoft components.
- Additional native library material under `notices/` includes OpenSSL 3.5.10, libffi 3.4.4, Expat, [LibTomMath from Tcl 9.0.5](https://github.com/tcltk/tcl/blob/core-9-0-5/libtommath/LICENSE), liblzma from XZ 5.2.5, mpdecimal 4.0.0 and zlib-ng 2.2.5. See the [CPython build definitions](https://github.com/python/cpython/blob/v3.14.11/PCbuild/python.props) and [SQLite public domain statement](https://www.sqlite.org/copyright.html).
- See `python/Lib/site-packages` for individual packages, their metadata and licenses. Retain the license and source notices in each directory, including those under win32, pythonwin, win32com and adodbapi. The portable copy omits the imageio-ffmpeg executable, selected test fixtures, generated launchers and bytecode.

### Additional published notices

| Component | Files under notices/ | Original source |
|---|---|---|
| Loguru 0.7.3 | loguru-0.7.3-LICENSE.txt | [MIT](https://github.com/Delgan/loguru/blob/0.7.3/LICENSE) |
| py-key-value-aio and py-key-value-shared 0.3.0 | py-key-value-0.3.0-LICENSE.txt | [Shared Apache 2.0 license](https://github.com/strawgate/py-key-value/blob/0.3.0/LICENSE) |
| Apache Arrow / PyArrow 23.0.0 | pyarrow-23.0.0-LICENSE.txt and pyarrow-23.0.0-NOTICE.txt | [License and incorporated works](https://github.com/apache/arrow/blob/apache-arrow-23.0.0/LICENSE.txt), [NOTICE](https://github.com/apache/arrow/blob/apache-arrow-23.0.0/NOTICE.txt) |
| Streamlit 1.53.1 | streamlit-1.53.1-LICENSE.txt and streamlit-1.53.1-NOTICES.txt | [License](https://github.com/streamlit/streamlit/blob/1.53.1/LICENSE), [frontend notices](https://github.com/streamlit/streamlit/blob/1.53.1/NOTICES) |

The Streamlit supplements include its [asset licenses](https://github.com/streamlit/streamlit/tree/1.53.1/frontend/app/src/assets) for Adobe Source Code, Source Sans, Source Serif, Material Icons and Open Iconic and [vendor licenses](https://github.com/streamlit/streamlit/tree/1.53.1/frontend/lib/src/vendor) for fzy.js and React Bootstrap. [Material Symbols](https://developers.google.com/fonts/docs/material_symbols) are Apache 2.0. See the Adobe notices for reserved font names. `katex-fonts.txt` contains the bundled KaTeX TTF copyright and reserved-name statements and SIL OFL 1.1. Keep the font terms separate from the KaTeX code license.

[Playwright 1.58.0](https://github.com/microsoft/playwright/tree/v1.58.0) includes Node 24.13.0 and other components. See `playwright/driver/LICENSE` and `playwright/driver/package/{LICENSE,NOTICE,ThirdPartyNotices.txt}` under site-packages. [Codicons](https://github.com/microsoft/vscode-codicons) by Microsoft and contributors are included unchanged from [Playwright's copy](https://github.com/microsoft/playwright/tree/v1.58.0/packages/web/src/third_party/vscode). See `codicons-LICENSE.txt` ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) and `codicons-LICENSE-CODE.txt` for code.

### Source availability

The Python source modules are installed under site-packages. Keep them replaceable. See the matching source distributions of [edge-tts 7.4.3](https://pypi.org/project/edge-tts/7.4.3/#files) (LGPLv3 and MIT), [certifi 2026.1.4](https://pypi.org/project/certifi/2026.1.4/#files) and [tqdm 4.67.1](https://pypi.org/project/tqdm/4.67.1/#files) (MPL 2.0 covered files and other terms as specified). Preserve the accompanying LGPL and GPL texts and the rights to modify, replace and debug modifications under the relevant licenses.

## Downloads outside the ZIP

Setup requests permission to obtain [Gyan FFmpeg 9.1 Essentials](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) from GitHub and [Chrome Headless Shell 145.0.7632.6](https://googlechromelabs.github.io/chrome-for-testing/145.0.7632.6.json) from Google. See [Gyan build terms](https://www.gyan.dev/ffmpeg/builds/), [Google terms](https://policies.google.com/terms?hl=en) and [Chrome additional terms](https://www.google.com/chrome/terms/). Use trusted content only. These services receive download requests. Installed tools retain their own licenses including `tools/ffmpeg/LICENSE` and `LICENSE.headless_shell` under `tools/playwright`. Keep installed tools, caches and private configuration out of shared ZIPs. Online services, remote resources and user-supplied assets have separate terms.
