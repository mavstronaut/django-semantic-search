from django import forms
from django.conf import settings
from django.template.defaultfilters import filesizeformat

from .extract import SUPPORTED_EXTENSIONS, ExtractionError, content_type_for
from .retrieval import MODES


class SearchForm(forms.Form):
    q = forms.CharField(max_length=300, required=False, strip=True)
    mode = forms.ChoiceField(
        choices=[(mode, mode.title()) for mode in MODES], required=False, initial="hybrid"
    )

    def clean_mode(self) -> str:
        return self.cleaned_data.get("mode") or "hybrid"


class UploadForm(forms.Form):
    file = forms.FileField(
        widget=forms.ClearableFileInput(attrs={"accept": ",".join(SUPPORTED_EXTENSIONS)})
    )
    title = forms.CharField(max_length=255, required=False, strip=True)

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > settings.UPLOAD_MAX_BYTES:
            limit = filesizeformat(settings.UPLOAD_MAX_BYTES)
            raise forms.ValidationError(f"Files can be up to {limit}.")
        try:
            content_type_for(upload.name)
        except ExtractionError as exc:
            raise forms.ValidationError(str(exc)) from exc
        return upload
