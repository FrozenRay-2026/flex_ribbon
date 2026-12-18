# -*- coding: utf-8 -*-
# QGIS FlexRibbon (QGIS plugin) - MIT License
"""Japanese / English texts of the plugin.

The source texts are Japanese; tr() returns the English text of the table in
i18n_en.py when the language is English. Texts with variables are written as
"... {0} ..." and filled in with str.format after tr()."""

LANGUAGES = ("ja", "en")

_language = "ja"


def language():
    return _language


def set_language(code):
    global _language
    _language = code if code in LANGUAGES else "ja"


def tr(text):
    if _language == "ja":
        return text
    from .i18n_en import EN
    return EN.get(text, text)
