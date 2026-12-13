# Additional features

This page tracks additions to the invoice workspace and explains how to try them.

## Mark the source of an invoice value

Reviewers can currently link a manually entered value to a source page. OCR-extracted values can already highlight an exact spot on that page. Reviewers can select exact text across lines or draw an area for either kind of value.

| When | Example |
| --- | --- |
| A value is missing | Enter the **Grand total**, then draw a box around the printed amount. |
| A value was recognized | The **Vendor name** highlight also covers a phone number. Draw a new box around just the name. |
| The value has no visible source | Leave the source link empty and continue through the existing save or verify flow. |

### Try it in review

1. In **Review invoice**, select **Mark source** beside an invoice field or line-item cell.
2. Open the correct page and drag through the printed text in **Text** mode. A selection spanning two lines highlights just those parts of each line. Choose **Use mark** or **Cancel**. With a keyboard, use Left or Right to position the selection, Shift + Left or Right to extend it, and Enter to apply. If text is unavailable, switch to **Area** and draw around the value.
3. In **Text** mode, **Use mark** fills an empty field immediately with the selected OCR text. Values you’ve already entered stay in place. **Area** links a spot on the page and leaves the value for you to enter. Save the review to keep the value and mark. The field’s **Page** link jumps to that page and highlights the marked area. A **Reviewer-marked** label identifies the mark as reviewer-provided.
4. While editing, choose **Adjust mark** or **Clear mark**. Clearing a mark on an unchanged value restores its OCR highlight. For a corrected value, **OCR page** takes you to the original location without highlighting the entire old value. Choose **Mark source** to link the exact corrected text.

On shaded panels, text selection checks a second, higher-contrast OCR pass without changing the original invoice preview. Marks have a light and dark outline so they stand out on gray or colored backgrounds. Use **Area** when a value remains unreadable to OCR.

### What the app saves

- A manual mark stays aligned with the printed value after zooming or reopening a PDF or image.
- The review records the page and box separately from the original OCR evidence and logs changes to the mark in review history.
- A verified invoice shows its saved links and requires reopening before a reviewer can edit them.
- Reviewers can still save or verify without marking a source. The existing warnings for missing analysis fields still apply.

See the [invoice review guide](INVOICE_REVIEW.md) for the current workflow and the [invoice processing demo](demo/README.md) for how OCR highlights are created.
