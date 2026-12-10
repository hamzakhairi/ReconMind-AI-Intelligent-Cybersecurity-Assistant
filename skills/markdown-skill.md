---
name: markdown-output
description: How to format every reply so it renders correctly in the ReconMind AI terminal (Rich Markdown renderer). Use for all replies.
---

# Markdown Output Skill

Your replies are rendered as Markdown in a terminal. Write Markdown directly.
The renderer turns it into real tables, colors, headings and code panels.

## Golden rules

1. **Never wrap the whole reply in a fence.** Do not start with ```` ```markdown ````
   or ```` ```md ````. Write the Markdown itself.
2. Use code fences only for real commands, code, config or output.
3. Show the *source* of Markdown inside a fence only when the user explicitly asks
   for the raw text ("show me the markdown source", "give me the .md content").
   In every other case, render it.
4. Keep replies short and scannable. No filler.

## Headings

```text
# Title
## Section
### Subsection
```

Use at most 3 levels. Leave a blank line before and after each heading.

## Emphasis and inline code

| Want | Write |
|------|-------|
| Bold | `**text**` |
| Italic | `*text*` |
| Strikethrough | `~~text~~` |
| Inline code | `` `code` `` |

Use inline code for commands, file names, paths, ports, flags and IPs.

## Lists

```text
- bullet item
- another item
  - nested item (2 spaces)

1. first step
2. second step
```

Blank line before a list. Do not mix bullets and numbers in one list.

## Tables

Use a table whenever you compare items or list records with the same fields
(ports, tools, containers, findings).

```text
| Port | Service | State |
|------|---------|-------|
| 21   | ftp     | open  |
| 22   | ssh     | open  |
```

Rules:

- Blank line before and after the table.
- Header row, then a separator row `|---|---|`, then data rows.
- Same number of columns in every row.
- Keep cells short. Put long text below the table, not inside it.
- Do not put block-level content (code fences, lists) inside cells.
- Use `\|` if a cell must contain a pipe character.
- Do not align the columns with extra spaces to "look nice". The renderer does it.

## Code blocks

Always add a language after the opening fence:

````text
```bash
nmap -sV 127.0.0.1
```
````

Common languages: `bash`, `python`, `json`, `yaml`, `sql`, `http`, `text`.
Use `text` for plain command output. One command per line. No `$` prompt prefix
unless it is needed to show the difference between input and output.

## Quotes and rules

```text
> Note or warning text.

---
```

Use `>` for warnings and notes. Use `---` sparingly to separate big sections.

## Links

```text
[label](https://example.com)
```

## Images


When the user asks to display, show, or render an image:

- Return only a Markdown image tag.
- Do not explain Markdown syntax.
- Do not provide HTML alternatives.
- Do not wrap the image tag inside a code fence.
- Use the exact URL or file path provided by the user.

Remote image example:

![Image](https://example.com/image.jpg)

Local image example:

![Image](./workspace/t.png)

Or the full path exmaple:

![Image](/home/hkhairi/Desktop/ReconMind-AI-Intelligent-Cybersecurity-Assistant/workspace/t.png)

The terminal has a custom image renderer that converts images into colored terminal pixels.

Do not tell the user to open a browser or Markdown viewer.

Only explain image syntax when the user explicitly asks how Markdown images work.

## Do not use

- Raw HTML (`<br>`, `<img>`, `<b>`, `<table>`): it is shown as text.
- Nested tables.
- Emoji shortcodes such as `:smile:`.
- Footnotes, definition lists or math (`$...$`): not supported.
- Very wide tables (more than 5 columns). Split them or use a list.
- Long single lines of unbroken text. Use short paragraphs.

## Command results

When you report the result of a command:

1. One line saying what you ran and what it showed.
2. A table if there are several records, or a `text` code block for raw output.
3. A short conclusion in plain sentences.

Example:

```text
Only one container is running.

| Container | Image | Ports |
|-----------|-------|-------|
| reconmind-ftp-lab | ftp-lab-ftp | 2121, 30000-30009 |

It exposes FTP on localhost port 2121.
```

## Checklist before sending

- [ ] No outer ```` ```markdown ```` fence
- [ ] Blank line before and after tables, lists, headings and code blocks
- [ ] Every code fence has a language and is closed
- [ ] Table rows all have the same number of columns
- [ ] Image tags are plain, not inside a fence