# API flows and data contracts

The API contracts live in the [API reference](05-api.md). This page records how the current operations compose and how they relate to the planned main product flow.

## Current request flows

- **Q&A:** the API sends the question to the configured text model and returns its answer. It does not search the web or retain the conversation.
- **Search:** the API sends the query to Tavily and returns the filtered results. It does not ask the text model to summarize them.
- **Research:** the API runs one web search, then sends the question and search excerpts to the text model. It returns the answer and the same source records. If search returns no usable sources, the API returns `No relevant sources were found.` and an empty source list.
- **Image generation:** the API sends one prompt to the configured image model and returns the image URL and/or base64 data. It does not download or store the image.

These calls are request/response operations. They do not create a run, save state, or resume after failure.

## Planned main flow

The product direction is to connect a brief to research and review, then content and image generation. The exact steps and their inputs and outputs are not settled. Before implementing orchestration, define at least:

- The brief fields and validation rules.
- Which research sources the flow uses and how it handles no results.
- Whether a human approval step is required and what is approved.
- The content and image outputs, and how they refer to each other.
- Whether runs and artifacts are stored, and how failures, retries, and cancellation work.

Search excerpts are external, untrusted data. Research asks the model to treat them as reference material rather than instructions and to cite factual claims, but the API does not validate those citations mechanically.
