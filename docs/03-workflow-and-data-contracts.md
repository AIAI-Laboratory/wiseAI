# API flows and data contracts

The API contracts live in the [API reference](05-api.md). This page records the flows of currently exposed API operations.

## Current request flows

- **Q&A:** the API sends the question to the configured text model and returns its answer. It does not search the web or retain the conversation.
- **Search:** the API sends the query to Tavily and returns the filtered results. It does not ask the text model to summarize them.
- **Research:** the API runs one web search, then sends the question and search excerpts to the text model. It returns the answer and the same source records. If search returns no usable sources, the API returns `No relevant sources were found.` and an empty source list.
- **Image generation:** the API sends one prompt to the configured image model and returns the image URL and/or base64 data. It does not download or store the image.

These calls are request/response operations. Content-workflow endpoints are not currently exposed by the API.

## Content workflow separation

The content-workflow implementation remains separate from the API. It is not registered as an endpoint; only Q&A, Search, Research, and Image are exposed as independent provider tools.
