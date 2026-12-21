<img src="folioshift.svg" width="72" alt="FolioShift logo">

# FolioShift PDF

Move a checkbox and its label together, edit a sentence in place, or mark up a form. FolioShift is a local desktop editor for Windows x64. It requires no account and does not upload your documents.

**[Download the Windows ZIP](https://github.com/mroolunn/folioshift-pdf/releases/latest/download/FolioShift-PDF-Windows-x64.zip)** · [Release notes](https://github.com/mroolunn/folioshift-pdf/releases) · [Report a problem](https://github.com/mroolunn/folioshift-pdf/issues)

![FolioShift with two form rows selected and page thumbnails on the right](preview.png)

## Start on Windows

1. Download the ZIP and choose **Extract All** in File Explorer.
2. Open the extracted folder and run **FolioShift PDF.exe**. Keep the **_internal** folder beside the executable. The portable build is unsigned.
3. Drop a PDF into the window. Documents open in **Read** mode.
4. Pick a tool on the left. Use **Save a copy** to write a separate PDF. Open that copy to continue later.

## Move or delete several items

Choose **Select & move**. Start in blank space and drag a rectangle across the objects. The blue outlines and selection count show what will change. Ctrl-click or Shift-click to add or remove individual objects. Use a rectangle around a checked box to include both its outline and its tick.

Drag any selected object to move the group. Use the arrow keys for a one-point adjustment or Shift with an arrow for ten points. **Delete selection** or the Delete key removes the entire group. Ctrl+Z reverses the last group operation in one step.

Selections stay on one page. Supported objects include text spans, simple vector drawings, checkbox form fields and ticks added in FolioShift. If the app cannot safely isolate a drawing, try including all parts of the box. A status message explains rejected changes.

## Tools and shortcuts

| Tool | How to use it |
| --- | --- |
| Read | Drag to pan. Scroll between pages or use Page Up and Page Down. Ctrl+wheel zooms. |
| Pages | Toggle the thumbnail panel on the right. Click a preview to jump to its page. |
| Find | Ctrl+F focuses search. Enter advances through matches. |
| Edit text | Click a line and type. Change the font, size, style or color above the page. Enter applies the edit. Esc cancels it. |
| Add text | Click the starting point, type and press Enter. |
| Delete text | Click a text span to remove it. |
| Highlight | Click a text span to add or remove a FolioShift highlight. |
| Add tick | Click a spot to place a tick. Click the tick again to remove it. |
| Remove marks | Click an outlined circle, box or line to remove it. |
| Select & move | Ctrl+A selects supported objects on the current page when the canvas has focus. Esc clears the selection. |
| File and history | Ctrl+O opens a PDF. Ctrl+S saves a copy. Ctrl+Z and Ctrl+Y undo and redo. |

## Before sharing a PDF

Review your saved copy in another viewer. Font substitution can change letter shapes and spacing. Edits do not reflow paragraphs. A single line may contain multiple spans. Rotated text, complex scripts, overlapping paths and some linked objects may be unsupported. Image-only scans require a separate OCR step. Changing a hidden OCR layer leaves the scanned image visible.

Password-protected documents must be unlocked separately. Files with signature flags or editing restrictions may open read-only. FolioShift does not validate digital signatures. Do not use these editing tools for confidential redaction.

## Run and build from source

Use Windows x64 and Python 3.12. From the repository directory in PowerShell, run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe editor.py
```

Run the smoke tests and build a portable folder with

```powershell
.\.venv\Scripts\python.exe editor.py --self-test
.\.venv\Scripts\python.exe test_selection.py
.\.venv\Scripts\python.exe -m PyInstaller FolioShift.spec
```

The output is in `dist\FolioShift PDF`. The tests generate a temporary checklist and exercise mixed selection, movement, deletion, undo, checkbox fields and PDF round trips. Use `test_selection.py --preview` to regenerate the screenshot on a Windows desktop.

## Contributing

Include the Windows version, app version and steps to reproduce when filing an issue. Use a synthetic PDF with no identifying information. Run both tests before submitting a change.

## License

FolioShift PDF is released under the [GNU Affero General Public License v3.0](LICENSE). See [Third-party notices](NOTICE.md) for dependencies and source links.
