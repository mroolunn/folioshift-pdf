<img src="folioshift.svg" width="72" alt="FolioShift logo">

# FolioShift PDF

**1.1.4 · Windows x64**  |  [မြန်မာဘာသာ အသုံးပြုနည်း](GUIDE-MM.md)  |  [Release notes](https://github.com/mroolunn/folioshift-pdf/releases/tag/v1.1.4)

Edit PDFs offline. Fill forms, clean up a photographed signature, edit Myanmar and English text, arrange pages and copy checklists between pages. Your files stay on your computer. No sign-in is required.

## Download for Windows

| Choose one | How it works |
| --- | --- |
| **[Download Windows Installer (.msi)](https://github.com/mroolunn/folioshift-pdf/releases/download/v1.1.4/FolioShift-PDF-Setup-x64.msi)** | Install for your Windows account. Open FolioShift PDF from the Start menu. |
| **[Download Portable (.exe)](https://github.com/mroolunn/folioshift-pdf/releases/download/v1.1.4/FolioShift-PDF-Portable-x64.exe)** | Keep a single file on your PC or USB drive. Double-click it to run without installing. |

Both editions include the same tools. Choose just one. No archive extraction or separate Python installation is needed. These builds are unsigned, so Windows may display an unknown publisher warning. The [release page](https://github.com/mroolunn/folioshift-pdf/releases/tag/v1.1.4) lists the SHA-256 checksums for both files.

**မြန်မာအသုံးပြုသူများအတွက်** တပ်ဆင်သုံးချင်ရင် Windows Installer ကို ရွေးပါ။ တိုက်ရိုက်ဖွင့်သုံးချင်ရင် Portable ကို ရွေးပါ။ အက်ပ်ထဲမှာ F1 နှိပ်ပြီး မြန်မာလမ်းညွှန်ကို ဖတ်နိုင်ပါတယ်။

[Report a problem](https://github.com/mroolunn/folioshift-pdf/issues) · [All releases](https://github.com/mroolunn/folioshift-pdf/releases) · [Support development](https://buymeacoffee.com/oungmrooluw)

### Code signing policy

The [code signing policy](CODE_SIGNING.md) covers the portable EXE, the installer MSI and the app inside it. We plan to use the SignPath Foundation program for future releases. Version 1.1.4 remains unsigned. [View Windows builds and test results](https://github.com/mroolunn/folioshift-pdf/actions/workflows/windows.yml).

## FolioShift PDF 1.1.4 in Windows

![FolioShift PDF 1.1.4 showing a cropped signature on a sample project handover, with page thumbnails and the Sign tool visible](docs/screenshots/v1.1.4/workspace.png)

The sample signature above was cropped and placed with **Forms → Sign**. Its transparent background lets the color of the approval panel show through.

[Home screen](docs/screenshots/v1.1.4/home.png) · [Dark mode](docs/screenshots/v1.1.4/dark.png) · [Myanmar text example](docs/screenshots/v1.1.4/myanmar.png)

## Crop a signature in 1.1.4

Choose **Sign → From image** and open your photo. Click **Crop** and drag a frame around the signature. Move the frame by dragging inside it, or resize it using a corner or edge. The dimensions are shown in pixels. If you already selected an area with a manual tool, **Crop** starts with a frame around that selection.

Click **Apply crop** or press **Enter** to keep the framed area. **Esc** cancels the frame. You can crop again, undo with **Ctrl+Z**, redo with **Ctrl+Y**, or use **Reset** to return to the full original. Cropping turns off **Trim margins** to preserve the padding you chose. You can turn it back on to trim transparent borders. Only the finished image is placed in the PDF. The original photo stays unchanged.

![A crop frame with eight resize handles around the sample ink in FolioShift PDF 1.1.4](docs/screenshots/v1.1.4/crop.png)

## Clean up a signature image

![The cropped image on the transparency grid with the Restore brush selected](docs/screenshots/v1.1.4/signature.png)

1. Choose **Sign → From image** and drop in a still PNG, JPEG, WebP or BMP. For freehand ink, use **Draw by hand**.
2. For a photo of ink on paper, click **Remove background**. Adjust **Strength** to reduce shadows or retain faint lines. Skip this step if your PNG is already transparent. Press and hold **Hold for original** to compare the edited and original images. White and dark previews only change the display.
3. **Magic wand** selects similar pixels. Set **Tolerance** before clicking and turn off **Contiguous pixels only** to select matching pixels across the image. **Rectangle** and **Lasso** outline an area. Shift adds to the selection and Alt subtracts. Choose **Erase selected** (Delete), **Keep only**, **Crop** or **Deselect** before continuing.
4. Zoom in and use **Eraser** or **Restore** for small corrections. Changing the automatic strength preserves manual edits. Ctrl+Z undoes an edit and Ctrl+Y redoes it. **Trim margins** cuts away transparent borders.
5. Set the width (72 points per inch) and choose **Use signature**. Move the pointer over the PDF, adjust size with + or −, then click the top-left corner to place the mark. Esc cancels the preview. To change a placed image, undo it with Ctrl+Z and insert it again. **Save a copy** writes the result.

The editor processes images locally. Inputs are limited to 64 MiB and 48 megapixels, with up to 32,768 pixels on either axis. It works on a copy scaled to at most 2,048 pixels on its longer side. Automatic removal works best with dark ink on light, plain paper. Check faint lines and strong shadows before placing. The PDF contains a reusable visual mark that another person can extract. This feature does not authenticate the signer or apply a certificate.

## Workspace

Open an existing document on the mint side of Home, or start a new file from the options beside it. The navy toolbar keeps file actions, search and printing above the page. Use **Pages** on the left and editing tools on the right. At narrow widths, the Open PDF and Pages buttons become icons. Hover for their names. Keyboard shortcuts are unchanged.

## Editing tools

- Keep multiple PDFs open in separate tabs. Ctrl+T opens Home, Ctrl+W closes the active tab, and Ctrl+O opens another PDF. The recent-file list lasts for the current session and can be cleared. Use the moon icon for dark mode.
- Start a blank document, combine editable PDFs, or turn PNG and JPEG images into pages. **Organize pages** rotates, moves, duplicates, deletes, inserts, extracts and splits pages. Drag a thumbnail onto another to move it. Split writes the pages up to and including the current page to the first file and the rest to the second.
- Use **Fill form** for standard interactive checkboxes, radio buttons, text and simple single-selection fields. Tab steps through fields on the current page. Enter or Space activates a field. Locked fields and unsupported structures are rejected. The field’s own font controls which characters can appear.
- **Add tick** toggles actual checkbox fields. Elsewhere on flat paper it draws an ink mark. **Sign** adds a visual mark from an image or freehand strokes. It creates no certificate or cryptographic signature. Use Comment, Underline and Strikeout for review. The bookmark icon lists bookmarks and notes.
- **Edit text** and **Add text** support Myanmar Unicode in Windows Myanmar Text, regular and bold. Add text checks for collisions with existing text and form fields. Matching FolioShift text marks follow supported text edits, moves and copies.
- Right-click in Read mode to copy a text span or the page text if permitted. Click internal page links to navigate. Find runs in a cancellable process on documents of 40 pages or more. Press Esc to cancel it.
- **Image** inserts a PNG or JPEG. **Export** writes the current page as PNG/JPEG or the document text as UTF-8. The printer icon or Ctrl+Shift+P opens preview. Ctrl+P opens print settings. Printing fits a rendered image to the printable area.
- **Save a copy** protects original paths and shows a shortcut to open the saved copy. Eligible newly embedded fonts are subset on export only when text and a rendered comparison still match. The saved copy can be smaller than the working document.

## Start on Windows

1. Open the portable EXE directly, or double-click the MSI, choose **Install** and open **FolioShift PDF** from the Start menu. The portable app unpacks its runtime into a temporary directory each time it starts.
2. Drop a PDF into the window. Documents open in **Read** mode.
3. Pick a tool on the right. Use **Save a copy** to write a separate PDF. Use the bottom shortcut to open the copy in another tab. The original tab keeps its source path.
4. Click the app logo or press **F1** to read the Myanmar guide, license and third-party notices offline.

To remove the installed edition, use **Settings → Apps → Installed apps → FolioShift PDF → Uninstall**. For the portable edition, close the app and remove the EXE. Neither edition changes your default PDF viewer.

## Copy a group between pages

1. Choose **Select & move**. Drag from blank space around the text, tick marks and boxes you want. Ctrl-click to adjust the selection.
2. Click **Copy** or press **Ctrl+C**. The originals stay on the source page.
3. Open **Pages** and click a destination thumbnail, or use Page Up and Page Down.
4. Press **Ctrl+V** or click **Paste**. FolioShift tries the original position, then looks for nearby space clear of selectable objects. To choose the top-left corner yourself, right-click a clear area and choose **Paste here**.
5. Drag the pasted group to adjust its position. Paste again for more copies. **Ctrl+Z** undoes one paste and **Ctrl+S** saves a separate PDF.

The group is held in memory for the current PDF. Opening another document clears it. Copied interactive checkboxes get unique field names and retain their checked state. Custom checkbox appearance and scripts are not copied. Review the result on rotated pages or pages with background images. Scanned text and embedded photos are outside the group selection tool. Matching FolioShift highlights, underlines and strikeouts move with their spans.

## Move or delete several items

Choose **Select & move**. Start in blank space and drag a rectangle across the objects. The blue outlines and selection count show what will change. Ctrl-click or Shift-click to add or remove individual objects. Use a rectangle around a checked box to include both its outline and its tick.

Drag any selected object to move the group. Use the arrow keys for a one-point adjustment or Shift with an arrow for ten points. **Delete selection** or the Delete key removes the entire group. Ctrl+Z reverses the last group operation in one step.

Each selection starts on one page. Supported objects include text spans, simple vector drawings, checkbox form fields and ticks added in FolioShift. If the app cannot safely isolate a drawing, try including all parts of the box. A status message explains rejected changes.

## Tools and shortcuts

| Tool | How to use it |
| --- | --- |
| Read | Drag to pan. Scroll between pages or use Page Up and Page Down. Ctrl+wheel zooms. |
| Pages | Toggle the thumbnail panel on the left. Click a preview to jump to its page. |
| Find | Ctrl+F focuses search. Enter advances through matches. |
| Edit text | Click a line and type. Change the font, size, style or color above the page. Enter applies the edit. Esc cancels it. |
| Add text | Click the starting point, type and press Enter. |
| Delete text | Click a text span to remove it. |
| Highlight | Click a text span to add or remove a FolioShift highlight. |
| Add tick | Toggle a checkbox or click flat paper to draw or remove a tick. |
| Remove marks | Click an outlined circle, box or line to remove it. |
| Select & move | Ctrl+A selects supported objects on the current page when the canvas has focus. Esc clears the selection. |
| File and history | Ctrl+O opens a PDF. Ctrl+S saves a copy. Ctrl+Z and Ctrl+Y undo and redo. |

## Before sharing a PDF

Review your saved copy in another viewer. The editor preserves reading order for isolated text streams and some simple multi-line pages. More complex layouts can extract in a different order. Page operations can change form names, bookmark detail and links to pages outside the copied range. Check the result before relying on these features. Font substitution can change letter shapes and spacing. Edits do not reflow paragraphs. A single line may contain multiple spans. Rotated text, complex scripts, overlapping paths and some linked objects may be unsupported. Image-only scans require a separate OCR step. Changing a hidden OCR layer leaves the scanned image visible.

Password-protected documents must be unlocked separately. Files with signature flags or editing restrictions may open read-only. FolioShift does not validate digital signatures. Do not use these editing tools for confidential redaction.

## Run and build from source

Use Windows x64 and Python 3.12. From the repository directory in PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe editor.py
```

Run the Windows regression suite and build the two release files using x64 CPython 3.12 on Windows. The installer builder uses the Windows-only standard library module msilib supplied with that Python version.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe editor.py --self-test
.\.venv\Scripts\python.exe test_selection.py
.\.venv\Scripts\python.exe test_clipboard.py
.\.venv\Scripts\python.exe -m unittest -v test_audit test_engine_fixes test_desktop test_signature_mask test_signature_edit test_signature_pdf test_signature_ui
.\.venv\Scripts\python.exe -m PyInstaller --distpath dist\windows FolioShift.spec
.\.venv\Scripts\python.exe build_installer.py
.\.venv\Scripts\python.exe release_checks.py "dist\windows\FolioShift-PDF-Portable-x64.exe" "dist\windows\FolioShift PDF\FolioShift PDF.exe"
```

Publish **FolioShift-PDF-Portable-x64.exe** and **FolioShift-PDF-Setup-x64.msi** from **dist/windows**. The intermediate FolioShift PDF directory supplies the installer payload. To verify an installation, pass its executable path to **release_checks.py**. The checks use synthetic documents, offscreen Qt windows and a PDF-output virtual printer. The Windows Myanmar Text font is required for the Myanmar tests.

## Contributing

Include the Windows version, app version and steps to reproduce when filing an issue. Use a synthetic PDF with no identifying information. Run all tests before submitting a change.

## License

FolioShift PDF is released under the [GNU Affero General Public License v3.0](LICENSE). See [Third-party notices](NOTICE.md) for dependencies and source links.
