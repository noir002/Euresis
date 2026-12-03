from django import forms

from catalog.models import Category, Location
from catalog.services import grouped_choices
from .models import Item

PRIVATE_DETAIL_PAIRS = 5


class ItemForm(forms.ModelForm):
    event_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        label='When did this happen?',
    )
    category = forms.ChoiceField(choices=[], required=False)
    location = forms.ChoiceField(choices=[], required=False)

    class Meta:
        model = Item
        fields = ['title', 'description', 'colour', 'brand', 'event_time']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Black Dell laptop'}),
            'description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Any other details that might help — where exactly, distinguishing marks, etc.'}),
            'colour': forms.TextInput(attrs={'placeholder': 'e.g. Black'}),
            'brand': forms.TextInput(attrs={'placeholder': 'e.g. Dell'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].choices = [('', '— Select a category —')] + grouped_choices(Category)
        self.fields['location'].choices = [('', '— Select a location —')] + grouped_choices(Location)
        if self.instance.pk:
            if self.instance.category_id:
                self.fields['category'].initial = str(self.instance.category_id)
            if self.instance.location_id:
                self.fields['location'].initial = str(self.instance.location_id)

    def save(self, commit=True):
        item = super().save(commit=False)
        item.category_id = self.cleaned_data.get('category') or None
        item.location_id = self.cleaned_data.get('location') or None
        if commit:
            item.save()
        return item
