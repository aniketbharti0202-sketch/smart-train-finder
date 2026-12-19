from django.contrib.auth.forms import AuthenticationForm, UserCreationForm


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
