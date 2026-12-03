from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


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

    def save(self, commit=True):
        user = super().save(commit=False)
        user.accept_privacy_notice()
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('full_name', 'phone')
        widgets = {
            'full_name': forms.TextInput(attrs={'placeholder': 'e.g. Rohan Verma'}),
            'phone': forms.TextInput(attrs={'placeholder': 'e.g. 9876500000'}),
        }
