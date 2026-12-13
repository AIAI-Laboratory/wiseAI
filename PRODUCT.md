# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Existing FastAPI-served web app; frontend components are being moved to React with Mantine and bundled into static assets.

## Users

Content creators and marketers preparing social media posts from a brief and source materials.

## Product Purpose

WiseAI provides AI-assisted tools for preparing, researching, and producing content. Success means users can prepare the context and materials needed for a content task and review outputs when the full workflow is available.

## Positioning

The intended workflow keeps user-provided facts, source research, and generated content distinct, with review points between stages. The full content workflow is not implemented yet.

## Operating Context

Users enter a post objective, audience, platform, language, and optional product or brand context, then attach source documents and notes. The current Bài đăng page is a local web interface.

## Capabilities and Constraints

- Independent APIs exist for Q&A, web search, research, image generation, file intake, and source normalization.
- There is no API that coordinates the full content workflow or stores content runs.
- The current interface must not imply that AI processing has occurred or invent AI output.
- Supported intake formats are TXT, MD, PNG, and JPEG. Existing documented limits are 10 files, 10 MiB per file, and 25 MiB total.
- The API is intended for local loopback use and has no authentication.

## Brand Commitments

- The product name is WiseAI.
- The user requested a light macOS-inspired interface, referencing Antigravity.
- The user selected React with Mantine for the Bài đăng interface.

## Evidence on Hand

- WiseAI brand mark and favicon are in `assets/brand/`.
- Product and API constraints are documented in `docs/01-goals-and-scope.md`, `docs/02-system-architecture.md`, `docs/05-api.md`, and `docs/06-content-workflow-spec.md`.
- No approved user case studies, testimonials, or performance claims are available.

## Product Principles

- Keep the user's brief and source materials explicit.
- Distinguish available functionality from planned workflow stages.
- Do not present generated content as real before a connected API returns it.
- Keep users in control of source materials and review.

