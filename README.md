![Pagatica. Text in. EPUB out.](assets/banner.png)

Pagatica turns Markdown files, text files and chapters you write into an EPUB ebook. Works offline. Your books never leave your computer.

Website: [tariqmk.github.io/Pagatica](https://tariqmk.github.io/Pagatica/)

**Contents:** [What it does](#what-it-does) · [Privacy](#privacy) · [Download](#download) · [How to use](#how-to-use) · [Report a problem](#report-a-problem) · [For developers](#for-developers)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/write-dark.png">
  <img src="assets/screenshots/write-light.png" alt="Pagatica's Write stage with a sample book open: the chapters as small pages along the top, four of them in a section, the chapter text in the editor and the same chapter on an e-reader beside it" width="840">
</picture>

## What it does

Pagatica collects your chapters, shows them on a reader while you work, and saves the book as one EPUB file. EPUB is the ebook format that Apple Books, Kobo, Google Play Books and most other readers open.

The window has four stages: **Write**, **Design**, **Check** and **Publish**. Select a stage at the top of the window, or press Ctrl+1 to Ctrl+4 (⌘1 to ⌘4 on macOS).

### Write or import each chapter

Import Markdown (`.md`) or text (`.txt`) files, or type a chapter in the app. Each file becomes one chapter, in file-name order. The chapters show as small pages along the top of **Write**, with their opening lines. Drag a chapter to move it. **New chapter**, **Section or page** and **Import files** follow the last chapter.

### Group chapters into sections

A section holds the chapters that follow it, such as the chapters of **Part One**. It has its own page in the book, with its title in the middle. The contents list in the reading app shows each section with its chapters under it. Drag a section past another one, and its chapters move with it.

### Format without typing Markdown

Use the formatting bar above the chapter text, or the **Format** menu. It adds bold, italic, underline, headings, quotes, lists, scene breaks, links and footnotes, and puts text on the left, in the centre or on the right. It also has a panel of 288 symbols, such as ½, →, ★ and ♞. Pagatica writes the Markdown for you, so the file stays plain text.

### See the chapter on a reader as you type

The reader beside the editor shows the chapter as a reading app will show it: headings, italics, scene breaks, footnotes and pictures. It changes as you type. Select **Phone**, **E-reader** or **Tablet**, and move the text-size slider, to see the text reflow.

An EPUB has no fixed pages. Each reading app makes its own pages to fit the screen and the reader's settings. So Pagatica gives a chapter's place in words: its word count, its reading time and where it starts in the book, such as "starts at 42%".

### Find mistakes while you write

**Spell check** underlines a misspelled word as you type. It works offline, in 38 languages, and follows the book's language. **Find and Replace** searches one chapter or the whole book.

### Add the pages around the chapters

**Section or page** also makes a title page, a copyright page, a contents page, a dedication and seven other pages. Pagatica fills in the title, the subtitle, the author and the publisher from the book details, and puts each page in its usual place.

The **Contents** page lists your sections and chapters as links and follows every change you make to them. Every book also has a contents list in the reading app's own menu, with or without this page.

### Design the book

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/design-dark.png">
  <img src="assets/screenshots/design-light.png" alt="The Design stage: a saved profile at the top, the four reading styles as samples, the first layout controls, and the chapter on a phone" width="840">
</picture>

**Reading style.** Pick **Classic**, **Modern**, **Large print** or **Compact**. Each card shows a sample set in that style. The style sets the typeface family and the text size, and the starting point for the layout.

**Layout.** Change the spacing without changing the style. Set the space between paragraphs, the first-line indent, the line spacing, the text alignment, hyphenation, the side margins, the size, position and spacing of chapter headings, and the scene break. **Reset** puts back the layout of the reading style.

**Scene break.** Pick the mark for every scene break in the book: **Asterisks**, **Dots**, **Three diamonds**, **Short line**, **Diamond**, **Dotted centre** or **Open circle**.

**Font.** Pick one of 10 fonts made for reading: Literata, EB Garamond, Libre Baskerville, Crimson Pro, Lora, Merriweather, Source Serif 4, Alegreya, Atkinson Hyperlegible and OpenDyslexic. Pagatica puts the font in the book, so the book looks the same in every reader. The book carries only the styles it uses, such as italic or bold. **Reader's default** leaves the choice of font to the reading app. A book with rare symbols also carries a small [symbol font](#add-a-symbol).

> [!NOTE]
> Some readers let people choose their own font, text size, spacing and margins. Their choice replaces the ones in the book.

**Profile.** Save the reading style, the layout and the font under a name. Then choose that name in any other book to use the same design.

**The book by chapter length.** Each chapter is a bar as long as its word count. Select a chapter to show it on the reader.

### Check the book before you share it

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/check-dark.png">
  <img src="assets/screenshots/check-light.png" alt="The Check stage: a summary that says the book is ready to export with one warning, and a report of the book, each chapter and the EPUB file, with a Go to Chapter button on the warning" width="840">
</picture>

**Check** finds the common problems before a reader or a store does: a missing title, a cover that is too small, empty chapters, missing pictures, links that lead nowhere and footnotes without a number in the text. Then it builds the book and runs [EPUBCheck](https://www.w3.org/publishing/epubcheck/), the official EPUB checker, on the file. EPUBCheck is part of the app and works offline. A problem in a chapter, the cover or the book details has a button that takes you to it.

> [!NOTE]
> A store can have rules of its own that EPUBCheck does not test.

### Add the cover and book details, then export

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/publish-dark.png">
  <img src="assets/screenshots/publish-light.png" alt="The Publish stage: the cover shown as a bound book, the title, subtitle, authors, language, publisher and description, and a summary of the EPUB file with the Export EPUB button" width="840">
</picture>

**Publish** holds the cover, the book details and the export. Set the title, the subtitle, the authors, the language, the publisher and the description that readers show. The summary lists what goes in the file before you export.

A book without a cover picture gets a plain cover with its title, subtitle and authors, in one of eight colours. Books in Arabic, Hebrew, Urdu and other right-to-left languages turn their pages from right to left.

## Privacy

- Pagatica works offline. It needs no account.
- Your chapters, pictures and books stay on your computer. Pagatica sends none of them anywhere.
- No tracking, no analytics and no adverts.
- Pagatica keeps its settings, your design profiles, its log file and the words you add to the dictionary in the `Pagatica-data` folder next to the app.
- While a book has unsaved changes, a recovery copy of it is kept in the same folder. Pagatica removes the copy when you save, or when you close the book.
- Spell check and EPUBCheck run on your computer. They send nothing.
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
> The first check unpacks EPUBCheck into `Pagatica-data`. It needs about 130 MB of disk space.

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
3. Select **Design**. Select a reading style and a font. Adjust the layout if you want to.
4. Select **Check**. Fix any problems in the report.
5. Select **Publish**. Enter the title and the author. Enter a subtitle if the book has one.
6. To use your own cover, select **Choose Cover…** and choose a JPEG or PNG picture, ideally 1600 × 2560 px. If you choose none, Pagatica makes a plain cover from the book details. Select a colour below the cover to change it: **Linen**, **Blush**, **Mustard**, **Terracotta**, **Burgundy**, **Forest**, **Navy** or **Charcoal**.
7. Select **Export EPUB…**. Choose where to save the book.

> [!TIP]
> Name your files `01-arrival.md`, `02-the-lamp-room.md` and so on. Pagatica imports them in that order and uses the heading, or the file name, as the chapter title.

### Use the same design in another book

1. In **Design**, select the reading style, the layout and the font.
2. Select **Save As…** at the top and enter a name.
3. Open the other book. In **Design**, choose the name in the **Profile** list.

To change a profile, choose it, change the design, then select **Update**. To rename or delete it, select **More**.

> [!NOTE]
> A profile is a starting point. If you update or delete it, books that already use it keep their design.

### Format your text

Select the text, then select a button in the formatting bar or an item in the **Format** menu. With nothing selected, bold, italic and underline apply to the word at the cursor. Select the same button again to remove the formatting.

| Format | Windows and Linux | macOS |
|---|---|---|
| Bold | Ctrl+B | ⌘B |
| Italic | Ctrl+I | ⌘I |
| Underline | Ctrl+U | ⌘U |
| Heading 1, 2 or 3 | Ctrl+Alt+1, 2 or 3 | ⌥⌘1, 2 or 3 |
| Body text | Ctrl+Alt+0 | ⌥⌘0 |
| Bulleted list | Ctrl+Shift+8 | ⇧⌘8 |
| Numbered list | Ctrl+Shift+7 | ⇧⌘7 |
| Align left | Ctrl+Shift+L | ⇧⌘L |
| Centre | Ctrl+Shift+E | ⇧⌘E |
| Align right | Ctrl+Shift+R | ⇧⌘R |
| Scene break | Ctrl+Shift+Enter | ⇧⌘Return |
| Link | Ctrl+K | ⌘K |
| Footnote | Ctrl+Alt+F | ⌥⌘F |
| Picture | Ctrl+Shift+P | ⇧⌘P |
| Symbol | Ctrl+Shift+Y | ⇧⌘Y |
| Find and replace | Ctrl+F | ⌘F |

**Quote** has a button and a menu item but no shortcut. To open the book details in **Publish** from the keyboard, press Ctrl+Shift+D (⇧⌘D on macOS).

In a narrow window, some buttons do not fit in the formatting bar. Select **»** at the end of the bar to see them.

To hide the reader while you write, select **View > Show Preview While Writing**.

> [!NOTE]
> In chapters set to **Plain text**, only the symbol button works. Plain text has no formatting.

### Add a symbol

1. Put the cursor where you want the symbol.
2. Select the symbol button (**Ω**) in the formatting bar, or **Format > Symbol…**.
3. Select a symbol. You can also use the arrow keys, then press Return.

The panel has 288 symbols: punctuation, signs such as © and §, currency, fractions, maths, Greek letters, arrows, ticks and stars, ornaments, music, chess and more. Scroll down to see them all. If text is selected, the symbol replaces it.

Few fonts have all of these. When a book uses a symbol that a font could lack, Pagatica adds its own small symbol font (49 KB) to the EPUB. The letters keep the font you chose.

> [!NOTE]
> If a reading app replaces the fonts of the book with its own, that app decides how a symbol looks.

### Align text left, centre or right

1. Select the text, or put the cursor in the paragraph.
2. Select an alignment button in the formatting bar, or **Align Left**, **Centre** or **Align Right** in the **Format** menu.

The whole paragraph moves, not only the selected words. Alignment also works on headings, quotes and lists.

Pagatica puts a line such as `{: .center}` above the paragraph. The text stays on the left in the editor. The reader and the book show it aligned.

To go back to the alignment of the book, select the same button again.

> [!NOTE]
> The position of the chapter title comes from **Design**. Pictures have their own position buttons.

### Add, change or remove a footnote

1. Put the cursor on the word, or select the text, that the note belongs to.
2. Select the footnote button (**x²**) in the formatting bar, or **Format > Footnote…**.
3. Type the note, then select **Insert**. Press Return to start a new paragraph in the note.

Pagatica puts a mark such as `[^1]` in the text and the note at the end of the chapter. In the editor, a thin line separates the notes from the chapter text, and the notes are grey. This is only a guide. It does not change the text or the book.

To change or remove a footnote:

1. Select its mark in the text, or put the cursor in the note.
2. In the bar under the text, select **Edit…** or **Remove**. You can also right-click the footnote.

**Remove** takes out the note and every mark that leads to it. To put them back, press Ctrl+Z (⌘Z on macOS).

The book numbers the notes of each chapter in reading order, so a number can differ from the one in the mark. In the reader, select a number to go to its note, and **↩︎** to go back. A note that is used more than once has a numbered link for each place, such as **↩︎1** and **↩︎2**.

> [!NOTE]
> An EPUB has no fixed pages, so a note cannot stay at the bottom of a page. The notes are at the end of the chapter, under a line, and each has a link back to its place in the text. Some reading apps can still show a note in their own pop-up.

### Add and place a picture

1. Put the cursor where the picture goes.
2. Select the picture button in the formatting bar, or **Format > Picture…**, then choose one or more files. You can also drop picture files on the text, or paste a copied picture.
3. In the reader, drag the picture to where it belongs. A line shows the paragraph it lands next to, and the picture snaps to the left, centre or right.
4. Drag a corner to resize it. The size snaps to 25%, 33%, 50%, 67%, 75% and 100% of the text width. Press Esc to cancel a drag.

The controls under the text do the same without a mouse:

- **Left** and **Right** run the text beside the picture. **Centre** and **Full width** give it its own space.
- The slider, **−** and **+** set the width, from 10% to 100% of the text.
- **Move Up** and **Move Down** move it past one paragraph.
- The two fields set a description, which readers' devices read aloud, and a caption.

To change a picture later, select it in the reader, or put the cursor on its line in the text.

Pagatica accepts JPEG, PNG, GIF, SVG and WebP files. If a picture's file is missing, the chapter card shows a red mark and the bar under the text names the file. Select the name to go to the picture, then select **Find File…**.

> [!NOTE]
> Pagatica links to your picture files and does not copy them. Keep them where they are, relative to the project file. A pasted picture has no file, so Pagatica saves it in a `pictures` folder next to the chapter or the project.

### Find and replace

1. Select **Edit > Find and Replace…**.
2. Type the text to find. Select **This chapter** or **Whole book**.
3. Select **Next** or **Previous** to go through the matches.
4. To change the text, type the new text in **Replace with**. Select **Replace** for one match or **Replace All** for every match.

In the whole book, Pagatica shows the number of matches and asks before it replaces them. To put them back, select **Edit > Undo Replace All**. In one chapter, press Ctrl+Z (⌘Z on macOS) in the text.

The search covers the text of the chapters. It does not change chapter titles, or the addresses of links and pictures.

> [!NOTE]
> **Undo Replace All** leaves out a chapter that you edited after the replacement.

### Check the spelling

1. In **Publish**, set the book's language. The spelling follows it.
2. Right-click an underlined word, then select the correct word.
3. If the word is right, select **Add to Dictionary**, or **Ignore Until Pagatica Closes**.

To turn it off, select **Edit > Check Spelling While Typing**.

> [!NOTE]
> Chinese, Finnish, Japanese and Urdu have no dictionary. The bar under the text says so when a book has no dictionary for its language.

### Group chapters into sections

To start a section at a chapter you already have:

1. Select the chapter that comes first in the section.
2. Select **Section or page** after the last chapter, then **Start Section Here**. The same item is in the **Book** menu, and in the menu when you right-click the chapter.
3. Type the title of the section. Text under the title is optional.

To add a section after the selected chapter, select **Section or page > New Section**, or press Ctrl+Alt+N (⌥⌘N on macOS). New chapters then go in it.

A section holds every chapter after it, up to the next section or the pages after the chapters, such as **Acknowledgements**. A band behind the cards shows which chapters are in it.

- To move a section with its chapters, drag it past another section.
- To change where a section starts, drag it among its own chapters or the chapters just before it.
- To remove a section, select it, then select **Book > Remove Section**. Its chapters stay in the book.

> [!NOTE]
> A section cannot hold another section.

### Add a title page and other pages

1. Select **Section or page** after the last chapter, or **Book > Add Page**.
2. Select a page:
   - Before the chapters: **Title Page**, **Copyright**, **Dedication**, **Epigraph**, **Contents**, **Foreword** or **Introduction**.
   - After the chapters: **Afterword**, **Acknowledgements**, **About the Author** or **Also by the Author**.
3. Write or change the text of the page. **Contents** has no text to write: Pagatica fills it in.

These pages have no chapter number. A book has one of each. If the page is already there, Pagatica opens it.

**Contents** lists each section and chapter by its title, with chapters set in under their section. It also lists the added pages that show a heading, such as **Foreword**. It leaves out the title page, the copyright, the dedication and the epigraph. It has no page numbers, because an EPUB has no fixed pages. To open a chapter, select it in the list on the reader.

> [!NOTE]
> The title page, the copyright page and **About the Author** follow the book details until you change their text. After that, Pagatica leaves them as you wrote them.

> [!NOTE]
> A page without text is still exported. **Check** shows a warning for each one.

### Write in Markdown

| You type | The book shows |
|---|---|
| `# The lamp room` at the top | The chapter title |
| `## A heading` | A heading inside the chapter |
| `*italic*` and `**bold**` | *italic* and **bold** |
| `<u>underline</u>` | <u>underline</u> |
| `{: .center}` on the line above a paragraph | The paragraph in the centre. Use `.left` or `.right` for the sides |
| `* * *` on its own line | A scene break |
| `![A lighthouse](pictures/lens.png)` | The picture, from a folder next to the chapter file |
| `![A lighthouse](lens.png "Caption"){.picture .left width=40%}` | The picture on the left, at 40% of the text width, with a caption |
| `[the next chapter](02-the-lamp-room.md)` | A link to that chapter |
| `Text[^1]` and, on its own line, `[^1]: The note.` | A footnote |

Text files have no formatting. A blank line starts a new paragraph, and `* * *` on its own line is a scene break.

### Save your work

1. Select **File > Save**. Pagatica saves the book as a `.pagatica` project file.
2. To continue later, select **File > Open** or **File > Open Recent**.

> [!NOTE]
> Keep the cover and the pictures in the same place relative to the project file. The project stores where they are relative to itself.

> [!WARNING]
> Always keep a separate backup of your work. Copy your chapters, pictures, `.pagatica` project files and finished EPUBs to another drive or a cloud folder. Pagatica is free software with no warranty, and a crash, a bug or a failed disk could lose work that has no other copy.

### Recover changes after a crash

While a book has unsaved changes, Pagatica updates a recovery copy about every 10 seconds. If the app closes before you save, it offers the copy the next time it opens.

- **Recover** opens the book with the changes. Your project file stays as it is until you save.
- **Don't Recover** moves the copy to the Trash or Recycle Bin.
- **Ask Me Later** keeps the copy and asks the next time.

> [!WARNING]
> The recovery copy is not a backup. Save your book, and keep a separate copy of it.

### Remove a chapter or a page

1. Move the mouse over its card in the strip and select the minus button. You can also right-click the card and select **Remove Chapter** or **Remove Page**.
2. Confirm in the message.

To bring it back, select **Undo** in the note at the bottom of the window.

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

Spell check and EPUBCheck need files that are not in the repository. Without them, the app runs and leaves those checks out. To make them:

    .venv/bin/pip install -e ".[dev,bundle]"
    .venv/bin/python scripts/bundle_tools.py

The script downloads the dictionaries from two fixed GitHub commits. It packs EPUBCheck with a Java runtime for your system.

</details>

<details>
<summary><strong>Run the tests</strong></summary>

    .venv/bin/python -m pytest
    .venv/bin/ruff check .

The tests that need the dictionaries or EPUBCheck are skipped until you run `scripts/bundle_tools.py`.

The end-to-end check exports a made-up book through the app's command-line mode and checks the EPUB file on disk. Run it from source, or against a built app with `--app`:

    .venv/bin/python scripts/check_e2e.py
    .venv/bin/python scripts/check_e2e.py --app dist/Pagatica.app/Contents/MacOS/Pagatica

Every build also accepts `--self-test`. It builds the window without showing it, loads every bundled file, exports a sample book, runs EPUBCheck on it and prints `Pagatica vX.Y.Z`.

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
    E --> K[check.py and EPUBCheck]
    B <--> S[.pagatica project file]
```

- `pagatica/book.py`: the book model, chapter import and project files.
- `pagatica/pictures.py`: the text line that places a picture, and finding missing files.
- `pagatica/convert.py`: Markdown and text to XHTML. It drops unsafe HTML and resolves pictures and links between chapters.
- `pagatica/epub.py`: writes the EPUB 3 file, with an EPUB 2 table of contents for older readers. It writes to a temporary file first, so a cancelled export changes nothing.
- `pagatica/check.py`: the checks behind **Check Book**. They cover the common problems.
- `pagatica/epubcheck.py`: runs the bundled EPUBCheck and turns its report into problems and warnings.
- `pagatica/spelling.py` and `pagatica/find.py`: spell check, and find and replace.
- `pagatica/styles.py`: the reading styles and layout choices, for the book and for the preview.
- `pagatica/profiles.py`: the saved design profiles.
- `pagatica/matter.py`: the pages before and after the chapters.
- `pagatica/ui/plain_cover.py`: the cover of a book without a cover picture.
- `pagatica/recovery.py`: the recovery copy of unsaved changes.
- `pagatica/packs.py`: unpacks the bundled dictionaries and EPUBCheck when they are first needed.
- `pagatica/ui/`: the Qt window with its four stages (`main_window.py`), its own widgets (`cards.py`, `widgets.py`), the light and dark colours (`theme.py`), the dialogs and the background tasks.

Headless export: `pagatica --export book.pagatica book.epub`. The exit code is 0 for a clean book, 2 for a book with check problems and 1 when nothing was written.

Check a finished file: `pagatica --epubcheck book.epub`. The exit code is 0 for no messages, 2 for problems or warnings and 1 when EPUBCheck did not run.

</details>

<details>
<summary><strong>Update the screenshots</strong></summary>

    .venv/bin/python assets/make_screenshots.py

It builds a made-up book in a temporary folder and saves light and dark pictures of the real window to `assets/screenshots/`. Add `--version v1.2.0` to show a release number. To rebuild the app icon, banner, social card and brand board after a change to `assets/icon/pagatica.svg` or `assets/brand.json`, run `.venv/bin/python assets/make_assets.py`. It also refreshes the copies the website uses in `docs/`.

The symbols are listed in `pagatica/symbols.py`. After a change to the list, rebuild the symbol font. This needs [uv](https://docs.astral.sh/uv/) and downloads the Noto fonts:

    uv run --no-project --with fonttools python assets/make_symbol_font.py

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
