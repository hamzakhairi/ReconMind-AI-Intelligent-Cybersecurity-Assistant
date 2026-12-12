# ReconMind

A Python terminal agent for working with local projects. ReconMind streams
Markdown replies, searches local skills, and uses MCP tools for workspace
operations. It supports Groq, OpenAI, and Gemini model profiles.

![ReconMind startup screen with its logo, active model, and bottom input](docs/screenshots/startup.png)

## Run it

From the project directory, put `GROQ_API_KEY=your-key` in `.env` or export
`GROQ_API_KEY` in your shell. Then run:

```sh
uv run ai-agent
```

`uv run python main.py` opens the same UI. The default is
`openai/gpt-oss-120b` on Groq. Set `AI_AGENT_MODEL` in `.env` to choose a
different Groq startup model.

Try `/pwd` to see the active workspace, `/skills` to browse the skill library,
or type `/r` to see matching commands. Use Up/Down to select a suggestion and
Tab to complete it.

![Command suggestions above the input as the user types /r](docs/screenshots/command-menu.png)

## Use an OpenAI GPT model

Set `OPENAI_API_KEY` in your shell or `.env`. In the CLI, run `/reload`
if it's already open, then `/model gpt-5.4-mini`. The supplied model list
includes this OpenAI entry alongside the Groq models.

## Use a Gemini model

Set `Gemini_API_Key` in your shell or `.env`. In the CLI, run `/reload`
if it's already open, then `/model gemini-3.5-flash-lite`.

## Add or change a model

Edit the JSON list in `config/setting-model.json`. Each Groq entry needs a
`model` ID and can reuse `GROQ_API_KEY`. To store literal keys, use
`config/setting-model.local.json`, which Git ignores and which takes precedence
over the shared list. A model on another OpenAI-compatible provider also needs
its HTTPS `base_url`.

```json
[
  {"model": "openai/gpt-oss-20b", "api_key": "your-groq-key"},
  {
    "model": "your-provider-model-id",
    "api_key_env": "OTHER_PROVIDER_API_KEY",
    "base_url": "https://api.example.com/v1"
  }
]
```

Run `/reload` to pick up configuration changes, then `/model` to list models
or `/model <id>` to select one. The selected provider receives the current
conversation when you send a message. Use `/new` for a fresh conversation.

## Keyboard and commands

| Input | Action |
| --- | --- |
| Enter | Send a prompt |
| Alt+Enter or Ctrl+J | Add a line |
| Ctrl+P / Ctrl+N | Browse prompt history |
| Mouse wheel, Page Up / Page Down, or Up / Down with an empty composer | Scroll the transcript |
| Ctrl+End | Jump to the latest reply |
| Tab | Complete a command or model ID |
| Esc or Ctrl+C | Cancel a response or clear a draft |
| Ctrl+D with an empty composer | Quit |
| `/help` | List commands |
| `/retry` | Resend the last prompt with its original conversation context |
| `/clear` | Clear the transcript display |
| `/new` | Reset the saved conversation and keep its system messages |
| `/exit` | Quit |

## Conversation history

The terminal loads `src/conversation/messages.json` on startup. Completed
turns save the user message, assistant replies, and any tool calls and results
in the same JSON list. The next request includes that saved history. Set
`CONVERSATION` in your shell or `.env` to use a different file. `/clear`
only clears the screen.

## Search skills

Use `/skills` to list available skills and `/skill <keywords>` to open the
closest match. For example, `/skill ftp downloads` opens the local FTP skill.
The agent also searches for a relevant skill before model-assisted replies.

Built-in Markdown skills live in `src/retriever/skills/`. Add a Markdown
file to the workspace's `skills/` folder to use your own guidance. A file
with the same name replaces the built-in skill for that workspace. The
retriever picks up edits on the next search.
Add a `Keywords:` line to control matching. A skill without keywords
matches on its title and filename.

![The workspace commands and approval skill displayed in the transcript](docs/screenshots/skill-search.png)

## List workspace files

Ask “List the files in this directory” or “List files recursively in `src`”.
The agent can call the filesystem MCP server's `list_directory` and
`directory_tree` tools and use their results in its reply. Start the CLI
from the directory you want to use as the workspace.

Use `/files`, “List all files”, or “List the files in the workspace” to list
the workspace root directly through MCP.

Use `/pwd` to show the absolute workspace path. The agent can create new
files with text and create directories. Before moving or removing an item, it
shows the exact path and waits for `/approve` or `/deny`. Esc cancels the
request. Removal supports individual files and empty directories.

## FTP

Use `/ftp <host> [port]` with a hostname or IP address. Use port 21 by default
or enter a custom port such as `/ftp localhost 2121`. The terminal
prompts for the username and then a masked password. It sends credentials
to `ftp_connect` through a local stdio MCP session. Remote FTP connections
require approval. Use `/ftp-list` to list the
current remote directory, or pass a remote path such as `/ftp-list /ftp/files`.
Use `/ftp-cd <remote-directory>` to change directories and `/ftp-close` to
disconnect.

- `/ftp-read <remote-file>` displays remote text in the terminal.
- `/ftp-download <remote-file> [local-name]` saves under `workspace/ftp`.
- `/ftp-upload <local-name> [remote-file]` sends a file from `workspace/ftp`.

Uploads and downloads wait for `/approve` or `/deny`. Downloads preserve
existing local files. Quote paths that contain spaces.

## Approved workspace commands

Use `/shell <command>` or ask the agent to run a supported command. Validated
read-only commands run automatically when the classifier confirms them.
Workspace changes and uncertain or unavailable classifications require
approval. Review the command and working directory, then enter `/approve`
or `/deny`, or use the approval panel above the composer. In the panel,
use Up/Down and Enter, or press `y` to allow once and `n` or Esc to decline.
The CLI calls
`shell_excute` on the stdio MCP server at `src/functions/shell/shell_excute.py`.
The classifier defaults to Groq's `openai/gpt-oss-20b`. Set
`AI_AGENT_APPROVAL_MODEL` in `.env` to another configured model ID.
Use `/skill shell execution` for supported commands and `/skill ftp` for FTP.

![The approval panel showing the proposed command, working directory, and Allow once or Decline](docs/screenshots/approval-panel.png)

The screenshot shows a pending request to create `screenshot-demo.txt`.
Press Esc to decline a request like this without creating the file.

## Add another MCP service

1. Add a Python MCP module under `src/functions`. Register your functions in
   FastMCP and call `mcp.run()` when the module is run as a script.
2. Add a service entry in `config/services.json`. Set `module` to the Python
   module path, `port` to its default port, and `tools` to the MCP tool names
   the model can call after the service connects.
3. Restart the CLI and use `/service <name> localhost [port]`.

The login tool follows the `<name>_connect(host, port, user, password)`
convention. It should raise an error if connection or authentication fails.
Use `<name>_quit` for a disconnect tool and call it with
`/service-close <name>`.

The default launcher uses Node.js and `npx` to run
`@modelcontextprotocol/server-filesystem`. Set `FILESYSTEM_MCP_COMMAND` to
an existing filesystem server command if you already have a local installation.
The CLI supplies the workspace path as the final argument.

<details>
<summary>Original project outline</summary>

```text
sec-agent/
├── README.md
├── pyproject.toml              # dependencies
├── .env.example                # ANTHROPIC_API_KEY=...
├── config/
│   ├── settings.yaml           # model name, timeouts, rate limits
│   ├── scope.yaml              # ALLOWED targets (domains, IPs, CIDRs)
│   └── out_of_scope.yaml       # explicitly forbidden targets
├── src/
│   ├── main.py                 # CLI entry point
│   ├── agent/
│   │   ├── loop.py             # agent loop: prompt → tool call → result → repeat
│   │   ├── prompts/
│   │   │   ├── system_base.md
│   │   │   ├── code_review.md
│   │   │   ├── bug_bounty.md
│   │   │   └── network_enum.md
│   │   └── memory.py           # saves notes and findings between runs
│   ├── guardrails/
│   │   ├── scope_guard.py      # blocks any target not in scope.yaml
│   │   ├── rate_limiter.py     # no hammering targets
│   │   └── approval.py         # asks you before risky or active actions
│   ├── tools/
│   │   ├── registry.py         # registers tools for the agent
│   │   ├── code/
│   │   │   ├── read_repo.py    # list/read files
│   │   │   ├── static_scan.py  # runs semgrep, bandit, eslint, etc.
│   │   │   ├── dep_audit.py    # pip-audit, npm audit, trivy
│   │   │   ├── secrets_scan.py # gitleaks / trufflehog
│   │   │   └── apply_patch.py  # applies fixes on a new git branch
│   │   ├── recon/
│   │   │   ├── subdomains.py   # subfinder, amass (passive)
│   │   │   ├── http_probe.py   # httpx
│   │   │   ├── tech_detect.py  # whatweb / wappalyzer
│   │   │   └── wayback.py      # old URLs, JS file endpoints
│   │   └── network/
│   │       ├── port_scan.py    # nmap wrapper
│   │       ├── service_enum.py # service/version detection
│   │       └── dns_enum.py     # dig / dnsx
│   ├── parsers/                # turn raw tool output into clean JSON
│   │   ├── nmap_parser.py
│   │   ├── semgrep_parser.py
│   │   └── httpx_parser.py
│   └── reporting/
│       ├── finding.py          # Finding model (title, severity, evidence, fix)
│       ├── report_builder.py   # Markdown/PDF report
│       └── templates/
│           ├── bugbounty_report.md.j2
│           └── code_review.md.j2
├── workspace/                  # agent works here, never outside it
│   ├── repos/                  # cloned code to review
│   └── targets/                # one folder per program/target
│       └── example-program/
│           ├── scope.md        # copy of the program's rules
│           ├── raw/            # raw tool output
│           ├── notes.md
│           └── findings/
├── logs/
│   └── audit.log               # every command the agent ran, with timestamp
└── tests/
    ├── test_scope_guard.py
    ├── test_parsers.py
    └── fixtures/               # sample nmap/semgrep outputs
```

</details>
