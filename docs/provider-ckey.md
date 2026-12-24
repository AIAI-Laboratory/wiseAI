# CKEY provider integration

This document describes the provider-facing contract used by Image Studio. The browser talks only to the local FastAPI API; the backend sends requests to CKEY. Do not put `CKEY_API_KEY` in frontend code or browser requests.

## Configuration

The backend reads these environment variables when it starts:

| Variable | Default | Purpose |
|---|---|---|
| `CKEY_API_KEY` | empty | CKEY bearer key; required for paid provider calls |
| `CKEY_API_BASE_URL` | `https://api.xah.io/v1` | OpenAI-compatible inference base URL; must be HTTPS |
| `CKEY_IMAGE_MODEL` | `daongocson12022004/gpt-image-1.5` | Text-to-image model ID |
| `CKEY_IMAGE_EDIT_MODEL` | same as image model | Model ID used for `/images/edits`; the default working generation model has not been live-verified on the edit route |
| `CKEY_IMAGE_EDIT_MULTI_IMAGE` | `false` | Explicit opt-in for repeated multipart `image` fields when that model supports them |
| `CKEY_TEXT_MODEL` | `gpt-5.5` | Chat model ID used by Improve and Auto-improve |

Edit `.env`, then run `./studio start` to recreate the container with new values. The app reads configuration at startup; edits to `.env` do not hot-reload.

## Provider endpoints

All paths below are appended to `CKEY_API_BASE_URL`.

### Text-to-image — `POST /images/generations`

Content type: `application/json`. This app currently uses a JSON request body only; it does not send multipart data to the generation route.

```json
{
  "model": "daongocson12022004/gpt-image-1.5",
  "prompt": "A simple studio portrait on a muted sage-green background",
  "size": "1024x1360",
  "quality": "medium",
  "n": 1,
  "output_format": "png",
  "background": "opaque"
}
```

The CKEY documentation's basic example guarantees `model`, `prompt`, `n` and `size`. Additional fields (`quality`, `output_format`, `background`) are sent by this app but are model/provider-specific; if a model rejects one, check its CKEY model contract and change the adapter deliberately rather than assuming all models implement the same OpenAI subset. `avoid` is appended to the prompt as ordinary text; it is not a provider negative-prompt field.

### Image edit — `POST /images/edits`

Content type: `multipart/form-data`; the adapter sends text fields `model`, `prompt`, `size`, `quality`, `n`, `output_format`, and `background`, plus one uploaded image field named **`image`**. The CKEY docs show the singular field. The executor locally combines multiple user/KOL references into one contact-sheet image before sending this one file, so the standard Create/Campaign flow does not depend on provider multi-image support.

- `CKEY_IMAGE_EDIT_MODEL` can select an edit-specific model.
- Direct adapter requests containing multiple files are refused by default. Set `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` only after CKEY confirms that the selected model accepts repeated `image` multipart fields.
- Automatic KOL references can make a no-user-image request use `/images/edits` instead of `/images/generations`; support for the current image model on `/images/edits` has not been live-verified. A 404/405 route failure can trigger the existing vision-grounded text-to-image fallback, which makes additional CKEY requests and may not preserve identity exactly.
- Image Studio does not send an OpenAI Responses request for image edits.

### Prompt improvement — `POST /chat/completions`

Content type: `application/json`.

Text-only request shape:

```json
{
  "model": "gpt-5.5",
  "messages": [
    {"role": "system", "content": "Return only the improved prompt."},
    {"role": "user", "content": "A studio portrait in warm light"}
  ],
  "stream": false
}
```

When images are attached, the user message content is an array containing a text part and one or more OpenAI-compatible `image_url` parts. Image files are normalized and embedded as data URLs. CKEY must route the selected text model to a model that accepts image input for image-aware Improve; otherwise use Improve without references or choose a CKEY vision model.

## Authentication and response handling

- Requests carry `Authorization: Bearer <CKEY_API_KEY>` over HTTPS.
- Provider redirects are disabled for API POST requests.
- Image responses may contain `data[].b64_json` or `data[].url`. Base64 is decoded locally. URL responses are downloaded only from the configured CKEY host, over HTTPS, without forwarding the bearer key; redirects are refused and response size is bounded.
- Chat responses must include non-empty `choices[0].message.content` (text or text blocks).
- Provider errors are surfaced to the user as local `502` JSON errors. The app does not automatically retry provider requests.
- Canceled local tasks may not stop work already accepted by CKEY. Do not assume cancellation prevents provider billing.

## Known working configuration

Verified with the current local CKEY account by real requests (which may be billable):

- Base URL: `https://api.xah.io/v1`
- Text model: `gpt-5.5`; `POST /chat/completions` returned HTTP 200 and usable text.
- Image model: `daongocson12022004/gpt-image-1.5`; `POST /images/generations` returned HTTP 200 and valid PNG bytes.

This is account-specific evidence, not a guarantee that every CKEY key has access. Other tested GPT and Nano Banana model IDs and their errors are listed in [CKEY model tests](ckey-model-test.md). The CKEY docs do not provide one universal model catalog/contract covering every routed model. Confirm exact IDs and fields in the user's CKEY account before changing models.

Chat and text-to-image have passed live requests for this account. The current image model's `/images/edits` request contract and success path remain unverified, so do not promise image-to-image or background removal until an approved real edit probe passes.

## Safe verification

1. Confirm `.env` contains the key without printing it: `./studio status` reports only configured/missing.
2. Run `python scripts/test-ckey-models.py --text-only` to make one text request.
3. Run `python scripts/test-ckey-models.py --image-only --save-image outputs/ckey-probe.png` to make one image request and save inside the project.
4. The probe is a real provider call and can incur charges. Do not run repeatedly to check availability.
5. After model or adapter changes, run mocked/unit checks. Do not use live requests as routine CI or code verification.

Official provider reference: [CKEY API docs](https://ckey.vn/docs). The public docs may show basic examples but do not guarantee every model, optional field, image-edit capability, multiple-image field or response representation. For those details, follow the exact model contract shown in the CKEY account.
