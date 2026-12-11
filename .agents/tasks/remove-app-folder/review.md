# Removal of app folder / icon folder feature

The two commits (ffa9bed, c9d613d) remove the app-folder implementation from source and tests. A search of `src/` and `tests/` for folder, `is_folder`, `folder_children`, `folderGroup`, `folderItem`, `dragFolder` and "drag icons here" finds only the home-directory folder feature. That feature (`HomeDirFolderIcon`, `pinned_home_folders`, "Add Folder..." menu) is a separate filesystem feature, not an app group. I treated it as out of scope. The coder reported ruff clean and 734 passed, 8 skipped. I did not re-run either.

Watch for: `doc/README.md` still advertises app folders and a `[pinned.folders]` config example (confirmed). The working tree has uncommitted edits to `trash_icon.py` and `test_dock_config_watch.py` that are unrelated to this task (confirmed).

**Verdict**: NEEDS_CHANGES

## High-level view

Code, state, tests and most spec text are cleaned up. The doc set was not fully swept: `doc/README.md` still lists "Folder Support — Group multiple apps in expandable folder popups" and shows a `[pinned.folders]` config table that no longer exists in config handling. The user explicitly asked for doc references to go.

The working tree also holds two uncommitted, unrelated changes: a pixmap initialisation in `TrashIcon` and a polling rewrite of a flaky watcher test. They are not part of the commits under review. They should be committed separately or dropped so the removal change stays clean.

<details>
<summary>Issues (3)</summary>

1. **README still documents app folders** (confirmed) — Remove feature item 11 "Folder Support" from `doc/README.md` line 28 and renumber. Remove the `[pinned.folders]` example at line 158.
2. **Unrelated uncommitted changes** (confirmed) — `src/linxdock/trash_icon.py` and `tests/test_dock_config_watch.py` have uncommitted edits unrelated to folder removal. Split them out or revert them.
3. **Ambiguous folder-popup wording in docs** (possible) — `doc/UI_UX_DESIGN.md` §6 "Folder Popup Appear Animation" and `doc/ARCHITECTURE.md` line 435 "Custom dialog to create folder" may describe either the home-folder feature or the removed one. Check them and reword so they refer clearly to home-directory folders if kept.

</details>

<details>
<summary>Details</summary>

## Stale feature list and config sample in README

`doc/README.md` was not touched by either commit. Item 11 of the advanced features and the `[pinned.folders]` TOML block both describe app grouping. The config sample would mislead users into writing a section the loader no longer reads. Confirmed by grep of the working tree.

## Uncommitted edits outside the task

`TrashIcon` gains an eager `_pixmap` load before `update_icon()`, and `test_watcher_fires_on_file_write` changes from a fixed 1.5 s wait to a 5 s poll. Neither relates to folders. Since the coder's recorded test run was on the committed tree, these edits are not covered by the reported 734 passed result.

</details>

<details>
<summary>File map</summary>

Full diff: `git diff f9d9d4f..HEAD`. Source and tests were cleaned in ffa9bed. The docs (CHANGELOG, ARCHITECTURE, PREFERENCES_SPEC, SPEC, UI_UX_DESIGN) were cleaned in c9d613d. `doc/README.md` was missed.

</details>
