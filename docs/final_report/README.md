# Final report

`FINAL_REPORT.md` is the final report. The figures are the SVGs in `../uml/`.

## Exporting the PDF for Teams

From this folder, run:

```bash
./export_pdf.sh
```

It runs `pandoc FINAL_REPORT.md -s --embed-resources --css print.css -o report.html`, then
headless Google Chrome (`--no-pdf-header-footer --print-to-pdf`) to write `FINAL_REPORT.pdf`, and
prints the page count. It needs pandoc and Google Chrome (`/Applications/Google Chrome.app` on macOS).

- **Expected result:** 40 pages, A4 (measured with pandoc 3.14).
- `print.css` sets A4, 2.5 cm margins, Times 11 pt, and page breaks before the Abstract, §1,
  References and Appendix A.
- **No table of contents** is used (no `--toc`); the required section list does not include one.
- `report.html` and `FINAL_REPORT.pdf` are build outputs and are not committed.

## Submitted file

The submission on Teams is the **PDF from `./export_pdf.sh`: 40 pages, A4, no table of contents**.

## DOCX / Word

A DOCX exported with the PR #27 settings (pandoc with an A4, 2.5 cm margin, Times 11 pt reference
document, no TOC), counted in Word after repagination, measures **41 pages**: the last rows of
Table 20 spill onto page 41. The DOCX is therefore **not the submission format**. The settings are
in the PR #27 comments.
