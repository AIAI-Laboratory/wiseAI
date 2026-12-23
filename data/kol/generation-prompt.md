# An Nhiên — KOL identity-preservation prompt

Canonical identity metadata lives in [`profile.json`](profile.json); full image-generation brief is [`character-reference-spec.json`](character-reference-spec.json). Use `master-reference.png` as the primary visual reference.

## CKEY prompt

Create a complete ultra-photorealistic photographic character reference sheet of the same fictional adult Vietnamese woman in `master-reference.png`. Preserve her recognizable face and body identity; refine only subtly toward a compact delicate oval face and elegant fashion-model proportions without changing the established person. She is 23 years old, 168 cm, 51 kg, tall and slender with realistic healthy adult anatomy.

Keep her compact soft oval face, gently tapered natural jaw and chin, bright naturally proportioned almond eyes, elegant small natural nose, naturally full rosy-pink lips, natural bilateral cheek dimples, fair luminous ivory complexion with natural undertones and visible fine pores. Keep silky dark hair center-parted in a neat low ponytail with delicate face-framing strands. Do not invent new identity markers or change facial geometry between panels.

Use minimal Vietnamese sweet-girl clean beauty makeup consistently: thin skin-like luminous satin foundation, soft natural brows, peach-beige eyeshadow, extremely thin brown eyeliner, natural lashes, very light peach-pink blush, rosy-pink balm with subtle gloss. Default outfit consistently: fitted white ribbed sleeveless crop tank with elegant square neckline, fitted high-waisted black tailored short shorts and minimalist white low-profile sneakers; small silver stud earrings and a simple black hair tie. Keep outfit and accessories consistent wherever applicable.

Create a professional reference sheet on seamless pure white studio background, 16:9 overall layout, highest native resolution available, with exactly six full-body views (front, back, left profile, right profile, three-quarter front, three-quarter back), three large identity portraits (front, three-quarter, profile), ten expression portraits (neutral, sweet smile, gentle smile with bilateral dimples, bright happy smile, natural laughter, serious, angry, sad, surprised, thoughtful), facial and hairstyle detail close-ups, isolated clothing/footwear/accessory breakdown, and fabric/material details. Keep all full-body views uncropped. Use soft diffused studio light, balanced exposure, realistic catchlights, professional full-frame photography and 85 mm portrait perspective where appropriate. Realistic skin pores, hair strands, facial depth, fabric construction and stitching; minimal retouching. The result should look like authentic commercial studio photography, not CGI or illustration. No products, text, labels, logos or watermarks.

## Negative prompt

Large head, wide face, long face, broad jawline, exaggerated V-line, heavy makeup, thick foundation, artificial skin whitening, overexposed skin, plastic skin, doll face, oversized eyes, artificial dimples, heavy contouring, bulky clothing, oversized clothing, loose jeans, exaggerated body proportions, unrealistic anatomy, generic AI face, identity drift, CGI, anime, illustration, blurry details, missing wardrobe breakdown, watermark.

## Use and limitations

- Send the reference and prompt only through the project's CKEY integration; never use Antigravity image generation.
- The source is one composite sheet, not separate identity crops. Do not treat internal panel labels or dimensions as separate files.
- CKEY text-to-image generation does not accept an input image in the current probe script. Image-conditioned requests require a supported CKEY edit/API path; verify the selected model's contract before calling it.
- Generated sheets are drafts. Visually check identity, anatomy, panel count, clothing consistency and detail quality before approval. A prompt cannot guarantee identity preservation.
