# Workspace commands and approval

Keywords: shell, execution, command, pwd, ls, wc, git

Use this skill when the user requests a workspace command or when a supported
command helps verify a workspace result.

- Supported read-only commands include `pwd`, `ls [-a] [-l] [directory]`,
  `wc -l <file>`, `git branch --show-current`, or `git log --oneline [-n count]`.
  For local socket inventory, use `ss -lnt` for TCP or `ss -lnu` for UDP.
- The shell commands `mkdir <directory>`, `touch <new-file>`,
  `mv <source> <destination>`, `rm <file>`, and `rmdir <empty-directory>`
  can change workspace files.
- Validated read-only commands can run automatically when the classifier
  confirms them. Workspace changes and inconclusive classifications show the
  exact command and workspace and wait for approval.
- Supply one command and workspace paths. The shell tool rejects unsupported
  commands and flags. A denied command ends that operation.
- Report the actual output or error. Do not claim a workspace change succeeded
  if its tool response reports an error.
