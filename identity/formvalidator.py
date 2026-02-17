from django import forms
from .models import CustomUser


class RegisterForm(forms.ModelForm):
    first_name = forms.CharField(max_length=30, required=True)
    last_name = forms.CharField(max_length=30, required=True)
    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'email', 'gender', 'contact', 'password', 'internal_member']