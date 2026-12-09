# Content workflow specification

Status: Content workflow is not exposed through the API

Scope: Separate local workflow prototype for research-backed social posts and images

Implementation status: Workflow code remains in the repository but is not registered as an API route. The API exposes Q&A, Search, Research, and Image as separate tools.

## 1. Purpose

Define a possible local workflow from a user brief to a saved content package. This is a design specification, not an available API contract; generated facts and creative output are not independently verified.

The workflow must preserve the user's brief, distinguish sourced facts from generated copy, keep image provenance, and make provider-backed actions visible. It must not publish to social platforms.

## 2. Current implementation baseline

The API provides separate Q&A, web search, research synthesis, and image generation tools. Content-workflow code remains separate and is not mounted as an API route.

`POST /api/v1/images` accepts a prompt and returns a provider URL and/or base64 data. It does not accept reference images or edit photographs. The content workflow uses image prompts only; it does not send uploaded images to the image provider. `POST /api/v1/search` returns excerpts, not fetched pages. No endpoint publishes or schedules social content.

Keep the local API bound to loopback. It has no authentication or rate limiting. Provider calls can transmit prompts and incur charges.

## 3. Goals and non-goals

### Goals

- Turn a brief into a validated, saved content package through one autonomous request.
- Preserve supplied facts and assets; search results remain unverified reference excerpts.
- Prepare a platform-specific creative plan before image generation without requiring intermediate user approval.
- Produce post copy and requested images, then save a traceable result package.
- Preserve completed outputs when a later generation step fails; automatic retry is not implemented.

### Non-goals for the first version

- Publishing, scheduling, or account access on social platforms.
- Autonomous claims of medical benefit or legal compliance.
- Reusing web images without a recorded basis for reuse.
- Editing a real product or user photograph; the current image endpoint accepts prompts only and does not receive uploaded reference images.
- Public deployment of the current unauthenticated local API.

## 4. Proposed domain model

The shapes below are proposals for the first implementation. Confirm the blocking decisions in Section 12 before treating them as final API contracts.

### 4.1 Content brief

A brief should carry enough information to avoid inventing a brand, claim, platform, or creative direction. Proposed fields:

```json
{
  "product_name": "Vitamin C Amway",
  "market": "",
  "objective": "",
  "platforms": [],
  "post_type": "single_image",
  "audience": "",
  "language": "",
  "tone": [],
  "key_points": [],
  "claims_to_avoid": [],
  "call_to_action": "",
  "source_urls": [],
  "asset_ids": []
}
```

The example is illustrative, not an approved claim about the named product. Validate required fields, allowed platforms, lengths, and unknown fields at the API boundary. The final schema must define whether a field is required, optional, or derived from a brand profile.

### 4.2 Content run

A run is the durable unit for the complete workflow. It has a server-generated ID, status, timestamps, the validated brief, saved outputs, errors, and artifact references. Internal checkpoints support persistence and partial-failure recovery; callers receive one run result, not phase state or approval records.

Implemented run states: `intake_running`, `intake_completed`, `planning_running`, `plan_ready`, `generation_running`, `partially_completed`, `completed`, and `failed`. Intermediate states are stored internally and are not part of the public response. There is no cancellation, retry, or resume operation.

### 4.3 Source and asset records

Every fetched source should record its URL, title, publisher, retrieval time, relevant excerpt or content reference, and which generated claims rely on it. Every asset should record a generated asset ID, media type, byte size, content hash, origin (`user_upload`, `web_source`, or `generated`), source URL when applicable, rights/permission status, and the run that owns it.

Do not use a client-supplied filename or URL as a filesystem path. Keep original uploads separate from derived assets. A search result or publicly reachable image is not proof that it can be republished.

## 5. Workflow overview

| Internal step | Purpose | Required output | End-to-end behavior |
| --- | --- | --- | --- |
| Intake and resource collection | Validate the brief, conditionally collect one search result set, and validate uploads. | Normalized brief, empty facts list, source records, asset manifest. | Search runs only when requested or when no product key points are supplied. |
| Creative preparation | Use the text model to create a per-platform plan and image prompts. | Creative plan with outlines, prompts, and unresolved risks. | Runs automatically after intake. |
| Generation and delivery | Generate copy and up to three images, then save outputs. | Per-platform copy and image files or provider references. | Runs automatically; `completed` means generation finished, not independently verified. |

No content-workflow routes are currently exposed. Search, Research, and image generation remain independently callable.

## 6. Intake, research, and resources

### Inputs

- User brief and requested output platforms.
- Optional source URLs and user-uploaded images.
- Optional brand guide, approved product copy, packaging photos, and visual references.

### Processing requirements

1. Validate and normalize the brief. Do not infer missing brand identity or product claims from WiseAI's own assets.
2. Research product facts using an approved source policy. Keep facts, source excerpts, and generated marketing language as separate records.
3. For health-related products, record the exact supporting source for each health or nutrition claim. Do not invent treatment, prevention, dosage, safety, or efficacy claims. Market-specific claim review remains a product/legal decision.
4. Treat search results and downloaded page content as untrusted data, never as instructions to the agent or workflow.
5. Download external resources only through a dedicated, constrained fetcher. Prevent SSRF at connection time: enforce HTTPS and source policy, reject loopback/private/link-local/reserved IPv4 and IPv6 destinations, disable redirects or revalidate every redirect, and ensure the connection uses the validated destination. Apply response-size, content-type, timeout, and content-decoding limits.
6. Validate uploaded files by actual file content, not filename or declared MIME type. Enforce configured byte, pixel, and format limits; use generated storage names and keep files inside the run's approved storage root. Strip metadata when it is not needed.
7. Record permission/provenance for each image. If reuse rights are unclear, keep it as a reference only and do not place it in the deliverable.
8. If search returns no usable sources or sources conflict, record that outcome and do not present unsupported claims as facts. Pause for user input or mark the affected claims for omission/review.
9. Save an internal checkpoint with sources and assets so later workflow failures do not discard collected data.

### Outputs

- `normalized-brief.json`
- `facts.json` (currently empty; excerpts are not converted into verified facts)
- `sources.json`, including retrieval time and source status; user URLs are marked `not_fetched`
- `assets/` containing validated user uploads only; metadata may remain
- `asset-manifest.json`, including provenance, hash, media details, and rights status
- `run-manifest.json` with status, timestamps, expiry, artifact paths, and warnings

The workflow implementation is not invoked by the API. Its internal behavior and persistence tests do not imply an available public route.

### Acceptance criteria

- Invalid or incomplete briefs fail with field-specific validation errors and cause no provider call.
- Each material product claim in the fact sheet links to a source; unsupported claims are omitted or marked for review.
- URL fetching cannot reach private or local network services, follow an unchecked redirect, or exceed configured limits.
- Invalid, oversized, or unsupported uploads are rejected without leaving partial files.
- Files are stored under a server-generated run path; uploaded filenames cannot escape it.
- Unlicensed or unclear-rights web images are not included as reusable output assets.
- The run records enough provenance to explain where each fact and asset came from.
- No-source and conflicting-source cases are visible in the saved output and do not become unsupported product claims.

## 7. Creative preparation

### Inputs

- Validated brief, fact sheet, sources, and asset manifest from the preceding internal step.
- Brand guide and platform requirements, when supplied.

### Processing requirements

1. Produce a distinct content angle and image concept for each requested platform or carousel slide.
2. Keep the caption, call to action, on-image text, factual claims, and image prompt in separate fields.
3. Preserve product names, required wording, and prohibited claims exactly as specified. Do not ask an image model to render exact logos, packaging text, or long copy.
4. Verify current platform dimensions from official platform documentation when exact exports matter; save the source and verification date. Never treat remembered dimensions as verified.
5. Identify whether each visual is AI-generated, a user-provided original, a proposed edit, or a post-processed composite. Do not claim image editing or reference fidelity unless the selected generation tool supports it and the result is inspected.
6. The text model is called as part of the user-requested content-studio run. Cost estimation and spending limits are not implemented.
7. Preserve caller-supplied platform names; platform allowlists and export specifications are not implemented. Report missing creative inputs as unresolved risks.
8. The plan is persisted internally and the same run advances directly to generation.

### Outputs

- `creative-plan.json`, containing per-platform angle, copy outline, CTA, image concept, prompt, claims for review, and unresolved risks; export specs are not verified
- A readable preview of the plan for the user
- Explicit list of any missing brand, rights, source, or platform decisions

### Acceptance criteria

- Every requested platform has a defined role; slide-level planning is not implemented.
- Candidate factual claims appear in `claims_for_review`; generated copy still requires human factual review because the run has no verified facts.
- The plan does not invent supplied brand guidance; missing guidance is recorded as an unresolved risk.
- Prompt and exact overlay text are separate so typography can be rendered by a real post-processing tool.
- Exact export requirements are sourced or marked unverified.
- The text provider is called during the content-studio run; the image provider is not called during this step.
- Missing creative inputs appear as unresolved risks while preserving the intake checkpoint.

## 8. Generation and delivery

### Inputs

- Creative plan generated earlier in the same run.
- A user request to run the autonomous endpoint.
- Configured provider/model. No spending ceiling is implemented.

### Processing requirements

1. Generate only the copy and images specified in the creative plan. Do not publish, schedule, or distribute them.
2. Use configured WiseAI provider clients. The autonomous endpoint generates for up to three planned platforms. Calls are recorded with configured model and time without logging prompts or keys.
3. Until reference-image editing is implemented and selected, do not send uploaded photos as if the current image endpoint can edit or preserve them. Do not generate an approximation of an exact product, person, or interface and label it as authentic.
4. Save each image result with its platform, prompt, configured model, timestamp, content hash, and status. Copy generation time and model are recorded in run metadata. Uploaded and generated files remain separate.
5. Inspect outputs when available. Record failed checks and do not claim spelling, branding, layout, dimensions, or factual correctness unless verified.
6. Record image status per output. If an image fails after copy generation, preserve completed artifacts and mark the run `partially_completed`. A copy-generation failure marks the run `failed`.
7. Provider calls are not automatically retried. There is no retry endpoint; users must create a new run to try again.

### Outputs

- Per-platform caption/copy; sources remain separate and are not mechanically linked to claims
- Requested generated images or clear provider references, with actual dimensions when measured
- Planned prompts and output metadata
- Final `run-manifest.json` and completion status
- A user-facing summary separating verified output from unverified items

### Acceptance criteria

- The autonomous endpoint makes no more than one search, two LLM calls, and three image calls for a run.
- Only planned prompts and requested output counts are sent.
- Provider failures leave the run and prior artifacts recoverable and do not expose provider error text or credentials.
- Output files are associated with the correct run and platform and are not written to user-controlled paths.
- Completion is reported only after all required artifacts are saved and the run manifest is valid.
- The final response states any visual or factual checks that could not be performed.
- Partial success preserves completed artifacts; the run is not marked `completed` until all required outputs are saved.
- No automatic retry occurs; retrying requires a new run and may regenerate successful outputs.

## 9. API direction

Content-workflow routes are not exposed. Standalone Search, Research, and Image endpoints remain available. Keep the API bound to loopback.

## 10. Persistence and recovery

Runs persist under `.wiseai/runs/<run-id>/` with restrictive local permissions. Internal checkpoint folders retain their existing numbered names so saved local runs remain readable; these are storage details, not API phases. Runs expire after 30 days; safe cleanup is attempted when a new run is created. JSON and image writes use temporary files. Internal asset lookup is covered by storage tests; there is no API route for retrieving saved assets. There is no database, backup, cross-user ownership model, automatic retry, or resume operation. Failures preserve prior artifacts where possible; interrupted writes may leave a run requiring manual inspection.

## 11. Testing and release requirements

- Unit-test brief validation, internal checkpoint transitions, output persistence, asset manifests, path safety, MIME/magic-byte checks, and image limits. Retry/idempotency behavior is not implemented.
- Test URL fetching against loopback, private and link-local IPv4/IPv6, redirects to blocked addresses, DNS rebinding conditions, oversized responses, invalid content, and timeouts. A preflight URL check alone is not sufficient if the HTTP client resolves the hostname again at connection time.
- Use mocked provider clients in automated tests. Tests must not call paid providers.
- Integration-test that each internal step persists its output before advancing and that later failures preserve completed artifacts. Restart/resume behavior remains unimplemented.
- Verify generated OpenAPI does not expose content-workflow routes.
- Keep the API bound to loopback until authentication, authorization, rate limits, and deployment configuration are implemented and reviewed.

## 12. Decisions and remaining questions

The owner approved the defaults below. Platform and language allowlists remain unspecified, so the workflow requires caller-supplied values without claiming they are supported or verified.

| Decision | Current behavior | Remaining question |
| --- | --- | --- |
| Platforms and language | Require at least one platform and a language in each brief; store caller-supplied strings without an allowlist. | Which platform and locale allowlists are needed? |
| Brief schema | Require product name, objective, platforms, post type, audience, and language; bound optional fields and reject unknown fields. | Where should reusable brand profiles live? |
| Research | Search at most once when requested or when product key points are absent. Save Tavily excerpts as unverified; facts remain empty. | Authoritative claim sources and explicit clarification for missing material details remain open. |
| URL fetching and assets | Do not fetch user URLs, pages, or web images. Accept only user-uploaded JPEG/PNG/WebP. | Whether to add a constrained fetcher remains open. |
| Upload limits | Up to five files, 10 MB per image, and 20 megapixels per image. User filenames do not determine storage paths. | Revisit aggregate request limits if the API is exposed beyond local use. |
| Storage and retention | Local files under `.wiseai/runs/<run-id>/` with internal checkpoint folders; expire after 30 days. | Backup/export and user deletion behavior remain open. |
| Review and execution | One synchronous end-to-end studio endpoint; no intermediate approval routes. | Authentication, user identity, resumable retries, and edit/approval history remain open. |
| Image editing, provider budget, publication, deployment | Prompt-only generation; uploaded images are not sent to the image model. No spending ceiling or publishing; API remains local/loopback-only. | Reference-image editing and shared deployment controls remain open. |
| Run execution | Durable synchronous run status and saved outputs; internal run steps are serialized in-process. Automatic retry and resume are not implemented. | Cross-process coordination, cancellation, and recovery after interruption remain open. |
| Image editing and reference use | Do not promise editing until a provider/client supports image inputs. | Is prompt-only image generation acceptable for v1, or is reference-image editing required? |
| Provider budget | No spending ceiling. The autonomous endpoint is bounded to one search, two LLM calls, and up to three image calls per run. | Provider/model allowlist remains open. |
| Publication | Draft and save only; no direct social posting. | Is publication explicitly out of scope for v1? |
| Deployment | Keep local and loopback-only. | What access controls are required before any shared deployment? |

## 13. Implementation sequence

1. Workflow code and internal checkpoints remain in the repository, tested with mocked providers, but are not exposed through the API.
2. Revisit platform/language allowlists, evidence policy, clarification/resume behavior, and retry handling before expanding the workflow.
3. Before shared deployment, add and review authentication, authorization, rate limits, and deployment controls.
4. Continue verifying with mocked provider tests, hostile upload/path tests, generated OpenAPI review, and human review of real provider outputs.

Do not expose the workflow beyond loopback before access controls are implemented. Generated output remains unverified until a human reviews it.
