<p align="center">
  <img src="frontend/public/favicon.svg" width="72" alt="">
</p>

<h1 align="center">Image Studio · CKEY API</h1>

<p align="center">
  A local image studio powered by CKEY's OpenAI-compatible API.<br>
  Create and edit images, improve prompts, and run product campaigns in one folder.<br>
  Your app, database and saved files stay on your computer; prompts and selected input images go to CKEY.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: AGPL-3.0-or-later" src="https://img.shields.io/badge/license-AGPL--3.0--or--later-blue"></a>
  <img alt="Provider: CKEY API" src="https://img.shields.io/badge/provider-CKEY%20API-1769aa">
</p>

<p align="center">
  Requires Docker and a CKEY API key with access to the configured models.<br>
  Provider usage may be billed to your CKEY account; setup makes no provider calls.
</p>

## What it does

- **Create and edit images.** Text-to-image is verified for the current CKEY account. Reference-image edits and background removal require CKEY `/images/edits` model access, which is not yet verified. Multi-image edits are disabled by default.
- **Choose composition.** Match an input image or pick an aspect ratio, including 4:5. New requests default to five 1K images (one banner and four squares), with distinct prompts and parallel generation; banners get planned copy while the four square-shot prompts forbid added text.
- **Transparent PNGs and cutouts.** Request transparency or remove the background from an image.
- **Improve prompts.** Use a CKEY chat model to rewrite a prompt, optionally with reference images.
- **Create product campaigns.** Keep the uploaded product as the packaging source, reuse one KOL identity across shots, generate Vietnamese banner copy when none is supplied, and create four square images whose prompts forbid added text. Review generated copy and product facts before publishing.
- **Run in the background.** Follow runs in Activity, retry failed work, and save results as normal PNG files.
- **Keep your files locally.** Generated PNGs are written to the project `outputs/` folder by default with prompt and settings metadata.

## Quick start

1. Install and start Docker Desktop.
2. Prepare a local environment file:

   ```sh
   ./studio setup
   ```

   On the first run, the command creates `.env` from `.env.example` and exits. Add your CKEY key to `.env`:

   ```dotenv
   CKEY_API_KEY=your-ckey-api-key
   ```

   Keep `.env` private; it is gitignored. Never paste the key into source code or the browser.

3. Start the app:

   ```sh
   ./studio setup
   ```

4. Open **http://127.0.0.1:4747**.

The default provider base URL is `https://api.xah.io/v1`. `.env.example` defaults to the image model confirmed working with this CKEY account and a documented chat example ID. Use model IDs enabled for your account. `CKEY_IMAGE_EDIT_MODEL` can select a separate model for `/images/edits`. Multi-image edits require explicitly setting `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` after confirming support in your model contract.

## How it works

```mermaid
flowchart LR
    B["Browser<br/>React app"] -- "HTTP /api + live events" --> A["FastAPI + SQLite<br/>Docker, 127.0.0.1:4747"]
    A -- "Images API / Chat Completions<br/>HTTPS, server-side key" --> C["CKEY gateway<br/>api.xah.io/v1"]
    A -- "PNG files + metadata" --> F["Folders on your computer"]
```

The backend orchestrates image runs and stores run snapshots and asset records in SQLite. CKEY's OpenAI-compatible Images endpoints create or edit images; Chat Completions plans campaigns and improves prompts. See [CKEY endpoint and payload details](docs/provider-ckey.md). The browser never receives the API key. Image generation progress is indeterminate while an API request is running; the provider does not expose the local sampler-step counter used by the original engine.

## Data and privacy

- The application server, SQLite database, uploads, thumbnails and trash are local. Generated images are saved under this repository's `outputs/` directory by default; `.gitignore` excludes that directory from Git.
- Prompts and any reference images used for generation, editing or prompt improvement are sent to CKEY. Review CKEY's applicable account, privacy, retention and model terms.
- Provider usage may incur charges. The app does not estimate or cap billing.
- The app has no login and is intended for one person on one computer. Its HTTP server binds to loopback; do not expose it to a network without adding authentication and a security review.
- Existing image files, SQLite history and the old runtime data directory are not deleted by this migration or by `./studio setup`.

## Documentation

| Guide | What's in it |
|---|---|
| [Setup](docs/setup.md) | CKEY key, endpoint, Docker, configuration and troubleshooting |
| [CKEY provider contract](docs/provider-ckey.md) | Exact server-side provider routes, payloads, responses and model limits |
| [Test/change models](docs/ckey-model-test.md) | Probe configured or alternate CKEY model IDs safely |
| [Product guide](docs/product.md) | Screens, settings and keyboard shortcuts |
| [Architecture](docs/architecture.md) | Provider integration, run execution, data folders and security |
| [API reference](docs/api.md) | Complete local HTTP routes, request fields and live events |
| [Contributing](CONTRIBUTING.md) | Running from source and checks |
| [AI coding agents](AGENTS.md) | Agent entry point and project documentation |
| [Project rules](RULES.md) | Security, app lifecycle, verification and Git boundaries |

## License

The application code is licensed under **GNU Affero General Public License v3.0 or later**. See [`LICENSE`](LICENSE).

CKEY API access, model use and billing are governed by CKEY's terms and your CKEY account; they are separate from this repository's code license.

For endpoint details and tested model limitations, see [Provider: CKEY](docs/provider-ckey.md).
