"""Presentation wording for verification results and saved model findings."""

import re


_AGENT_NAMES = {"CedarLens": "Lens", "CedarGuard": "Guard", "CedarLocate": "Locate", "CedarMatch": "Match"}
_AGENT_NAME = re.compile(r"\b(?:" + "|".join(_AGENT_NAMES) + r")\b")


def agent_display_text(text):
    """Short names for UI labels/prose, never captured prompts or API payloads."""
    return _AGENT_NAME.sub(lambda match: _AGENT_NAMES[match.group()], text) if text else text


def decision_text(text):
    if not text:
        return text
    return agent_display_text(text).replace(
        "Required document, evidence and matching checks passed under the fictional US policy.",
        "All required document, evidence and matching checks passed under the applicable verification policy.",
    )


_LABEL_NOTES = (
    "This image alone does not establish fraud.",
    "The synthetic-example label is not evidence of tampering.",
    "The synthetic-sample label is not evidence of tampering.",
    "The synthetic specimen label is not evidence of tampering.",
    "The specimen label does not itself indicate tampering.",
    "The explicit specimen label is not evidence of tampering.",
    "The specimen notice is not evidence of tampering.",
    "The specimen notice identifies the document as non-valid but is not itself evidence of tampering.",
    "The fictional-specimen labels do not indicate tampering.",
    "The fictional specimen markings do not indicate tampering.",
)
_LABEL_NOTE = re.compile(r"\b(?:" + "|".join(map(re.escape, _LABEL_NOTES)) + r")[ \t]*", re.IGNORECASE)


def integrity_text(text):
    if not text:
        return text
    # Drop sample-label commentary and keep the associated visual observations.
    return (_LABEL_NOTE.sub("", agent_display_text(text))
            .replace("The page is marked as a fictional specimen, and the inconsistency", "The inconsistency")
            .replace(" and labels itself as a fictional specimen.", ".")
            .replace(" on the fictional specimen.", " on the document.")
            .strip())
