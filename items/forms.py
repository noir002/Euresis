from django import forms

from .models import Item


class ItemForm(forms.ModelForm):
    event_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'})
    )

    class Meta:
        model = Item
        fields = ['title', 'description', 'colour', 'brand', 'category', 'location', 'event_time']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }


PRIVATE_DETAIL_PAIRS = 5
