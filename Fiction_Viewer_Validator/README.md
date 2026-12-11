# Fiction Viewer Validator

Validates `.txt` files used by the Fiction Viewer.

## Checks performed

1. **Filename length**. The filename can contain up to 30 characters including `.txt`.
2. **ASCII text**. Only printable ASCII, tabs, and line breaks are allowed. Non-ASCII diagnostics give the byte values and offsets of the first five offenders and count the rest.
3. **"fiction viewer" string** (warning) — "Fiction Viewer" is an internal FSO feature name and must not appear in player-facing narrative text.
4. **Color spans** (warning). Close each opening tag, such as `$y{` or `$f{`, with its own `$}`. Spans can nest up to nine levels. Use literal quotation marks in fiction text.

## Usage
```bash
# Validate a single file
python Fiction_Viewer_Validator/fiction_viewer_validator.py path/to/story.txt

# Validate multiple files
python Fiction_Viewer_Validator/fiction_viewer_validator.py file1.txt file2.txt
```
