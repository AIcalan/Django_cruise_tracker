from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model,login,logout,authenticate
from .forms import CustomUserCreationForm,CustomUserChangeForm

# Create your views here.
def index(request):
    return render(request, 'tracker/index.html')

def register(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('tracker:index')
    else:
        form = CustomUserCreationForm()
    return render(request, 'users/register.html', {'form': form})