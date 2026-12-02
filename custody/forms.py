from django import forms

from .models import DisposalRecord


class CustodyLogForm(forms.Form):
    shelf_location = forms.CharField(max_length=150)
    note = forms.CharField(max_length=300, required=False, widget=forms.Textarea(attrs={'rows': 2}))


class HandoverCompleteForm(forms.Form):
    otp = forms.CharField(max_length=6, min_length=6)
    id_checked = forms.BooleanField(required=True)
    proof_photo = forms.ImageField(required=True)


class DisposalForm(forms.Form):
    method = forms.ChoiceField(choices=DisposalRecord.METHOD_CHOICES)
    note = forms.CharField(max_length=300, required=False, widget=forms.Textarea(attrs={'rows': 2}))


class IntakeSearchForm(forms.Form):
    item_code = forms.CharField(max_length=20, label='Item code')
