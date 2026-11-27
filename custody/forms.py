from django import forms

from .models import DisposalRecord


class CustodyLogForm(forms.Form):
    shelf_location = forms.CharField(max_length=150)


class HandoverCompleteForm(forms.Form):
    otp = forms.CharField(max_length=6, min_length=6)
    id_checked = forms.BooleanField(required=True)
    proof_photo = forms.ImageField(required=True)


class DisposalForm(forms.Form):
    method = forms.ChoiceField(choices=DisposalRecord.METHOD_CHOICES)
