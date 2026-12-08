from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeDoneView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy

from core.services import log_action
from notifications.services import notify, send_template_email
from .decorators import admin_required
from .forms import PhoneOTPForm, ProfileForm, RegisterForm
from .models import User
from .services import send_phone_otp, verify_phone_otp


def register(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            group, _ = Group.objects.get_or_create(name='Student/Staff')
            user.groups.add(group)
            # A public self-registration always starts unverified and pending — see
            # accounts/models.py for why every other way of creating a User doesn't.
            user.phone_verified = False
            user.approval_status = User.APPROVAL_PENDING
            user.save(update_fields=['phone_verified', 'approval_status'])
            send_phone_otp(user)
            login(request, user)
            messages.info(request, 'We emailed a verification code to confirm your phone number.')
            return redirect('accounts:verify_phone')
    else:
        form = RegisterForm()
    return render(request, 'accounts/register.html', {'form': form})


@login_required
def verify_phone(request):
    if request.user.phone_verified:
        return redirect('accounts:pending_approval' if request.user.is_pending_approval() else 'dashboard')

    if request.method == 'POST' and 'resend' in request.POST:
        send_phone_otp(request.user)
        messages.success(request, 'A new code has been emailed to you.')
        return redirect('accounts:verify_phone')

    if request.method == 'POST':
        form = PhoneOTPForm(request.POST)
        if request.user.phone_otp_locked():
            messages.error(request, 'Too many wrong codes — request a new one.')
        elif form.is_valid():
            if verify_phone_otp(request.user, form.cleaned_data['otp']):
                messages.success(request, 'Phone number verified.')
                return redirect('accounts:pending_approval' if request.user.is_pending_approval() else 'dashboard')
            remaining = request.user.MAX_PHONE_OTP_ATTEMPTS - request.user.phone_otp_attempts
            messages.error(request, f'Incorrect or expired code. {remaining} attempt(s) left before you must resend.')
    else:
        form = PhoneOTPForm()
    return render(request, 'accounts/verify_phone.html', {'form': form})


@login_required
def pending_approval(request):
    if request.user.is_approved_member():
        return redirect('dashboard')
    return render(request, 'accounts/pending_approval.html')


@login_required
@admin_required
def manage_users(request):
    pending = User.objects.filter(approval_status=User.APPROVAL_PENDING).order_by('date_joined')
    active = (
        User.objects.filter(approval_status=User.APPROVAL_APPROVED, is_active=True)
        .exclude(pk=request.user.pk).order_by('full_name', 'email')
    )
    return render(request, 'accounts/manage_users.html', {'pending': pending, 'active': active})


@login_required
@admin_required
def approve_user(request, pk):
    user = get_object_or_404(User, pk=pk, approval_status=User.APPROVAL_PENDING)
    if request.method == 'POST':
        user.approval_status = User.APPROVAL_APPROVED
        user.save(update_fields=['approval_status'])
        log_action(request.user, 'user_approve', target_type='User', target_id=user.pk, details=user.email)
        notify(
            user, 'Your Euresis account has been approved — you can now report and claim items.',
            subject='Your Euresis account is approved', template='account_approved',
        )
        messages.success(request, f'{user.get_full_name()} approved.')
    return redirect('accounts:manage_users')


@login_required
@admin_required
def reject_user(request, pk):
    user = get_object_or_404(User, pk=pk, approval_status=User.APPROVAL_PENDING)
    if request.method == 'POST':
        email = user.email
        log_action(request.user, 'user_reject', target_type='User', target_id=user.pk, details=email)
        send_template_email(email, 'Your Euresis registration was not approved', 'generic', {
            'message': (
                "Your Euresis account request couldn't be verified as an LPU campus member and has "
                'been declined. Contact campus security if you believe this is a mistake.'
            ),
        })
        user.delete()  # nothing references a never-approved account yet, so a hard delete is safe
        messages.success(request, f'Registration for {email} rejected and removed.')
    return redirect('accounts:manage_users')


@login_required
@admin_required
def delete_user_confirm(request, pk):
    target = get_object_or_404(User, pk=pk, approval_status=User.APPROVAL_APPROVED)
    return render(request, 'accounts/delete_user_confirm.html', {'target': target})


@login_required
@admin_required
def delete_user(request, pk):
    target = get_object_or_404(User, pk=pk, approval_status=User.APPROVAL_APPROVED)
    if request.method == 'POST':
        if request.POST.get('confirm_email', '').strip().lower() != target.email.lower():
            messages.error(request, "That didn't match the account's email — nothing was removed.")
            return redirect('accounts:delete_user_confirm', pk=target.pk)
        log_action(request.user, 'user_remove', target_type='User', target_id=target.pk, details=target.email)
        target.anonymise()  # keeps any claims/handovers/custody history intact, just scrubs identity
        target.save()
        messages.success(request, 'User removed.')
    return redirect('accounts:manage_users')


class EuresisLoginView(LoginView):
    template_name = 'accounts/login.html'


class EuresisLogoutView(LogoutView):
    pass


@login_required
def profile(request):
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated.')
            return redirect('accounts:profile')
    else:
        form = ProfileForm(instance=request.user)
    return render(request, 'accounts/profile.html', {'form': form})


class EuresisPasswordChangeView(PasswordChangeView):
    template_name = 'accounts/password_change_form.html'
    success_url = reverse_lazy('accounts:password_change_done')


class EuresisPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = 'accounts/password_change_done.html'


class EuresisPasswordResetView(PasswordResetView):
    template_name = 'accounts/password_reset_form.html'
    email_template_name = 'accounts/password_reset_email.txt'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')


class EuresisPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class EuresisPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    success_url = reverse_lazy('accounts:password_reset_complete')


class EuresisPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'


@login_required
def delete_account(request):
    if request.method == 'POST':
        user = request.user
        log_action(user, 'account_delete', target_type='User', target_id=user.pk, details='Account anonymised by owner request.')
        user.anonymise()
        user.save()
        logout(request)
        messages.success(request, 'Your account has been deleted.')
        return redirect('home')
    return render(request, 'accounts/delete_confirm.html')
