## Project Structure

```text
➜  ai-agent git:(main) ls -la
total 80
drwxrwxr-x  .
drwxrwxr-x  ..
drwxrwxr-x  conversation
drwxrwxr-x  core
-rw-rw-r--  debug.log
-rw-rw-r--  .env
drwxrwxr-x  .git
-rw-rw-r--  .gitignore
drwxrwxr-x  interface
-rw-rw-r--  main.py
drwxrwxr-x  __pycache__
-rw-rw-r--  retriever.py
drwxrwxr-x  setting
drwxrwxr-x  skills
drwxrwxr-x  system_prompt
drwxrwxr-x  tools
drwxrwxr-x  tool_schema
drwxrwxr-x  .venv
drwxrwxr-x  workspace
-rw-rw-r--  workspace.py

```

### Directory Overview

| Directory | Description |
|---|---|
| `conversation/` | Manages persistent conversation history, including user messages, assistant responses, and tool results. |
| `core/` | Contains the main agent logic, message processing, response handling, tool-call validation, and approval state management. |
| `interface/` | Contains the interactive Terminal User Interface (TUI), including user input, formatted output, and approval prompts. |
| `setting/` | Manages LLM configuration, API communication, streaming responses, function registration, and application settings. |
| `skills/` | Stores Markdown-based knowledge and instructions that provide contextual guidance to the AI assistant. |
| `system_prompt/` | Defines the assistant's identity, behavior, operational rules, and restrictions. |
| `tools/` | Contains the Python implementations of the tools available to the assistant. |
| `tool_schema/` | Defines function-calling schemas, including tool names, descriptions, parameters, and required arguments. |
| `workspace/` | Provides a designated working directory for files, operation results, and generated artifacts. |

### Main Files

| File | Description |
|---|---|
| `main.py` | Application entry point responsible for launching the terminal interface. |
| `retriever.py` | Retrieves relevant skills based on the user's request using keyword-based retrieval. |
| `workspace.py` | Defines and manages the application's working directory. |
| `debug.log` | Stores debugging information for monitoring application behavior and troubleshooting errors. |
| `.env` | Stores environment variables, API credentials, and application configuration. |
| `.gitignore` | Defines files and directories excluded from Git version control. |

### Available Tools

Each tool is documented individually with its purpose, parameters, return values, and usage restrictions.