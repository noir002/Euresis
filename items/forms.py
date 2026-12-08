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
    location = forms.ChoiceField(choices=[], required=False, label='Location (pick from the list)')

    class Meta:
        model = Item
        fields = ['title', 'description', 'colour', 'brand', 'event_time', 'location_other']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Black Dell laptop'}),
            'description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Any other details that might help — where exactly, distinguishing marks, etc.'}),
            'colour': forms.TextInput(attrs={'placeholder': 'e.g. Black'}),
            'brand': forms.TextInput(attrs={'placeholder': 'e.g. Dell'}),
            'location_other': forms.TextInput(attrs={'placeholder': "Not listed? Type the location here instead"}),
        }
        labels = {'location_other': "Can't find it above?"}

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
        location_id = self.cleaned_data.get('location') or None
        item.location_id = location_id
        # The dropdown wins if both were filled in — the freeform text is only ever meant
        # as a fallback for "it's not in the list", not a second, conflicting location.
        item.location_other = '' if location_id else self.cleaned_data.get('location_other', '').strip()
        if commit:
            item.save()
        return item
