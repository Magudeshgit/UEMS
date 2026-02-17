from django.shortcuts import render, redirect
from django.urls import reverse, reverse_lazy
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from .models import BaseConfiguration, YearOfStudy, Department, StudentProfile, ExternalStudentProfile, FacultyProfile, CustomUser
from .formvalidator import RegisterForm
from .helpers import generate_token, validate_token, create_user_profile, verification_mandate
from django.core.exceptions import ObjectDoesNotExist
from django.contrib.auth.views import PasswordResetView
from django.contrib.messages.views import SuccessMessageMixin
from django.utils import timezone

def signin(request):
    base_configuration = BaseConfiguration.objects.get(active = True)
    return render(request, 'identity/signin.html', {"base_configuration": base_configuration})
def signup(request):
    base_configuration = BaseConfiguration.objects.get(active = True)
    yos = YearOfStudy.objects.all()
    dept = Department.objects.all()
    return render(request, 'identity/signup.html', {"base_configuration": base_configuration,
                                                    "yos": yos,
                                                    "depts": dept
                                                    })
def auth_closed(request):
    return render(request, 'identity/fallback_pages/authentication_closed.html')

def signin_submit(request):
    if request.method == "POST":
        email = request.POST.get("email")
        password = request.POST.get("password")
        user = authenticate(request, email=email, password=password)
        if user is not None:
            verification_flow = verification_mandate(user)
            if verification_flow is None:
                login(request, user)
                return redirect("home")
            else:
                return verification_flow
        messages.error(request, "Invalid email or password.")
    return redirect("signin")

def signup_submit(request):
    # print(request.url)
    if request.method == "POST":

        form = RegisterForm(request.POST)
        if form.is_valid(): 
            user = form.save(commit=False)
            user.set_password(form.cleaned_data.get("password"))
            user.save()

            create_user_profile(user, request.POST.get("user_type"), request.POST)
            
            verification_flow = verification_mandate(user, request.build_absolute_uri())
            
            return redirect("home") if verification_flow is None else verification_flow
        else:
            for field_errors in form.errors.values():
                messages.add_message(request, messages.ERROR, field_errors)
    return redirect("signup")

def verify_email_info(request, user_id):
    if request.method == "POST":
        user = CustomUser.objects.get(id=int(validate_token(user_id)))
        verification_mandate(user)

    return render(request, 'identity/email_sent.html', {"user_id": user_id})

def verify_email(request, token):
    token_data = validate_token(token)
    if token_data is None:
        messages.error(request, "Invalid or expired verification link.")
        return redirect("signin")
    
    user_id = token_data.get("user_id")
    try:
        user = CustomUser.objects.get(id=user_id)
        if user.verified:
            messages.warning(request, "This email is already verified, please sign in.")
            return redirect("signin")
        
        user.verified = True
        user.save()

        login(request, user)
        messages.success(request, "Email verified successfully. You are now logged in.")
        return redirect("home")
    except ObjectDoesNotExist:
        messages.error(request, "The Verification link is invalid or the user does not exist.")
        return redirect("signin")
    

# Forgot Password
class password_reset(SuccessMessageMixin, PasswordResetView):
    template_name = 'identity/forgot_password.html'
    email_template_name = 'identity/email/forgot_password_text.html'
    html_email_template_name = 'identity/email/forgot_password_email.html'
    success_url  = reverse_lazy('passwordresetmailsent')
    extra_email_context = {
        "request_time": timezone.now().strftime("%B %d, %Y, %I:%M %p"),
    }

def passwordResetMailSent(request):
    return render(request, 'identity/forgot_password_email_sent.html')