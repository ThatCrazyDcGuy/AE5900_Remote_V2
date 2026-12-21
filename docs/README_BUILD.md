# Build instructions for the website (maintainer only)

The website in this folder is generated. Do not edit the HTML files by hand.

1. `sudo apt install python3-markdown`
2. In the project folder: `python3 docs/build_pages.py`
3. Upload the changed files in `docs/` together with the release.

GitHub: Settings -> Pages -> Branch `main`, folder `/docs`.

The text of the two start pages is inside `build_pages.py`. All other pages come from the Markdown files
(README, CHANGELOG, DIGIMODES_*, ...). This file itself is not turned into a page.
