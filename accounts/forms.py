import re

from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User

PHONE_RE = re.compile(r'^\+?[0-9 ]{7,15}$')


class RegisterForm(UserCreationForm):
    privacy_accepted = forms.BooleanField(
        required=True,
        label='I have read and accept the campus data privacy notice.',
    )

    class Meta:
        model = User
        fields = ('email', 'full_name', 'reg_no', 'phone', 'password1', 'password2')
        widgets = {
            'email': forms.EmailInput(attrs={'placeholder': 'you@lpu.in'}),
            'full_name': forms.TextInput(attrs={'placeholder': 'e.g. Rohan Verma'}),
            'reg_no': forms.TextInput(attrs={'placeholder': 'Registration / employee no.'}),
            'phone': forms.TextInput(attrs={'placeholder': 'e.g. 9876500000'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # A phone number is required at registration — it's what the verification step confirms.
        self.fields['phone'].required = True

    def clean_phone(self):
        phone = self.cleaned_data['phone'].strip()
        if not PHONE_RE.match(phone):
            raise forms.ValidationError('Enter a valid phone number (digits only, 7–15 characters).')
        return phone

    def save(self, commit=True):
        user = super().save(commit=False)
        user.accept_privacy_notice()
        if commit:
            user.save()
        return user


class PhoneOTPForm(forms.Form):
    otp = forms.CharField(
        max_length=6, min_length=6,
        widget=forms.TextInput(attrs={'placeholder': '6-digit code', 'inputmode': 'numeric', 'autofocus': True}),
    )


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('full_name', 'phone')
        widgets = {
            'full_name': forms.TextInput(attrs={'placeholder': 'e.g. Rohan Verma'}),
            'phone': forms.TextInput(attrs={'placeholder': 'e.g. 9876500000'}),
        }
