# Model setup and API troubleshooting

Keywords: model, llm, api, groq, gemini, openai, streaming, quota, billing, 429, 401

Use this skill for provider selection, model configuration, streaming errors,
API keys, quota, billing, and temporary rate limits.

- `/model` lists configured model IDs. `/model <id>` selects one.
- Model entries are defined in the project's model JSON settings. Provider
  keys belong in environment variables or the ignored local settings.
  Refer to key names and never ask users to paste secrets into chat.
- For a temporary rate limit, respect the provider's reported wait time.
  For quota, billing, or authentication errors, report the indicated cause.
- `/reload` refreshes model settings. Restarting the CLI loads code changes.
