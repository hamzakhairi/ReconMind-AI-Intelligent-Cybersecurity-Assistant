# ReconMind AI — Intelligent Cybersecurity Assistant

ReconMind AI is an AI-powered, terminal-based cybersecurity assistant built with Python, LLM function calling, and Retrieval-Augmented Generation (RAG).

It combines tool execution, contextual conversation memory, skill retrieval, human-in-the-loop approval, and a modern Terminal User Interface (TUI) to assist with authorized cybersecurity workflows.

## Preview

![ReconMind AI Terminal Interface](images/tool.png)

## Features

- **AI-Powered Assistant** — Powered by GPT-OSS-120B through the Groq API.
- **Function Calling** — Connects the language model with Python-based tools.
- **Skill Retrieval** — Retrieves relevant Markdown-based knowledge and instructions.
- **Conversation Memory** — Maintains persistent conversation history and context.
- **Conversation Compaction** — Summarizes conversation history to reduce token consumption.
- **Human-in-the-Loop Approval** — Requests user confirmation before sensitive operations.
- **Real-Time Streaming** — Displays AI responses and command output in real time.
- **Interactive Terminal Interface** — Provides a modern terminal experience with Rich Markdown rendering.
- **Collapsible Tool Output** — Allows users to expand or collapse command results.
- **Workspace Management** — Provides a dedicated directory for generated files and operation results.
- **Error Handling** — Handles execution failures, rejected operations, and command timeouts.

## Technologies

| Technology | Purpose |
|---|---|
| Python 3.12 | Core programming language |
| Groq API | LLM inference |
| GPT-OSS-120B | Language model |
| OpenAI SDK | API communication and function calling |
| Rich | Markdown rendering and terminal formatting |
| Prompt Toolkit | Interactive terminal interface |
| RAG | Contextual skill retrieval |
| UV | Python dependency and environment management |
| JSON | Conversation history and structured tool results |

## Architecture

```text
User Input
    |
    v
Terminal User Interface
    |
    v
Message Processor
    |
    +----> Conversation History
    |
    +----> Skill Retriever
    |
    v
Language Model
    |
    +----> Natural Language Response
    |
    +----> Tool Call
              |
              v
        Tool Validation
              |
              v
        User Approval
              |
              v
        Tool Execution
              |
              v
        Tool Result
```

## Directory Structure

```text
ReconMind/
├── conversation/
├── core/
├── images/
│   └── tool.png
├── interface/
├── setting/
├── skills/
├── system_prompt/
├── tools/
├── tool_schema/
├── workspace/
├── main.py
├── retriever.py
├── workspace.py
├── pyproject.toml
├── uv.lock
├── .python-version
├── .env.example
├── .gitignore
└── README.md
```

## Directory Overview

| Directory | Description |
|---|---|
| `conversation/` | Manages persistent conversation history, tool results, and conversation summarization. |
| `core/` | Contains message processing, response handling, built-in commands, tool validation, and approval state management. |
| `images/` | Contains project screenshots and documentation assets. |
| `interface/` | Implements the interactive TUI, Markdown rendering, streaming output, and approval prompts. |
| `setting/` | Manages LLM configuration, API communication, and function registration. |
| `skills/` | Stores Markdown-based knowledge and contextual instructions. |
| `system_prompt/` | Defines the assistant's identity, behavior, and operational restrictions. |
| `tools/` | Contains Python implementations of available tools. |
| `tool_schema/` | Defines function-calling schemas and required parameters. |
| `workspace/` | Provides a designated working directory for generated files and operation results. |

## Main Files

| File | Description |
|---|---|
| `main.py` | Application entry point that launches the terminal interface. |
| `retriever.py` | Retrieves relevant skills based on the user's request. |
| `workspace.py` | Defines and manages the application's working directory. |
| `pyproject.toml` | Defines project metadata and Python dependencies. |
| `uv.lock` | Locks dependency versions for reproducible installations. |
| `.python-version` | Specifies the project's Python version. |
| `.env.example` | Provides a template for environment configuration. |
| `.env` | Stores local API credentials and application configuration. |
| `.gitignore` | Excludes sensitive and generated files from version control. |
| `debug.log` | Stores debugging information and execution diagnostics. |

## Installation

## Getting Started

### Prerequisites

Before installing ReconMind AI, make sure you have:

- Linux operating system (Ubuntu, Debian, or Kali Linux).
- Python 3.12 or higher.
- Git.
- UV package and environment manager.
- A Groq API key.
- A terminal with true-color support for the best experience.

### 1. Install System Requirements

Update your package manager and install the required system packages:

```bash
sudo apt update
sudo apt install -y git curl
```

### 2. Install UV

UV is a fast Python package and environment manager used to manage ReconMind's dependencies.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Restart your terminal or reload your shell configuration:

```bash
source ~/.zshrc
```

Verify the installation:

```bash
uv --version
```

### 3. Clone the Repository

```bash
git clone https://github.com/hamzakhairi/ReconMind-AI-Intelligent-Cybersecurity-Assistant.git

cd ReconMind-AI-Intelligent-Cybersecurity-Assistant
```

### 4. Install Python

Install the required Python version using UV:

```bash
uv python install 3.12
uv python pin 3.12
```

UV manages Python independently without replacing your system Python installation.

### 5. Install Project Dependencies

Install all dependencies defined in `pyproject.toml` and `uv.lock`:

```bash
uv sync --locked
```

This automatically:

- Creates the `.venv` virtual environment.
- Installs the required Python packages.
- Synchronizes dependencies using `uv.lock`.

There is no need to activate the virtual environment manually.

### 6. Configure Environment Variables

Create your local environment configuration:

```bash
cp .env.example .env
```

Open the configuration file:

```bash
nano .env
```

Configure your Groq API key and the remaining application settings.

You can obtain a Groq API key from:

https://console.groq.com/keys

Never commit your `.env` file or expose your API credentials.

### 7. Run ReconMind AI

From the project directory, execute:

```bash
uv run python main.py
```

UV automatically uses the project's virtual environment and installed dependencies.

## Global Terminal Command

You can configure a custom `recon` command to launch ReconMind AI from any directory without manually navigating to the project or activating the virtual environment.

### 1. Get the Project Path

Inside the ReconMind project directory, run:

```bash
pwd
```

Copy the returned absolute path.

### 2. Configure Zsh

Open your Zsh configuration file:

```bash
nano ~/.zshrc
```

Add the following function at the end of the file:

```bash
recon() {
    (
        cd "/path/to/ReconMind-AI-Intelligent-Cybersecurity-Assistant" || exit 1
        uv run python main.py "$@"
    )
}
```

Replace `/path/to/ReconMind-AI-Intelligent-Cybersecurity-Assistant` with your actual project path.

### 3. Reload the Shell Configuration

```bash
source ~/.zshrc
```

### 4. Launch ReconMind

You can now launch ReconMind AI from any directory:

```bash
recon
```

The function automatically:

1. Navigates to the ReconMind project directory.
2. Uses the UV-managed virtual environment.
3. Ensures project dependencies are synchronized.
4. Launches the terminal interface.
5. Preserves your original terminal working directory when ReconMind exits.

## Dependency Management

ReconMind uses UV to manage Python dependencies and maintain reproducible environments.

| Command | Description |
|---|---|
| `uv sync` | Install and synchronize project dependencies. |
| `uv sync --locked` | Install dependencies without changing the lockfile. |
| `uv add <package>` | Install and register a new dependency. |
| `uv remove <package>` | Remove a project dependency. |
| `uv pip list` | Display installed Python packages. |
| `uv lock` | Update the dependency lockfile. |
| `uv run python main.py` | Launch ReconMind AI. |

## Troubleshooting

### UV Command Not Found

Restart your terminal after installing UV or reload your shell configuration.

### Missing Dependencies

```bash
uv sync --locked
```

### Python Version Error

```bash
uv python install 3.12
uv python pin 3.12
uv sync
```

### API Authentication Error

Verify that your `.env` file exists and contains a valid Groq API key.

### Conversation Token Limit

Use the built-in `/resume` command to summarize conversation history and reduce token consumption. Very large histories may require additional compaction before summarization succeeds.

### Recon Command Not Found

Verify that the `recon()` function is correctly defined in `~/.zshrc`, then reload it:

```bash
source ~/.zshrc
```

## Security Notice

Run ReconMind with normal user privileges. Do not launch the assistant with sudo or provide unrestricted access to privileged services.

Always review requested operations before approving them.

## Built-in Commands

| Command | Description |
|---|---|
| `/help` | Display available commands. |
| `/clear` | Clear conversation history. |
| `/resume` | Summarize conversation history to reduce token consumption. |
| `/exit` | Exit ReconMind AI. |

## Keyboard Shortcuts

| Shortcut | Description |
|---|---|
| `Ctrl+O` | Expand or collapse command output. |
| `Ctrl+X` | Stop a running command. |
| `Ctrl+C` | Exit the application. |
| `F2` | Enable text selection and copy mode. |

## Available Tools

Each tool is documented individually with its purpose, parameters, return values, and usage restrictions.

### execute_command

Executes approved commands and returns structured execution results.

| Parameter | Type | Description |
|---|---|---|
| `command` | String | Command requested by the user. |
| `reason` | String | Explanation of why the operation is necessary. |

The execution mechanism supports:

- Interactive user approval.
- Real-time output streaming.
- Command timeouts.
- Process termination.
- Structured execution results.
- Error reporting.

## Security Considerations

ReconMind incorporates several security-oriented mechanisms:

- Human approval for sensitive operations.
- Restricted subprocess environment variables.
- Dedicated working directory.
- Command execution timeouts.
- Protection against automatic execution of instructions found in retrieved content.
- Separation of API credentials from source code.

These mechanisms are not a complete security sandbox. Users should review commands before approving them and run the application with limited privileges in a controlled environment.

## Disclaimer

ReconMind AI is developed for educational purposes, cybersecurity research, and authorized security testing.

Only use this software on systems that you own or have explicit permission to test.

The user is responsible for reviewing and approving operations performed through the assistant.

## Author

Developed by Hamza Khairi.

- GitHub: [hamzakhairi](https://github.com/hamzakhairi)
- Website: [spidersec.dev](https://spidersec.dev)
