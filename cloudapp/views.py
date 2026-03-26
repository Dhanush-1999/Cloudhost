from django.shortcuts import render, get_object_or_404, redirect
from django.db.models import Q, Sum
from django.contrib import messages
from functools import wraps
from userapp.models import UserModel, FileUploadModel
from mainapp.models import *
from cloudapp.models import *


def cloud_login_required(view_func):
    """Decorator to protect cloud admin views - requires cloud admin session."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.session.get('cloud_logged_in'):
            messages.info(request, 'You must be logged in as cloud admin to continue.')
            return redirect('cloud_login')
        return view_func(request, *args, **kwargs)
    return wrapper


def cloud_login(request):
    if request.method == 'POST':
        cloud = request.POST.get('cloud', '').strip()
        if cloud == 'cloud':
            request.session['cloud_logged_in'] = True
            messages.success(request, 'Cloud admin logged in successfully.')
            return redirect('cloud_dashboard')
        else:
            messages.error(request, 'Invalid cloud admin credentials.')
    return render(request, 'user/cloud-login.html')


def cloud_logout(request):
    """Clear cloud admin session and redirect to cloud login page."""
    request.session.pop('cloud_logged_in', None)
    messages.success(request, 'Cloud admin logged out successfully.')
    return redirect('cloud_login')


@cloud_login_required
def cloud_dashboard(request):
    users = UserModel.objects.count()
    files = FileUploadModel.objects.count()
    total_downloads = FileUploadModel.objects.aggregate(total=Sum('download_count'))['total'] or 0
    return render(request, 'cloud/cloud-dashboard.html', {'users': users, 'file': files, 'total_downloads': total_downloads})


@cloud_login_required
def cloud_manage_users(request):
    data = UserModel.objects.all().order_by('-reg_date')

    if request.method == 'POST':
        search = request.POST.get('search', '').strip()
        if search:
            data = UserModel.objects.filter(
                Q(user_id__icontains=search) |
                Q(user_name__icontains=search) |
                Q(email__icontains=search) |
                Q(mobile__icontains=search) |
                Q(location__icontains=search) |
                Q(status__icontains=search)
            ).order_by('-reg_date')

    return render(request, 'cloud/cloud-manage-users.html', {'data': data})


@cloud_login_required
def cloud_view_files(request):
    data = FileUploadModel.objects.all().order_by('-file_uploaded_date')
    if request.method == 'POST':
        search = request.POST.get('search', '').strip()
        if search:
            data = FileUploadModel.objects.filter(
                Q(file_id__icontains=search) |
                Q(file_name__icontains=search) |
                Q(file_type__icontains=search) |
                Q(file_size__icontains=search) |
                Q(status__icontains=search)
            ).order_by('-file_uploaded_date')
    return render(request, 'cloud/cloud-view-files.html', {'data': data})


@cloud_login_required
def cloud_user_authentications(request):
    # Show all files with their status for admin review
    data = FileUploadModel.objects.all().order_by('-file_uploaded_date')
    
    if request.method == 'POST':
        search = request.POST.get('search', '').strip()
        if search:
            data = FileUploadModel.objects.filter(
                Q(file_id__icontains=search) |
                Q(file_name__icontains=search) |
                Q(file_type__icontains=search) |
                Q(file_size__icontains=search) |
                Q(status__icontains=search)
            ).order_by('-file_uploaded_date')
    
    return render(request, 'cloud/cloud-user-authentications.html', {'data': data})


@cloud_login_required
def accept_user(request, id):
    try:
        user = get_object_or_404(UserModel, user_id=id)
        user.status = 'accepted'
        user.save(update_fields=['status'])
        messages.success(request, f'User {user.user_name} has been accepted.')
    except Exception as e:
        messages.error(request, f'Error accepting user: {str(e)}')
    return redirect('cloud_manage_users')


@cloud_login_required
def reject_user(request, id):
    try:
        user = get_object_or_404(UserModel, user_id=id)
        user.status = 'rejected'
        user.save(update_fields=['status'])
        messages.success(request, f'User {user.user_name} has been rejected.')
    except Exception as e:
        messages.error(request, f'Error rejecting user: {str(e)}')
    return redirect('cloud_manage_users')


@cloud_login_required
def accept_file(request, id):
    try:
        file_obj = get_object_or_404(FileUploadModel, file_id=id)
        file_obj.status = 'accepted'
        file_obj.save(update_fields=['status'])
        messages.success(request, f'File {file_obj.file_name} has been accepted.')
    except Exception as e:
        messages.error(request, f'Error accepting file: {str(e)}')
    return redirect('cloud_user_authentications')


@cloud_login_required
def reject_file(request, id):
    try:
        file_obj = get_object_or_404(FileUploadModel, file_id=id)
        file_obj.status = 'rejected'
        file_obj.save(update_fields=['status'])
        messages.success(request, f'File {file_obj.file_name} has been rejected.')
    except Exception as e:
        messages.error(request, f'Error rejecting file: {str(e)}')
    return redirect('cloud_user_authentications')      


