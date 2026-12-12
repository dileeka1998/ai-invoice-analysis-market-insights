# Additional features

This page tracks additions to the invoice workspace and explains how to try them.

## Mark the source of an invoice value

Reviewers can currently link a manually entered value to a source page. OCR-extracted values can already highlight an exact spot on that page. Reviewers can also draw their own highlight for either kind of value.

| When | Example |
| --- | --- |
| A value is missing | Enter the **Grand total**, then draw a box around the printed amount. |
| A value was recognized | The **Vendor name** highlight also covers a phone number. Draw a new box around just the name. |
| The value has no visible source | Leave the source link empty and continue through the existing save or verify flow. |

### Try it in review

1. In **Review invoice**, select **Mark source** beside an invoice field or line-item cell.
2. Open the correct page and draw a box around the printed value. Choose **Use mark** or **Cancel**. With a keyboard, focus the page and use the arrow keys to move the box, Shift + arrows to resize, and Enter to apply.
3. Save the review. The field’s **Page** link jumps to that page and highlights the marked area. A **Reviewer-marked** label identifies the mark as reviewer-provided.
4. While editing, choose **Adjust mark** or **Clear mark**. Clearing a mark on a recognized value restores its original OCR highlight.

### What the app saves

- A manual mark stays aligned with the printed value after zooming or reopening a PDF or image.
- The review records the page and box separately from the original OCR evidence and logs changes to the mark in review history.
- A verified invoice shows its saved links and requires reopening before a reviewer can edit them.
- Reviewers can still save or verify without marking a source. The existing warnings for missing analysis fields still apply.

See the [invoice review guide](INVOICE_REVIEW.md) for the current workflow and the [invoice processing demo](demo/README.md) for how OCR highlights are created.
