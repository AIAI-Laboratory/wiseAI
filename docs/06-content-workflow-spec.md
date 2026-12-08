# Content workflow specification

Status: POC scope approved; Phases 1–3 are implemented for local testing

Scope: Local WiseAI workflow for research-backed social posts and images

Implementation status: Synchronous intake, creative planning, gated copy/image generation, persistence, retrieval, and image downloads are implemented. Publishing, authenticated approvals, retries, and independent content verification are not.

## 1. Purpose

Define the local POC workflow from a user brief to a saved content package. This document records implemented contracts and their limits; it is not a claim that generated facts or creative output are independently verified.

The workflow must preserve the user's brief, distinguish sourced facts from generated copy, keep image provenance, and make provider-backed actions visible. It must not publish to social platforms.

## 2. Current implementation baseline

The API provides separate Q&A, web search, research synthesis, image generation, and a three-phase content-run workflow. Phase 1 validates a brief, records Tavily excerpts, and accepts validated user uploads. Phase 2 calls the configured text model only after explicit caller intent. Phase 3 requires explicit plan approval and provider-call intent, generates copy and selected images, and saves results locally. The booleans record intent only; the API has no authenticated identity or approval audit.

`POST /api/v1/images` accepts a prompt and returns a provider URL and/or base64 data. It does not accept reference images or edit photographs. The content workflow uses image prompts only; it does not send uploaded images to the image provider. `POST /api/v1/search` returns excerpts, not fetched pages. No endpoint publishes or schedules social content.

Keep the local API bound to loopback. It has no authentication or rate limiting. Provider calls can transmit prompts and incur charges.

## 3. Goals and non-goals

### Goals

- Turn a brief into a validated, reviewable content run.
- Gather source-backed product facts and permitted assets.
- Prepare a platform-specific creative plan before image generation.
- Produce post copy and requested images, then save a traceable result package.
- Preserve completed outputs when a later generation step fails; automatic retry is not implemented.

### Non-goals for the first version

- Publishing, scheduling, or account access on social platforms.
- Autonomous claims of medical benefit or legal compliance.
- Reusing web images without a recorded basis for reuse.
- Editing a real product or user photograph unless the selected provider explicitly supports reference-image editing and the user has authorized it.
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

A run is the durable unit for the complete workflow. It has a server-generated ID, current phase, status, timestamps, the validated brief, phase outputs, errors, caller-intent records, and artifact references. State updates and caller intent are persisted together. Do not claim an authenticated identity while the API has no authentication.

Implemented top-level states: `phase_1_running`, `phase_2_running`, `phase_3_running`, `needs_review`, `partially_completed`, `completed`, and `failed`. The manifest also records status per phase. Approval booleans are caller intent only; there is no authenticated reviewer, cancellation, retry, or resume operation.

### 4.3 Source and asset records

Every fetched source should record its URL, title, publisher, retrieval time, relevant excerpt or content reference, and which generated claims rely on it. Every asset should record a generated asset ID, media type, byte size, content hash, origin (`user_upload`, `web_source`, or `generated`), source URL when applicable, rights/permission status, and the run that owns it.

Do not use a client-supplied filename or URL as a filesystem path. Keep original uploads separate from derived assets. A search result or publicly reachable image is not proof that it can be republished.

## 5. Workflow overview

| Phase | Purpose | Required output | Gate to next phase |
| --- | --- | --- | --- |
| 1. Intake and resource collection | Validate the brief, collect search excerpts, and validate uploads. | Normalized brief, empty facts list, source records, asset manifest. | Caller must explicitly approve Phase 1 before Phase 2. |
| 2. Creative preparation | Use the text model to create a per-platform plan and image prompts. | Creative plan with outlines, prompts, and unresolved risks. | Caller must explicitly approve the saved plan and authorize provider calls. |
| 3. Generation and delivery | Generate copy and selected images, then save outputs. | Per-platform copy and selected image files or provider references. | `completed` means generation finished; human factual and visual review is still required. |

The phases are workflow states, not OpenAPI tags. Group tags by API capability. A likely tag set is `Content workflow`, `Research`, `Resources`, `Content`, and `Images`, with the existing `health` tag retained. Add a capability tag only when an operation is exposed independently; do not create one tag for each phase by default.

## 6. Phase 1: intake, research, and resources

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
9. Save the phase output as a reviewable resource bundle. The storage location and retention period must be selected before implementation.

### Outputs

- `normalized-brief.json`
- `facts.json` (currently empty; excerpts are not converted into verified facts)
- `sources.json`, including retrieval time and source status; user URLs are marked `not_fetched`
- `assets/` containing validated user uploads only; metadata may remain
- `asset-manifest.json`, including provenance, hash, media details, and rights status
- `run-manifest.json` with status, timestamps, expiry, artifact paths, and warnings

The synchronous implementation returns `needs_review` after a successful search. If processing or search fails after run creation, it preserves the run with status `failed`.

### Acceptance criteria

- Invalid or incomplete briefs fail with field-specific validation errors and cause no provider call.
- Each material product claim in the fact sheet links to a source; unsupported claims are omitted or marked for review.
- URL fetching cannot reach private or local network services, follow an unchecked redirect, or exceed configured limits.
- Invalid, oversized, or unsupported uploads are rejected without leaving partial files.
- Files are stored under a server-generated run path; uploaded filenames cannot escape it.
- Unlicensed or unclear-rights web images are not included as reusable output assets.
- The run records enough provenance to explain where each fact and asset came from.
- No-source and conflicting-source cases are visible in the phase output and do not become unsupported product claims.

## 7. Phase 2: creative preparation

### Inputs

- Approved Phase 1 brief, fact sheet, sources, and asset manifest.
- Brand guide and platform requirements, when supplied.

### Processing requirements

1. Produce a distinct content angle and image concept for each requested platform or carousel slide.
2. Keep the caption, call to action, on-image text, factual claims, and image prompt in separate fields.
3. Preserve product names, required wording, and prohibited claims exactly as specified. Do not ask an image model to render exact logos, packaging text, or long copy.
4. Verify current platform dimensions from official platform documentation when exact exports matter; save the source and verification date. Never treat remembered dimensions as verified.
5. Identify whether each visual is AI-generated, a user-provided original, a proposed edit, or a post-processed composite. Do not claim image editing or reference fidelity unless the selected generation tool supports it and the result is inspected.
6. Call the configured text model only after explicit caller authorization. Do not call the image provider during creative preparation. Cost estimation is not implemented.
7. Preserve caller-supplied platform names; platform allowlists and export specifications are not implemented. Report missing creative inputs as unresolved risks.
8. Return the plan in `needs_review`; Phase 3 requires explicit approval of that saved plan. The boolean is caller intent, not authenticated approval.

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
- The text provider is called only after explicit authorization; the image provider is not called in this phase.
- Missing creative inputs appear as unresolved risks while preserving completed Phase 1 artifacts.

## 8. Phase 3: generation and delivery

### Inputs

- Approved creative plan.
- Explicit user authorization for provider-backed generation.
- Configured provider/model and an agreed generation count or budget policy.

### Processing requirements

1. Generate only the copy and images approved in the creative plan. Do not publish, schedule, or distribute them.
2. Use configured WiseAI provider clients. The endpoint requires explicit caller intent and limits image requests to three selected platforms. Calls are recorded with configured model and time without logging prompts or keys.
3. Until reference-image editing is implemented and selected, do not send uploaded photos as if the current image endpoint can edit or preserve them. Do not generate an approximation of an exact product, person, or interface and label it as authentic.
4. Save each image result with its platform, prompt, configured model, timestamp, content hash, and status. Copy generation time and model are recorded in run metadata. Uploaded and generated files remain separate.
5. Inspect outputs when available. Record failed checks and do not claim spelling, branding, layout, dimensions, or factual correctness unless verified.
6. Record image status per selected output. If an image fails after copy generation, preserve completed artifacts and mark the run `partially_completed`. A copy-generation failure marks Phase 3 `failed`.
7. Provider calls are not automatically retried. There is no retry endpoint; users must create a new run to try again.

### Outputs

- Per-platform caption/copy; sources remain separate and are not mechanically linked to claims
- Requested generated images or clear provider references, with actual dimensions when measured
- Approved prompts and output metadata
- Final `run-manifest.json` and completion status
- A user-facing summary separating verified output from unverified items

### Acceptance criteria

- No provider call occurs before explicit authorization and applicable approval gates.
- Only approved prompts and requested output counts are sent.
- Provider failures leave the run and prior artifacts recoverable and do not expose provider error text or credentials.
- Output files are associated with the correct run and platform and are not written to user-controlled paths.
- Completion is reported only after all required artifacts are saved and the run manifest is valid.
- The final response states any visual or factual checks that could not be performed.
- Partial success preserves completed artifacts; the run is not marked `completed` until all required outputs are saved.
- No automatic retry occurs; retrying requires a new run and may regenerate successful outputs.

## 9. API direction

Treat the workflow as one run resource with explicit transitions. The synchronous API exposes `POST /api/v1/content-runs` and `GET /api/v1/content-runs/{run_id}`, `POST /api/v1/content-runs/{run_id}/phase-2`, `POST /api/v1/content-runs/{run_id}/phase-3`, and `GET /api/v1/content-runs/{run_id}/assets/{asset_id}`. Phase 2 requires `approve_phase_1` and `authorize_text_model`; Phase 3 requires `approve_plan`, `authorize_provider_calls`, and one to three selected image platforms. These booleans and selected image platforms are recorded with timestamps as caller intent only. They do not identify an authenticated reviewer. Do not expose arbitrary phase mutation. Keep the API bound to loopback.

## 10. Persistence and recovery

All phases persist under `.wiseai/runs/<run-id>/phase-{1,2,3}/` with restrictive local permissions. Runs expire after 30 days; safe cleanup is attempted when a new run is created. JSON and image writes use temporary files. The asset route serves only manifest-tracked uploads and generated files. There is no database, backup, cross-user ownership model, automatic retry, or resume operation. Phase failures preserve prior artifacts where possible; interrupted writes may leave a run requiring manual inspection.

## 11. Testing and release requirements

- Unit-test brief validation, phase state transitions, output persistence, asset manifests, path safety, MIME/magic-byte checks, and image limits. Retry/idempotency behavior is not implemented.
- Test URL fetching against loopback, private and link-local IPv4/IPv6, redirects to blocked addresses, DNS rebinding conditions, oversized responses, invalid content, and timeouts. A preflight URL check alone is not sufficient if the HTTP client resolves the hostname again at connection time.
- Use mocked provider clients in automated tests. Tests must not call paid providers.
- Integration-test that each phase persists its output before advancing and that later failures preserve completed artifacts. Restart/resume behavior remains unimplemented.
- Verify API schemas and status/error behavior from generated OpenAPI.
- Keep the API bound to loopback until authentication, authorization, rate limits, and deployment configuration are implemented and reviewed.

## 12. Decisions and remaining questions

The owner approved the Phase 1 defaults below. Platform and language allowlists remain unspecified, so Phase 1 requires caller-supplied values without claiming they are supported or verified.

| Decision | Phase 1 decision | Remaining question |
| --- | --- | --- |
| Platforms and language | Require at least one platform and a language in each brief; store caller-supplied strings without an allowlist. | Which platform and locale allowlists are needed before Phase 2? |
| Brief schema | Require product name, objective, platforms, post type, audience, and language; bound optional fields and reject unknown fields. | Where should reusable brand profiles live? |
| Research | Use existing Tavily search excerpts; save URLs, titles, excerpts, and retrieval time. Facts remain empty rather than being inferred from excerpts. | Which authoritative sources should Phase 2 accept for claims? |
| URL fetching and assets | Do not fetch user URLs, pages, or web images. Accept only user-uploaded JPEG/PNG/WebP. | Whether Phase 2 should add a constrained fetcher remains open. |
| Upload limits | Up to five files, 10 MB per image, and 20 megapixels per image. User filenames do not determine storage paths. | Revisit aggregate request limits if the API is exposed beyond local use. |
| Storage and retention | Local files under `.wiseai/runs/<run-id>/phase-{1,2,3}/`; expire after 30 days. | Backup/export and user deletion behavior remain open. |
| Review and execution | All phases are synchronous. Phase 1 and Phase 2 return `needs_review`; Phase 3 requires explicit caller intent. These flags are not authenticated approvals. | Authentication, user identity, resumable retries, and edit/approval history remain open. |
| Image editing, provider budget, publication, deployment | Prompt-only generation; uploaded images are not sent to the image model. No publishing; API remains local/loopback-only. | Reference-image editing, cost ceilings, and shared deployment controls remain open. |
| Run execution | Durable synchronous phase status and saved outputs; per-run phase calls are serialized in-process. Automatic retry and resume are not implemented. | Cross-process coordination, cancellation, and recovery after interruption remain open. |
| Image editing and reference use | Do not promise editing until a provider/client supports image inputs. | Is prompt-only image generation acceptable for v1, or is reference-image editing required? |
| Provider budget | Require explicit text/image intent; at most three image-platform selections per Phase 3 call. No cost estimator or spend ceiling. | Cost ceiling and provider/model allowlist remain open. |
| Publication | Draft and save only; no direct social posting. | Is publication explicitly out of scope for v1? |
| Deployment | Keep local and loopback-only. | What access controls are required before any shared deployment? |

## 13. Implementation sequence

1. Phases 1–3 are implemented as a synchronous local POC with mocked-provider tests.
2. Revisit platform/language allowlists, evidence policy, plan editing, cost ceilings, and retry/resume behavior before expanding the workflow.
3. Before shared deployment, add and review authentication, authorization, rate limits, and deployment controls.
4. Continue verifying with mocked provider tests, hostile upload/path tests, generated OpenAPI review, and human review of real provider outputs.

Do not expose the workflow beyond loopback before access controls are implemented. Generated output remains unverified until a human reviews it.
