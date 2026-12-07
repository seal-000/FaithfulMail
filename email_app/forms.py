# forms.py
from django import forms

from .utils.fact_check import contains_name
from .utils.gemini import TONE_INSTRUCTIONS


class RephraseForm(forms.Form):
    text_to_rephrase = forms.CharField(widget=forms.Textarea, label='Enter text to convert into a professional email')
    protected_names = forms.CharField(required=False, widget=forms.Textarea)
    tone = forms.ChoiceField(
        choices=[(tone, tone.title()) for tone in TONE_INSTRUCTIONS],
        required=False,
        initial="professional",
        widget=forms.RadioSelect,
    )

    def clean_tone(self):
        return self.cleaned_data["tone"] or "professional"

    def clean_protected_names(self):
        names = [name.strip() for name in self.cleaned_data["protected_names"].splitlines() if name.strip()]
        text = self.cleaned_data.get("text_to_rephrase")
        if text and any(not contains_name(text, name) for name in names):
            raise forms.ValidationError("Each name must appear exactly as written in the original text.")
        return list(dict.fromkeys(names))
