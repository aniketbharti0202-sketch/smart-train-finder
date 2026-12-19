from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import DataSource

MAX_UPLOAD_BYTES = 2 * 1024 * 1024


class BootstrapMixin:
    """Gives every field Bootstrap's form-control look."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class RegisterForm(BootstrapMixin, UserCreationForm):
    pass


class LoginForm(BootstrapMixin, AuthenticationForm):
    pass


class VacancyImportForm(forms.Form):
    source = forms.ModelChoiceField(
        DataSource.objects.all(),
        help_text="Use a SAMPLE source unless the file really comes from an authorised live provider.")
    file = forms.FileField(help_text="CSV, up to 2 MB")

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("File is larger than 2 MB.")
        try:
            return upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise forms.ValidationError("File must be a UTF-8 text (CSV) file.")
