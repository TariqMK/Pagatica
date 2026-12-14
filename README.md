![Pagatica. Text in. EPUB out.](assets/banner.png)

Pagatica turns Markdown files, text files and chapters you write into an EPUB ebook. Works offline. Your books never leave your computer.

Website: [tariqmk.github.io/Pagatica](https://tariqmk.github.io/Pagatica/)

**Contents:** [What it does](#what-it-does) · [Privacy](#privacy) · [Download](#download) · [How to use](#how-to-use) · [Report a problem](#report-a-problem) · [For developers](#for-developers)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/write-dark.png">
  <img src="assets/screenshots/write-light.png" alt="Pagatica's Write stage with a sample book open: the chapters as small pages along the top, the chapter text in the editor and the same chapter on an e-reader beside it" width="840">
</picture>

## What it does

Pagatica collects your chapters, shows them on a reader while you work, and saves the book as one EPUB file. EPUB is the ebook format that Apple Books, Kobo, Google Play Books and most other readers open.

The window has four stages: **Write**, **Design**, **Check** and **Publish**. Select a stage at the top of the window, or press Ctrl+1 to Ctrl+4 (⌘1 to ⌘4 on macOS).

### Write or import each chapter

Import Markdown (`.md`) or text (`.txt`) files, or type a chapter in the app. Each file becomes one chapter, in file-name order. The chapters show as small pages along the top of **Write**, with their opening lines. Drag a chapter to move it. **New chapter** and **Import files** follow the last chapter.

### Format without typing Markdown

Use the formatting bar above the chapter text, or the **Format** menu. It adds bold, italic, headings, quotes, lists, scene breaks and links. Pagatica writes the Markdown for you, so the file stays plain text.

### See the chapter on a reader as you type

The reader beside the editor shows the chapter as a reading app will show it: headings, italics, scene breaks, footnotes and pictures. It changes as you type. Select **Phone**, **E-reader** or **Tablet**, and move the text-size slider, to see the text reflow.

An EPUB has no fixed pages. Each reading app makes its own pages to fit the screen and the reader's settings. So Pagatica gives a chapter's place in words: its word count, its reading time and where it starts in the book, such as "starts at 42%".

### Design the book

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/design-dark.png">
  <img src="assets/screenshots/design-light.png" alt="The Design stage: the four reading styles as samples, the fonts as letter samples, a bar with each chapter as long as its word count, and the chapter on a phone" width="840">
</picture>

**Reading style.** Pick **Classic**, **Modern**, **Large print** or **Compact**. Each card shows a sample set in that style. The style sets the typeface family, the text size, the line spacing and the paragraph indents in the finished book.

**Font.** Pick one of 10 fonts made for reading: Literata, EB Garamond, Libre Baskerville, Crimson Pro, Lora, Merriweather, Source Serif 4, Alegreya, Atkinson Hyperlegible and OpenDyslexic. Pagatica puts the font in the book, so the book looks the same in every reader. The book carries only the styles it uses, such as italic or bold. **Reader's default** puts no font in the book.

> [!NOTE]
> Some readers let people choose their own font and text size. Their choice replaces the ones in the book.

**The book by chapter length.** Each chapter is a bar as long as its word count. Select a chapter to show it on the reader.

### Check the book before you share it

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/check-dark.png">
  <img src="assets/screenshots/check-light.png" alt="The Check stage: a summary that says the book is ready to export with one warning, and a report of the book, each chapter and the EPUB file, with a Go to Chapter button on the warning" width="840">
</picture>

**Check** finds the common problems before a reader or a store does: a missing title or cover, a cover that is too small, empty chapters, missing pictures and links that lead nowhere. It also builds the book and checks the EPUB file itself. Each problem has a button that takes you to the fix.

### Add the cover and book details, then export

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/publish-dark.png">
  <img src="assets/screenshots/publish-light.png" alt="The Publish stage: the cover shown as a bound book, the title, authors, language, publisher and description, and a summary of the EPUB file with the Export EPUB button" width="840">
</picture>

**Publish** holds the cover, the book details and the export. Set the title, the authors, the language, the publisher and the description that readers show. The summary lists what goes in the file before you export. Books in Arabic, Hebrew, Urdu and other right-to-left languages turn their pages from right to left.

## Privacy

- Pagatica works offline. It needs no account.
- Your chapters, pictures and books stay on your computer. Pagatica sends none of them anywhere.
- No tracking, no analytics and no adverts.
- Pagatica keeps its settings and its log file in the `Pagatica-data` folder next to the app.
- The app keeps a log file, `Pagatica.log`, in the `Pagatica-data` folder. It records what the app does and any errors, including file names, to help fix problems. It never records the text of your book. It never leaves your computer unless you send it. To find it, select **Help > View Logs**.
- When you select the version number, the app asks GitHub (api.github.com) for the latest release. It sends nothing else and nothing is downloaded.
- **Report a Problem** opens a page on GitHub in your browser. Nothing is sent until you submit it there.
- Because nothing leaves your computer, Pagatica keeps no copy of your work for you. Back it up yourself. See [Save your work](#save-your-work).

## Download

Pagatica runs on:

- Windows 10 or later, 64-bit
- macOS 14.4 or later, on a Mac with Apple silicon
- Linux, 64-bit (Ubuntu 24.04 or later, or a similar system)

1. Open the [Releases page](https://github.com/TariqMK/Pagatica/releases/latest).
2. Download the file for your system:
   - Windows: `Pagatica-vX.Y.Z-windows-x64.exe`
   - macOS: `Pagatica-vX.Y.Z-macos-arm64.zip`
   - Linux: `Pagatica-vX.Y.Z-linux-x64.tar.gz`
3. Put the app in a folder you can write to, such as Applications or Documents. Pagatica makes its `Pagatica-data` folder there.
4. Open the app.

> [!NOTE]
> On Linux, unpack the file first with `tar -xzf Pagatica-vX.Y.Z-linux-x64.tar.gz`.

### Opening on macOS

Pagatica isn't notarised by Apple, so macOS shows a warning the first time you open it. This is expected and doesn't mean the app is harmful.

1. Open Pagatica and click **Done** on the warning.
2. Open **System Settings → Privacy & Security**, scroll down to the message saying "Pagatica" was blocked, and click **Open Anyway**.
3. Enter your password, then click **Open** on the next prompt. You only need to do this once.

<details>
<summary>If you use Terminal</summary>

You can run this instead:

    xattr -dr com.apple.quarantine "/Applications/Pagatica.app"

</details>

### Removing it

1. Quit Pagatica.
2. Delete the app.
3. Delete the `Pagatica-data` folder next to it.

Nothing else is left on your computer. Your `.pagatica` projects and `.epub` books stay where you saved them.

## How to use

### Make a book

1. In **Write**, select **File > Import Chapters…**, then choose one or more Markdown or text files. You can also drop the files on the window.
2. To write a chapter in the app, select **New chapter** after the last chapter, or **Book > New Chapter**.
3. Select **Design**. Select a reading style and a font.
4. Select **Check**. Fix any problems in the report. Each problem has a button that takes you to the fix.
5. Select **Publish**. Enter the title and the author.
6. Select **Choose Cover…** and choose a JPEG or PNG picture, ideally 1600 × 2560 px.
7. Select **Export EPUB…**. Choose where to save the book.

> [!TIP]
> Name your files `01-arrival.md`, `02-the-lamp-room.md` and so on. Pagatica imports them in that order and uses the heading, or the file name, as the chapter title.

### Format your text

Select the text, then select a button in the formatting bar or an item in the **Format** menu. With nothing selected, bold and italic apply to the word at the cursor. Select the same button again to remove the formatting.

| Format | Windows and Linux | macOS |
|---|---|---|
| Bold | Ctrl+B | ⌘B |
| Italic | Ctrl+I | ⌘I |
| Heading 1, 2 or 3 | Ctrl+Alt+1, 2 or 3 | ⌥⌘1, 2 or 3 |
| Body text | Ctrl+Alt+0 | ⌥⌘0 |
| Bulleted list | Ctrl+Shift+8 | ⇧⌘8 |
| Numbered list | Ctrl+Shift+7 | ⇧⌘7 |
| Scene break | Ctrl+Shift+Enter | ⇧⌘Return |
| Link | Ctrl+K | ⌘K |

**Quote** has a button and a menu item but no shortcut. To open the book details in **Publish** from the keyboard, press Ctrl+Shift+D (⇧⌘D on macOS).

To hide the reader while you write, select **View > Show Preview While Writing**.

> [!NOTE]
> The formatting bar is off for chapters set to **Plain text**. Plain text has no formatting.

### Write in Markdown

| You type | The book shows |
|---|---|
| `# The lamp room` at the top | The chapter title |
| `## A heading` | A heading inside the chapter |
| `*italic*` and `**bold**` | *italic* and **bold** |
| `* * *` on its own line | A scene break |
| `![A lighthouse](pictures/lens.png)` | The picture, from a folder next to the chapter file |
| `[the next chapter](02-the-lamp-room.md)` | A link to that chapter |
| `Text[^1]` and `[^1]: The note.` | A footnote |

Text files have no formatting. A blank line starts a new paragraph, and `* * *` on its own line is a scene break.

### Save your work

1. Select **File > Save**. Pagatica saves the book as a `.pagatica` project file.
2. To continue later, select **File > Open** or **File > Open Recent**.

> [!NOTE]
> Keep the cover and the pictures in the same place relative to the project file. The project stores where they are relative to itself.

> [!WARNING]
> Always keep a separate backup of your work. Copy your chapters, pictures, `.pagatica` project files and finished EPUBs to another drive or a cloud folder. Pagatica is free software with no warranty, and a crash, a bug or a failed disk could lose work that has no other copy.

### Undo a change to the chapter list

Select **Edit > Undo** to bring back a removed chapter or put a moved chapter back. Undo inside the editor works on the text as normal.

### Choose light or dark

Select **View > Appearance**, then select **Match System**, **Light** or **Dark**. Pagatica remembers the choice. **Match System** is the default.

### Check for updates

1. Select the version number next to the name at the top left of the window.
2. If a newer version exists, select **Open Release Page** to download it.

## Report a problem

Select **Help > Report a Problem…**. It opens a bug report on GitHub with your Pagatica version and system already filled in. You need a free GitHub account to send it.

You can also [report a bug](https://github.com/TariqMK/Pagatica/issues/new?template=bug.yml) or [suggest an idea](https://github.com/TariqMK/Pagatica/issues/new?template=idea.yml) on GitHub.

## For developers

Building the app yourself or changing it? Everything you need is below.

<details>
<summary><strong>Run from source</strong></summary>

You need Python 3.12 or later.

1. Get the code and go into its folder.
2. Make a virtual environment and install the app with its development tools:

       python3 -m venv .venv
       .venv/bin/pip install -e ".[dev]"

   On Windows, use `.venv\Scripts\pip` instead.
3. Start the app:

       .venv/bin/python -m pagatica

Run from source, the app keeps its data in `Pagatica-data/` in the project folder.

</details>

<details>
<summary><strong>Run the tests</strong></summary>

    .venv/bin/python -m pytest
    .venv/bin/ruff check .

The end-to-end check exports a made-up book through the app's command-line mode and checks the EPUB file on disk. Run it from source, or against a built app with `--app`:

    .venv/bin/python scripts/check_e2e.py
    .venv/bin/python scripts/check_e2e.py --app dist/Pagatica.app/Contents/MacOS/Pagatica

Every build also accepts `--self-test`. It builds the window without showing it, loads every bundled file, exports a sample book and prints `Pagatica vX.Y.Z`.

</details>

<details>
<summary><strong>How it works</strong></summary>

```mermaid
flowchart LR
    A[Markdown and text files] --> B[Chapters in the app]
    W[Chapters written in the app] --> B
    B --> C[convert.py: well-formed XHTML]
    C --> P[Reader preview]
    C --> E[epub.py: EPUB 3 file]
    E --> K[check.py: EPUB checks]
    B <--> S[.pagatica project file]
```

- `pagatica/book.py`: the book model, chapter import and project files.
- `pagatica/convert.py`: Markdown and text to XHTML. It drops unsafe HTML and resolves pictures and links between chapters.
- `pagatica/epub.py`: writes the EPUB 3 file, with an EPUB 2 table of contents for older readers. It writes to a temporary file first, so a cancelled export changes nothing.
- `pagatica/check.py`: the checks behind **Check Book**. They cover the common problems; they are not a full EPUBCheck run.
- `pagatica/ui/`: the Qt window with its four stages (`main_window.py`), its own widgets (`cards.py`, `widgets.py`), the light and dark colours (`theme.py`), the dialogs and the background tasks.

Headless export: `pagatica --export book.pagatica book.epub`. The exit code is 0 for a clean book, 2 for a book with check problems and 1 when nothing was written.

</details>

<details>
<summary><strong>Update the screenshots</strong></summary>

    .venv/bin/python assets/make_screenshots.py

It builds a made-up book in a temporary folder and saves light and dark pictures of the real window to `assets/screenshots/`. Add `--version v1.2.0` to show a release number. To rebuild the app icon, banner, social card and brand board after a change to `assets/icon/pagatica.svg` or `assets/brand.json`, run `.venv/bin/python assets/make_assets.py`. It also refreshes the copies the website uses in `docs/`.

</details>

<details>
<summary><strong>Creating a Release</strong></summary>

Releases are built by GitHub Actions. The workflow is `.github/workflows/release.yml`.

1. Open the **Actions** tab on GitHub and select **Release**.
2. Select **Run workflow**.
3. In **Use workflow from**, choose the branch. Choose `main` for a normal release.
4. Choose the **Release type**:
   - **draft**: a draft release that only you can see.
   - **public**: a published release.
   - **test**: builds and checks all three systems and attaches the files to the run only. No version, tag or release.
5. Choose the **Version increment**: **patch**, **minor** or **major**.

The workflow runs the tests, works out the next version from the existing tags and releases (drafts included), builds Windows, macOS and Linux, runs `--self-test` on each build, then tags the built commit and creates the release. It never commits to any branch.

> [!IMPORTANT]
> Run the workflow once with **test** before the first real release.

**Branch builds:** run the workflow from a branch other than `main`. The version is `vX.Y.Z-label.N`, for example `v1.5.0-new-sync.1`, where the label comes from the branch name. **public** makes a GitHub pre-release, which is never marked as the latest release.

No secrets are needed. The macOS app is not signed or notarised.

</details>
