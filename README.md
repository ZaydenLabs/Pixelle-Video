# Pixelle-Video — Zayden Labs Edition

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Python 3.11 or newer](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![CLI integrations tested on Windows 11](https://img.shields.io/badge/CLI%20tested-Windows%2011-0078D4)](#quick-start)
[![Upstream: ATH-MaaS/Pixelle-Video](https://img.shields.io/badge/upstream-ATH--MaaS%2FPixelle--Video-555)](https://github.com/ATH-MaaS/Pixelle-Video)

Turn a topic or script into a narrated MP4. This fork adds three CLI text providers and native Codex image generation to Pixelle-Video. Choose separate providers for narration and illustrations, then review each scene before rendering.

> **Credit to [the original Pixelle-Video project](https://github.com/ATH-MaaS/Pixelle-Video).** The upstream authors and [contributors](https://github.com/ATH-MaaS/Pixelle-Video/graphs/contributors) built the video engine, architecture, and original workflows. The project credits **Pixelle.AI** as author and **AIDC-AI** as copyright holder.
>
> This edition is independently maintained by Zayden Labs and is not officially affiliated with the upstream project.

**Start here** · [Install on Windows](#quick-start) · [Make a five-scene video](#generate-your-first-video) · [Resume a saved plan](#resume-a-saved-plan)

## Contents

- [What's new](#whats-new-in-the-zayden-labs-edition)
- [How it works](#how-it-works) and [supported providers](#supported-providers)
- [Quick start](#quick-start), [CLI compatibility](#cli-compatibility), and [your first video](#generate-your-first-video)
- [Costs, limitations, and privacy](#costs-limitations-and-privacy)
- [Troubleshooting](#troubleshooting)
- [Original project and acknowledgments](#original-project-and-acknowledgments)
- [Documentation](#documentation) · [Contributing and reporting issues](#contributing-and-reporting-issues) · [License](#license)

## What's new in the Zayden Labs edition

Choose **Codex CLI**, **GitHub Copilot CLI**, or **Antigravity CLI** in the WebUI to write narration, titles, and visual prompts. For illustrated videos, choose **Codex Image Generation** separately. These integrations use your existing CLI sign-ins without requiring separate text or image API keys.

<img src="docs/assets/zayden/text-providers.png" width="689" alt="LLM provider menu with OpenAI Compatible API, Codex CLI, GitHub Copilot CLI, and Antigravity CLI selected">

In **Quick Create**, you can save a plan, inspect its prompts, and generate only missing images. If scene three needs work, regenerate that scene or upload a replacement. A failed render does not require another round of image generation.

| Capability | Upstream at [`848b054`](https://github.com/ATH-MaaS/Pixelle-Video/commit/848b054e4fae40dabc62ec58e960b573e83793ac) | Zayden Labs edition |
|---|---|---|
| Text generation | OpenAI-compatible endpoints, including Ollama | Same endpoints plus three CLI providers |
| Image and video sources | Commercial media APIs, ComfyUI, RunningHub, and user media | Same choices plus native Codex still images |
| Scene review | Custom Media and existing production workflows | Adds saved Codex plans, image reuse, per-scene regeneration, and manual replacement |
| Presentation | HTML storyboard templates and the Streamlit WebUI | Adds branded landscape, portrait, and square templates and fixes Quick Create scrolling over number fields |

<details>
<summary>See the original Pixelle-Video WebUI layout</summary>

![Upstream WebUI showing the script, style, and output columns](resources/webui_en.png)

This upstream screenshot shows the three-column layout. The CLI controls described below are additions in this fork.

</details>

## How it works

```mermaid
flowchart TD
    A["Topic or script"] --> B["Selected text provider"]
    B --> C["Narration and title"]
    C --> D["Visual prompts for generated media"]
    D --> E{"Selected media source"}
    E --> F["Still images from Codex or an image workflow"]
    E --> G["Video clips from a video workflow"]
    C --> H["Voice synthesis"]
    F --> I["Pixelle-Video storyboard and composition"]
    G --> I
    H --> I
    J["User-provided media"] --> I
    I --> K["Template rendering and FFmpeg encoding"]
    K --> L["Final MP4"]
```

The diagram shows the main inputs to composition. A fixed script can supply narration directly. Static templates skip visual prompts and media generation. In the Codex image workflow, you approve the images before the original Standard pipeline synthesizes speech and renders the video.

## Supported providers

The columns describe what Pixelle-Video exposes. **Video** means generating moving clips. Pixelle-Video can also assemble a final MP4 from still images and narration.

| Provider or source | Text | Images | Video | Authentication and requirements |
|---|:---:|:---:|:---:|---|
| OpenAI Compatible API | Yes | — | — | Base URL, model, and API key field. Local Ollama does not require a commercial key. |
| OpenAI Codex CLI | Yes | — | — | Local CLI signed in with ChatGPT. No separate API key. |
| GitHub Copilot CLI | Yes | — | — | Local CLI signed in to a GitHub account with Copilot access. No separate API key. |
| Google Antigravity CLI | Yes | — | — | Local `agy` sign-in and model access. No separate API key. |
| Codex Image Generation | — | Yes | — | Codex CLI, ChatGPT sign-in, and access to native image generation. No separate image API key. |
| Commercial media APIs | — | Yes | Yes | Provider credentials, such as an API key or Kling access and secret keys. Examples include GPT Image, Seedream, Wan, Seedance, and Kling. Capabilities vary by model. |
| Self-hosted ComfyUI | — | Yes | Yes | Running server, URL, compatible workflows, models, and nodes. Authentication depends on the server. |
| RunningHub | — | Yes | Yes | RunningHub API key, workflow access, and sufficient account balance or allowance. |

The CLI entries are **text-only** except for the separate Codex image adapter. You can pair any supported text provider with it. Selecting a CLI does not configure commercial media services.

## Quick start

These instructions target **Windows 11 and PowerShell**. The CLI adapters require Windows process isolation. The upstream project has separate installation guidance for other workflows.

### 1. Prepare your workstation

- Install [Git](https://git-scm.com/downloads/win) and [uv](https://docs.astral.sh/uv/getting-started/installation/). The project requires **Python 3.11 or newer**. The tested environment used Python 3.14.5.
- Install a [Windows build of FFmpeg](https://www.ffmpeg.org/download.html) with both `ffmpeg` and `ffprobe` on your `PATH`.
- Install only the AI tools you intend to use. The [five-scene example](#generate-your-first-video) uses **Antigravity and Codex**. It does not require Copilot, Ollama, ComfyUI, RunningHub, or a local diffusion model.

```powershell
git --version
uv --version
ffmpeg -version
ffprobe -version
```

### 2. Clone and install

```powershell
git clone https://github.com/ZaydenLabs/Pixelle-Video.git
cd Pixelle-Video
uv sync --locked
uv run --no-sync python -m playwright install chromium
```

`uv sync` prepares the project environment in `.venv`. [Playwright](https://playwright.dev/python/docs/browsers) uses its Chromium build to render HTML templates. Run the remaining commands from the repository root.

### 3. Set up your CLI providers

Install just the CLIs you plan to use and sign in under the Windows account that runs the WebUI. The versions below were tested on Windows 11. Newer releases can pass the [compatibility checks](#cli-compatibility).

| Official guide | Tested CLI version | Check your setup |
|---|---|---|
| [OpenAI Codex CLI](https://developers.openai.com/codex/cli/) | 0.180.0 | `codex --version` and `codex login status`. Use `codex login` for ChatGPT sign-in. |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli) | 1.0.129 | `copilot --version`. Open `copilot` and follow the sign-in prompts. |
| [Google Antigravity CLI](https://antigravity.google/docs/cli/getting-started/) | 1.6.6 | `agy --version`, `agy login --status`, and `agy models`. Use `agy login` if needed. |

#### CLI compatibility

Select a provider in the WebUI to see the detected version and local check result. These checks send no prompts. The app repeats them before each request.

| Status | What it means |
|---|---|
| **Tested** | The version matches the table and passes local checks. Sign-in and access to the selected model or image tool are still required. |
| **Unverified** | A newer stable release in the same major version passes local checks. You can use it, but end-to-end behavior on that release is unconfirmed. |
| **Incompatible** | The app blocks older releases, different major versions, unrecognized version strings, and CLIs that fail a required check. Repair the installation or use the tested release. |

Pixelle-Video checks the CLI's version and help output for the required security options and response formats. Codex also reports its effective feature settings. Image checks depend on the selected transport, and **exec** requires the signed `codex-code-mode-host.exe` beside `codex.exe`. Passing these checks does not guarantee that a future CLI will return the expected response.

<details>
<summary>How Pixelle-Video finds the Windows executables</summary>

The app checks approved installation locations, verifies the Windows publisher signature and product identity, and runs the native executable directly. A shell wrapper or an arbitrary executable on `PATH` is insufficient.

| CLI | Installation found on the tested machine | Additional layouts recognized by the code, tested with mocks only |
|---|---|---|
| Codex | `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin` linked to an x64 standalone release | Standalone `current\bin` and native Windows x64 npm packages |
| Copilot | Per-user `%LOCALAPPDATA%\GitHubCopilotCLI` | Native Windows x64 npm packages |
| Antigravity | Per-user `%LOCALAPPDATA%\agy\bin` | `%LOCALAPPDATA%\Programs\agy\bin` or `%USERPROFILE%\.local\bin` when listed on `PATH` |

For npm, discovery checks for the native package under `%APPDATA%\npm\node_modules`, directly or nested under the CLI package. See the [executable discovery rules](pixelle_video/services/llm_providers/cli_install.py) for the exact layouts.

</details>

### 4. Start the local WebUI

```powershell
uv run --no-sync python -m streamlit run web/app.py --server.address 127.0.0.1 --server.port 8501
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501). Keep the terminal open. The explicit loopback address is required for CLI providers. Use the language selector at the top to switch to English.

## Generate your first video

This walkthrough uses five AI-generated stills, an English Edge TTS voice, and a 1920×1080 template. Check your account allowances before generating images.

> Explain why modern AI data centers consume so much electricity in five engaging scenes.

1. **Save the text provider.** Open **System Configuration (Required) → Large Language Model → LLM provider** and select **Antigravity CLI**. Leave the model blank for the CLI default or enter an ID from `agy models`. Choose a timeout and click **Save Configuration**. You can leave commercial API settings blank.
2. **Open Quick Create.** Leave **Batch Generation Mode** off and choose **AI Creation** in the left column.
3. **Enter the topic.** Paste the example into **Text Input** and set the slider below the optional title to **Scenes: 5**.
4. **Pick the layout.** In the middle column, go to **Storyboard Template → Generate Images → Template Gallery → Landscape 1920×1080**. Click **Check** on `image_zayden.html`. Confirm **Current Template** and the video size. Under **Custom Parameters**, keep `brand` set to `Zayden Labs` or enter your channel name.
5. **Choose the voice.** Under **Voiceover → Synthesis Mode**, choose **Local Synthesis**. In **Voice Selection**, select `en-US-GuyNeural`. This option uses Edge TTS over the network.
6. **Configure illustrations.** Under **Image Generation → Generation source**, select **Codex Image Generation**. In **Codex CLI**, choose **exec · workspace-write**. Set **Maximum images per job** to at least 5, optionally enter a **Global visual style**, then click **Save image settings**. The default transport is **app-server · read-only**. Choose **exec** explicitly for this walkthrough.

| Configure Codex for five landscape images | Review scene 1 of the saved data center plan after generation |
|---|---|
| ![Codex Image Generation settings for 16:9 images using exec, a five-image limit, and a shared visual style](docs/assets/zayden/codex-images.png) | ![Saved plan with five completed scenes, the first narration and visual prompt, and a laptop and server hall illustration](docs/assets/zayden/scene-review.png) |

7. **Prepare the plan.** In the right column, click **Prepare new plan · text LLM only**. This uses the text provider for planning and makes no image requests.
8. **Review the plan.** Note the task ID under **Open saved plan by task ID**. Use **Scene** to inspect each narration and image prompt. Check technical claims and visual accuracy before spending image quota.
9. **Generate the illustrations.** Check **Images needed / total**, then click **Generate missing images**. The adapter requests one image per missing scene, sequentially. **Cancel image generation** stops the current submission.
10. **Review each image.** Select a scene and use **Generate again for scene** to request a replacement. Alternatively, upload a PNG, JPEG, or WebP under **Manual image for this scene** and click **Use uploaded image · keep previous file**.
11. **Render the video.** Once every scene has a valid image, click **Render saved images · no image requests**. The app synthesizes narration, composes frames, and encodes the MP4.
12. **Find your video.** Watch the preview or open `output/<task_id>/final.mp4`. Keep the task folder if you want to render again.

### Resume a saved plan

Return to **Quick Create → Generate Images → Codex Image Generation** and use **Open saved plan by task ID**. Each task stores its plan in `codex-images.json` alongside original and fitted images. The app checks file hashes and scene fingerprints before reusing them.

- **If rendering failed**, reopen the same task and render again once the underlying issue is fixed.
- **If generation stopped**, check the pending count. Generate missing images or regenerate individually when the app flags an interrupted scene.
- **If the script, voice, template, style, or transport needs to change**, prepare a new plan. Editing the form does not rewrite a saved plan.

## Costs, limitations, and privacy

- CLI sign-in uses your provider account. Requests can consume subscription quotas, AI credits, or other allowances. The Copilot and Antigravity connection tests each send a request. Text token counts alone do not measure image costs.
- A locally installed CLI can send prompts and other context to a remote service. [Edge TTS](https://github.com/rany2/edge-tts) sends narration for speech synthesis. Commercial media services can bill separately.
- Native image generation requires a supported Codex account and model. It is available here for single-video Quick Create jobs with Edge TTS and an image template. It produces stills. Choose a video workflow if you need generated motion.
- Review the script, imagery, factual claims, and rights to your assets before publishing.
- Protect `config.yaml`, local CLI credentials, and task folders. Plans contain narration and prompts. Do not publish secrets or expose this local WebUI directly to the internet.

## Troubleshooting

| Symptom | What to check |
|---|---|
| CLI works in a terminal but is missing in the WebUI | Run `Get-Command -All codex` (substitute `copilot` or `agy`) to spot wrappers or multiple installs. Check the [supported layouts](#cli-compatibility) and repair the official installation if the signature, executable, or helper check fails. |
| Authentication required | Sign in with the selected CLI under the WebUI's Windows account. For native images, check Codex sign-in separately from the text provider. |
| Connection test fails | Check the supported CLI version, selected model, network access, and loopback launch command. For API mode, check the endpoint, key, and model. |
| Usage limit reached | Wait for the provider allowance to reset. Reopen the saved plan to reuse completed images. |
| FFmpeg or FFprobe missing | Check `Get-Command ffmpeg, ffprobe` in the same PowerShell session that launches Streamlit. Restart the terminal after updating `PATH`. |
| Chromium executable missing | Rerun `uv run --no-sync python -m playwright install chromium` from the clone. |
| Image timeout or missing output | Check native image access and the saved transport. Increase **Timeout per image (seconds)** for slow requests. Review the scene before requesting another image. |
| Interrupted image job | [Resume the saved plan](#resume-a-saved-plan). Keep the original and fitted files in the task folder. |
| No media source or missing configuration | Choose **Generate Images** for Codex stills. Static templates do not display generated images. Other sources need their own API credentials or a working workflow server. |

## Original project and acknowledgments

[Pixelle-Video](https://github.com/ATH-MaaS/Pixelle-Video) provides the original video engine, production workflows, storyboard and template system, speech integration, and WebUI. Its [project metadata](pyproject.toml) names Pixelle.AI as author. We thank the [upstream contributors](https://github.com/ATH-MaaS/Pixelle-Video/graphs/contributors) for that work.

The original project also acknowledges [Pixelle-MCP](https://github.com/ATH-MaaS/Pixelle-MCP), [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo), [NarratoAI](https://github.com/linyqh/NarratoAI), [MoneyPrinterPlus](https://github.com/ddean2009/MoneyPrinterPlus), and [ComfyKit](https://github.com/puke3615/ComfyKit).

[Zayden Labs](https://github.com/ZaydenLabs) maintains [this fork](https://github.com/ZaydenLabs/Pixelle-Video), including the CLI adapters, Codex image planning and recovery controls, Zayden templates, and scrolling fix.

## Documentation

- **Fork-specific** · [Configuration example](config.example.yaml), [text provider adapters](pixelle_video/services/llm_providers/), [Codex image jobs](pixelle_video/services/image_job.py), and [regression tests](tests/).
- **Upstream guides** · [WebUI](docs/en/user-guide/web-ui.md), [templates](docs/en/user-guide/templates.md), [workflows](docs/en/user-guide/workflows.md), and [API overview](docs/en/reference/api-overview.md). These guides describe the original application and may show different settings.
- **Original READMEs** · [中文](docs/README.upstream.md) and [English](README_EN.md). Use the installation steps above for this edition.

## Contributing and reporting issues

Start with the [upstream contribution guide](docs/en/development/contributing.md) for project conventions. Submit changes for this edition to the [Zayden Labs fork](https://github.com/ZaydenLabs/Pixelle-Video). Include a focused test and explain which providers and workflows you checked.

Report problems with the CLI adapters or other fork additions to [Zayden Labs on this repository](https://github.com/ZaydenLabs/Pixelle-Video). If the **Issues** tab is available, open an issue there. Otherwise, you can submit a [draft pull request](https://github.com/ZaydenLabs/Pixelle-Video/pulls) with a minimal failing test or reproduction. Please keep fork-specific reports out of the upstream issue tracker.

Include the OS, CLI version, provider, template, and steps to reproduce. Redact account information, tokens, sensitive prompts, and private paths.

## License

Copyright (C) 2025 AIDC-AI

Pixelle-Video is distributed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attribution and third-party license information.
