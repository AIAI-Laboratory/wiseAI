# An Nhiên — KOL reference files

`profile.json` is the canonical identity record for fictional KOL `an-nhien` / An Nhiên (An Nhien Lam). `master-reference.png` is the currently selected visual master. Use it as an identity anchor only through the project's CKEY integration; never use Antigravity image generation. Generation instructions are recorded in `generation-prompt.md` and the full structured brief in `character-reference-spec.json`.

## Inventory

| File | Purpose / status |
|---|---|
| `README.md` | This inventory and usage note. |
| `profile.json` | Canonical profile, identity lock, measurements supplied by user (168 cm / 51 kg), CKEY model and source mapping. Bust/waist/hip measurements are not specified. |
| `generation-prompt.md` | Human-readable CKEY generation prompt, negative prompt and known reference/API limitations. |
| `character-reference-spec.json` | Structured character-sheet brief based on the user's JSON, with source metadata. |
| `master-reference.png` | Copied master contact sheet, PNG, 1672 × 941, 2,224,037 bytes. Contains six body views, three face views, expression panels and clothing/footwear/accessory details. |

## Identity and quality-control notes

- Keep identity, facial geometry, hair, age, skin tone and realistic body proportions consistent with `master-reference.png`; avoid claiming exact identity preservation from a prompt alone.
- The image is a single composite reference sheet. The view entries in `profile.json` identify conceptual regions of this sheet; they are not individual cropped image files.
- The user brief asks for exactly six full-body views and ten expressions, plus portraits and clothing/accessory breakdown. The copied source sheet appears to contain these categories, but generated composite panels should be visually checked for exact panel count, anatomy, consistency and legibility before approval.
- CKEY's configured text-to-image probe script currently sends no reference image. Do not use that text-only route as if it were image-conditioned. Before an image-conditioned call, verify the model's CKEY API contract and use only the supported project CKEY route. Requests may incur charges.
- Do not overwrite the original source in `outputs/`; `master-reference.png` is a copy.
