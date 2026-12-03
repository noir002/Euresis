from django import forms

from .models import DisposalRecord


class CustodyLogForm(forms.Form):
    shelf_location = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'placeholder': 'e.g. Shelf A3'}))
    note = forms.CharField(max_length=300, required=False, widget=forms.Textarea(attrs={'rows': 2, 'placeholder': 'Any notes about the item or the finder (optional)'}))


class HandoverCompleteForm(forms.Form):
    otp = forms.CharField(max_length=6, min_length=6, widget=forms.TextInput(attrs={'placeholder': '6-digit code', 'inputmode': 'numeric'}))
    id_checked = forms.BooleanField(required=True)
    proof_photo = forms.ImageField(required=True)


class DisposalForm(forms.Form):
    method = forms.ChoiceField(choices=DisposalRecord.METHOD_CHOICES)
    note = forms.CharField(max_length=300, required=False, widget=forms.Textarea(attrs={'rows': 2, 'placeholder': 'Any notes about the disposal (optional)'}))


class IntakeSearchForm(forms.Form):
    item_code = forms.CharField(max_length=20, label='Item code', widget=forms.TextInput(attrs={'placeholder': 'e.g. EUR-0012'}))
