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
