from django.contrib.auth.forms import AuthenticationForm, UserChangeForm, UserCreationForm
from .models import CustomUser




class CustomLoginForm(AuthenticationForm):
    pass


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = CustomUser
        fields = ('username', 'email')

class CustomUserChangeForm(UserChangeForm):
    class Meta:
        model = CustomUser
        fields = ('username', 'email')