# Fiction Viewer Validator

Validates `.txt` files used by the Fiction Viewer.

## Checks performed

1. **Filename length**. The filename can contain up to 30 characters including `.txt`.
2. **ASCII text**. Only printable ASCII, tabs, and line breaks are allowed. Non-ASCII diagnostics give the byte values and offsets of the first five offenders and count the rest.
3. **"fiction viewer" string** (warning) — "Fiction Viewer" is an internal FSO feature name and must not appear in player-facing narrative text.
4. **Color spans** (warning). Close each opening tag, such as `$y{` or `$f{`, with its own `$}`. Spans can nest up to nine levels. Use literal quotation marks in fiction text.

## Usage

Install NeuralFS from the checkout with `python -m pip install -e .`, then validate one or more files.

```sh
fiction-validate missions/Demo_missions/general_demo_story.txt
```

The command exits with status 1 on an error and 0 if all inputs pass. Warnings are included in the report. [Fiction Viewer text styling](<../Documentation/FSO and fs2 format/text_styling_guide.txt>)
