import re


def clean_text(text):
    text = re.sub(r"[ \t]+", " ", text)      # many spaces -> one
    text = re.sub(r" ?\n ?", "\n", text)     # trim around line breaks
    text = re.sub(r"(?<![.:?!\n])\n(?=[a-z])", " ", text)  # rejoin sentences
    text = re.sub(r"\n{3,}", "\n\n", text)   # limit blank lines
    return text.strip()