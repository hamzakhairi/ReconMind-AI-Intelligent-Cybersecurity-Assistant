# Workspace files and directories

Keywords: workspace, file, folder, directory, create, recreate, content, remove, delete, rename, move, list, tree

Use this skill for local files, working directory, listing a project tree,
creating paths, renaming, moving, and removing items.

- Use the workspace path as the base for local relative paths. Use
  `working_directory` for requests for the absolute current directory.
- Use `list_directory` for one directory and `directory_tree` when the user
  requests recursive listing. Report the actual result and any truncation.
- Use `create_file` for a new file. Pass the requested text as `content`
  when the user asks to write text into it. Report an existing path clearly
  when a file cannot be created without overwriting.
- A move, rename, or removal needs the application's approval prompt.
  Call the applicable tool to show that prompt. After a denial, stop that
  operation. Follow the user's exact paths.
