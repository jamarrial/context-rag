A test reads every import under `app/` and fails when a file reaches past the layer below it, or when code outside `app/llm` imports a model provider.
