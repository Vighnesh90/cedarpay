"""Render a merchant draft with browser clipboard feedback."""

from html import escape

from streamlit.components.v1 import html


def render_merchant_clipboard(draft):
    markup = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
    body {
        margin: 0;
        color: #172b24;
        font: 15px/1.5 system-ui, sans-serif;
    }
    textarea {
        display: block;
        box-sizing: border-box;
        width: 100%;
        height: 110px;
        padding: 10px 12px;
        margin: 0 0 8px;
        resize: none;
        border: 1px solid #a6b8ae;
        border-radius: 8px;
        background: #fff;
        color: inherit;
        font: inherit;
    }
    button {
        padding: 6px 12px;
        border: 1px solid #106b52;
        border-radius: 8px;
        background: #fff;
        color: #106b52;
        cursor: pointer;
        font: inherit;
        font-weight: 600;
    }
    button:hover { background: #eaf3ef; }
    :focus-visible { outline: 2px solid #106b52; outline-offset: -2px; }
    #copy-status { min-height: 24px; margin: 4px 0 0; }
</style>
</head>
<body>
<textarea id="merchant-draft" aria-label="Merchant response draft" readonly spellcheck="false">
__DRAFT__</textarea>
<button id="copy-response" type="button">Copy response</button>
<p id="copy-status" role="status"></p>
<script>
    const draft = document.getElementById('merchant-draft');
    const button = document.getElementById('copy-response');
    const status = document.getElementById('copy-status');

    button.addEventListener('click', async () => {
        status.textContent = '';
        let copied = false;
        try {
            if (navigator.clipboard) {
                await navigator.clipboard.writeText(draft.value);
                copied = true;
            }
        } catch {
            // An embedded page may lack Clipboard API permission.
        }
        if (!copied) {
            draft.focus({preventScroll: true});
            draft.select();
            try {
                copied = document.execCommand('copy');
            } catch {
                // The selection is still available for a manual copy.
            }
            if (copied) button.focus({preventScroll: true});
        }
        status.textContent = copied
            ? 'Copied to clipboard.'
            : 'Draft selected. Press Cmd+C or Ctrl+C to copy.';
    });
</script>
</body>
</html>"""
    html(markup.replace("__DRAFT__", escape(draft)), height=215)
