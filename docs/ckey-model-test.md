# Test CKEY models

For endpoint contracts and payload details, see [Provider: CKEY](provider-ckey.md). Use `scripts/test-ckey-models.py` to probe model IDs from `.env` or try an alternate ID without editing `.env`. The script uses Python's standard library and never prints the API key.

> **Billing:** Every probe sends a real provider request. The text probe may consume text usage; the image probe may incur image-generation charges.

## Run

```sh
# Check both configured models (may incur one text and one image request)
python scripts/test-ckey-models.py

# Check only chat/text
python scripts/test-ckey-models.py --text-only

# Check image generation and save the returned PNG under project outputs/
python scripts/test-ckey-models.py --image-only --save-image outputs/ckey-test.png

# Try a candidate model without changing .env
python scripts/test-ckey-models.py --image-only --image-model 'namespace/model-id'
python scripts/test-ckey-models.py --text-only --text-model 'namespace/model-id'
```

By default the script loads `.env`; exported shell variables override values in that file. It sends a small fixed prompt, one 1024×1024 low-quality image request, and a short text request. `--prompt` and `--timeout` can be changed. The script checks HTTP status and response shape. When saving an image, it verifies PNG bytes and only downloads URLs from the configured CKEY API host. Use a path under `outputs/` to keep generated test images in this project.

## Changing models

After a probe succeeds, update the matching model variable in `.env`:

```dotenv
CKEY_IMAGE_MODEL=namespace/working-image-model
CKEY_TEXT_MODEL=working-text-model
```

For image edits, set `CKEY_IMAGE_EDIT_MODEL` if it differs from the generation model. Multi-image edit requests are disabled unless the selected model contract documents repeated `image` fields; only then set `CKEY_IMAGE_EDIT_MULTI_IMAGE=true`.

Restart the app after changing `.env`:

```sh
./studio start
```

The script does **not** test `/images/edits`. Verifying image edit requires a separate real multipart request with a local input image and may incur provider charges; do not treat text-to-image success as edit support.

## Current probe results

- `CKEY_TEXT_MODEL=gpt-5.5`: **passed**, `POST /chat/completions` returned HTTP 200 and usable text.
- Image candidates were checked with the same configured CKEY key and `POST /images/generations`. **`daongocson12022004/gpt-image-1.5` succeeded**, returned HTTP 200 and valid PNG bytes. This is the working model now configured in `.env`; later probes have also created project output files, not just temporary test artifacts:

| Candidate model ID | Result |
|---|---|
| `daongocson12022004/gpt-image-1.5` | **HTTP 200; valid PNG received** |
| `danielnguyenkarate/gpt-image-2.5-flare` | HTTP 401, `The upstream AI gateway rejected the request.` |
| `danielnguyenkarate/gpt-image-2.5-sunburst` | HTTP 401, `The upstream AI gateway rejected the request.` |
| `dungcsnd113/gpt-image-2.6-sunburst` | HTTP 403, `The upstream AI gateway rejected the request.` |
| `martha02091945/gpt-image-2.6-sunburst` | HTTP 404, model is not available |
| `gpt-image-2` | HTTP 404, model is not available |
| `danielnguyenkarate/gpt-image-2.6-sunburst` | HTTP 404, model is not available |

The Nano candidates `Nano-Banana-2`, `Nano-Banana-2-Lite`, `wowztools/Nano-Banana-2.1`, `nano-banana-pro`, `wowztools/nano-banana-pro`, `danielnguyenkarate/nano-banana-pro` and `harrynguyen20333/nano-banana-pro` returned HTTP 403 or 404 with this account. The tested GPT Image 2.5/2.6 IDs also failed. **The working choice is `daongocson12022004/gpt-image-1.5`**: one real generation request succeeded and yielded valid PNG bytes. It may not be the newest/highest-tier family, but it is the strongest confirmed option tested for this key. The text request succeeding proves the key/base URL work for chat; unavailable image IDs may still need CKEY activation or routing changes.
