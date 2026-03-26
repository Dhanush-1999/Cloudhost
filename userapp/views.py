from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.db.models import Q, Sum
from django.utils import timezone
from django.contrib import messages
from django.conf import settings
from django.contrib.auth.hashers import make_password, check_password
from django.http import FileResponse
from functools import wraps

from userapp.models import UserModel, FileUploadModel, OTPCode
# Create your views here.


def login_required(view_func):
    """Decorator to protect views - requires valid session with existing user in DB."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user_id = request.session.get('user_id')
        
        # Check if session has user_id
        if not user_id:
            messages.info(request, 'You must be logged in to continue.')
            return redirect('user_login')
        
        # Verify user exists in DB (session validation)
        try:
            user = UserModel.objects.get(user_id=user_id)
        except UserModel.DoesNotExist:
            # User deleted or session corrupted
            request.session.flush()
            messages.error(request, 'Session invalid. Please log in again.')
            return redirect('user_login')
        
        # Store user object in request for view access
        request.user_obj = user
        return view_func(request, *args, **kwargs)

    return wrapper



def _send_sms(mobile, message):
    """Send SMS via Fast2SMS (API key from settings). Falls back to console in dev mode."""
    api_key = getattr(settings, 'FAST2SMS_API_KEY', None)
    
    # Dev/test mode: print OTP to console
    if not api_key:
        print(f"\n{'='*60}")
        print(f"SMS MESSAGE (DEV MODE - No API Key)")
        print(f"To: {mobile}")
        print(f"Message: {message}")
        print(f"{'='*60}\n")
        return {'status': 'success', 'mode': 'dev'}

    url = 'https://www.fast2sms.com/dev/bulkV2'
    payload = {
        'sender_id': 'FSTSMS',
        'message': message,
        'language': 'english',
        'route': 'p',
        'numbers': str(mobile)
    }
    headers = {
        'authorization': api_key,
        'Content-Type': 'application/x-www-form-urlencoded',
        'Cache-Control': 'no-cache'
    }

    try:
        import requests
        response = requests.request('POST', url, data=payload, headers=headers, timeout=15)
        response.raise_for_status()
        print(f"SMS sent to {mobile}: {response.json()}")
        return response.json()
    except Exception as exc:
        print(f"WARNING: Failed to send SMS: {exc}")
        return {'status': 'failed', 'error': str(exc)}


def _generate_otp(user, file=None):
    import random
    from datetime import timedelta

    code = str(random.randint(100000, 999999))
    expires_at = timezone.now() + timedelta(minutes=10)

    OTPCode.objects.create(user=user, file=file, otp_code=code, expires_at=expires_at, used=False)
    return code         


def user_register(request):
    if request.method == 'POST':
        user_name = request.POST.get('user_name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        raw_password = request.POST.get('password', '').strip()
        mobile = request.POST.get('mobile', '').strip()
        dob = request.POST.get('dob')
        location = request.POST.get('location', '').strip()
        user_image = request.FILES.get('user_image')

        # Validation
        if not user_name:
            messages.error(request, 'Username is required.')
            return render(request, 'user/user-register.html')
        
        if not email or '@' not in email:
            messages.error(request, 'Valid email is required.')
            return render(request, 'user/user-register.html')
        
        if not raw_password or len(raw_password) < 6:
            messages.error(request, 'Password must be at least 6 characters.')
            return render(request, 'user/user-register.html')
        
        if not mobile or len(mobile) < 10:
            messages.error(request, 'Valid mobile number is required.')
            return render(request, 'user/user-register.html')
        
        if not dob:
            messages.error(request, 'Date of birth is required.')
            return render(request, 'user/user-register.html')

        if UserModel.objects.filter(email=email).exists():
            messages.error(request, 'Email already registered.')
            return render(request, 'user/user-register.html')

        try:
            password = make_password(raw_password)
            user = UserModel.objects.create(
                user_name=user_name,
                email=email,
                password=password,
                mobile=mobile,
                location=location,
                dob=dob,
                user_image=user_image,
                status='pending',  # Awaiting admin approval
            )

            otp_code = _generate_otp(user)
            sms_result = _send_sms(user.mobile, f'Welcome to CloudHost! Your OTP is: {otp_code}')
            
            request.session['user_id'] = user.user_id
            messages.success(request, f'Account created! An OTP has been sent to {user.mobile}. Please verify to complete registration.')
            return redirect('user_otp')
        except Exception as e:
            messages.error(request, f'Registration failed: {str(e)}')
            return render(request, 'user/user-register.html')

    return render(request, 'user/user-register.html')



@login_required
def user_otp(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('user_login')

    try:
        user = UserModel.objects.get(user_id=user_id)
    except UserModel.DoesNotExist:
        messages.error(request, 'User session invalid.')
        request.session.flush()
        return redirect('user_login')

    if request.method == 'POST':
        otp_input = request.POST.get('otp', '').strip()

        if not otp_input:
            messages.error(request, 'Please enter the OTP.')
            return render(request, 'user/user-otp.html')

        try:
            otp_obj = OTPCode.objects.filter(
                user=user,
                otp_code=otp_input,
                used=False,
                expires_at__gte=timezone.now(),
            ).latest('created_at')
        except OTPCode.DoesNotExist:
            messages.error(request, 'Invalid or expired OTP. Please try again.')
            return render(request, 'user/user-otp.html')

        otp_obj.used = True
        otp_obj.save(update_fields=['used'])

        # After OTP verification, set status to accepted
        user.status = 'accepted'
        user.save(update_fields=['status'])

        messages.success(request, 'OTP verified successfully. Your account is accepted. Please log in.')
        return redirect('user_login')

    # Already accepted users should go to dashboard instead of re-verifying
    if user.status == 'accepted':
        messages.info(request, 'Your account is already verified. Please log in.')
        return redirect('user_login')

    return render(request, 'user/user-otp.html')

@login_required
def user_dashboard(request):
    user_id = request.session.get('user_id')
    users = UserModel.objects.count()
    files = FileUploadModel.objects.count()
    total_downloads = FileUploadModel.objects.filter(user_id=user_id).aggregate(total=Sum('download_count'))['total'] or 0
    return render(request, 'user/user-dashboard.html', {'users': users, 'file': files, 'total_downloads': total_downloads})


@login_required
def download_file(request):
    file_id = request.session.get('file_id')
    user_id = request.session.get('user_id')
    
    if not file_id:
        messages.error(request, 'No file selected for download.')
        return redirect('data_search')

    # Authorization: verify file belongs to logged-in user
    file_entry = get_object_or_404(FileUploadModel, file_id=file_id, user_id=user_id)
    return render(request, 'user/download-file.html', {'file': file_entry})

@login_required
def download_otp(request):
     user_id = request.session.get('user_id')
     file_id = request.session.get('file_id')
     
     if request.method == 'POST':
         otp_input = request.POST.get('otp', '').strip()

         try:
             user = UserModel.objects.get(user_id=user_id)
         except UserModel.DoesNotExist:
             messages.error(request, 'User session invalid.')
             request.session.flush()
             return redirect('user_login')

         try:
             otp_obj = OTPCode.objects.filter(
                 user=user,
                 otp_code=otp_input,
                 used=False,
                 expires_at__gte=timezone.now(),
             ).latest('created_at')
         except OTPCode.DoesNotExist:
             messages.error(request, 'Invalid or expired OTP.')
             return render(request, 'user/download-otp.html')

         otp_obj.used = True
         otp_obj.save(update_fields=['used'])

         # Serve the file directly only if accepted
         file_entry = get_object_or_404(FileUploadModel, file_id=request.session['file_id'], user_id=user_id)

         if file_entry.status == 'rejected':
             messages.error(request, 'File access denied by admin.')
             return redirect('data_search')

         if file_entry.status != 'accepted':
             messages.warning(request, 'File is not yet accepted by admin.')
             return redirect('data_search')

         file_entry.download_count += 1
         file_entry.save(update_fields=['download_count'])
         
         response = FileResponse(file_entry.file.open(), as_attachment=True, filename=file_entry.file_name)
         return response

     return render(request, 'user/download-otp.html')
@login_required
def data_search(request):
    user_id = request.session.get('user_id')
    query = request.POST.get('search', '').strip() if request.method == 'POST' else ''
    
    # Authorization: filter only current user's accepted files
    if query:
        files = FileUploadModel.objects.filter(
            user_id=user_id,
            status='accepted'
        ).filter(
            Q(file_id__icontains=query)
            | Q(file_name__icontains=query)
            | Q(file_type__icontains=query)
            | Q(file_size__icontains=query)
            | Q(file_uploaded_date__icontains=query)
        )
    else:
        files = FileUploadModel.objects.filter(user_id=user_id, status='accepted').order_by('file_uploaded_date')

    return render(request, 'user/data-search.html', {'data': files})
    
@login_required
def download_btn(request, id):
    user_id = request.session.get('user_id')
    user = get_object_or_404(UserModel, user_id=user_id)
    file_entry = get_object_or_404(FileUploadModel, file_id=id, user=user)

    if file_entry.status == 'rejected':
        messages.error(request, 'File access denied by admin.')
        return redirect('data_search')

    if file_entry.status != 'accepted':
        messages.warning(request, 'Your requested file is not yet accepted by admin for download.')
        return redirect('data_search')

    otp_code = _generate_otp(user, file=file_entry)
    _send_sms(user.mobile, f'Welcome to CloudHost, your Private Key OTP is {otp_code}.')

    request.session['file_id'] = file_entry.file_id
    return redirect('download_otp')
    

@login_required
def data_storage(request):
    if request.method == 'POST' and request.FILES.get('file'):
        uploaded = request.FILES['file']
        user = get_object_or_404(UserModel, user_id=request.session['user_id'])

        # Read contents to calculate MD5 hash
        import hashlib

        file_content = uploaded.read()
        file_hash = hashlib.md5(file_content).hexdigest()

        # Reset file pointer so Django can save the file later
        uploaded.seek(0)

        existing_file = FileUploadModel.objects.filter(file_hash=file_hash).first()

        if existing_file:
            # Duplicate file detected
            existing_file.reference_count = (existing_file.reference_count or 1) + 1
            existing_file.save(update_fields=['reference_count'])
            messages.warning(request, 'Duplicate file detected. File rejected to save storage. Reference count incremented.')
        else:
            # New file - auto-accept
            FileUploadModel.objects.create(
                user=user,
                file=uploaded,
                file_name=uploaded.name,
                file_size=uploaded.size,
                file_type=uploaded.content_type,
                file_hash=file_hash,
                reference_count=1,
                status='accepted',  # Auto-accept new files
            )
            messages.success(request, 'File uploaded and accepted successfully.')

    return render(request, 'user/data-storage.html')


@login_required
def data_download(request):
    return render(request, 'user/secure-data-download.html')    


@login_required
def key_verification(request):
    return render(request, 'user/key-verification-page.html')


@login_required
def profile(request):
    user = get_object_or_404(UserModel, user_id=request.session['user_id'])

    if request.method == 'POST':
        user.user_name = request.POST.get('user_name', user.user_name)
        user.email = request.POST.get('email', user.email).strip().lower()
        user.mobile = request.POST.get('mobile', user.mobile)
        user.location = request.POST.get('location', user.location)
        user.dob = request.POST.get('dob', user.dob)

        if request.FILES.get('user_image'):
            user.user_image = request.FILES['user_image']

        user.save()  # single write
        messages.success(request, 'Profile updated successfully')

    return render(request, 'user/my-profile.html', {'data': user})


def user_login(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        raw_password = request.POST.get('password', '')

        if not email or not raw_password:
            messages.error(request, 'Please provide both email and password.')
            return render(request, 'user/user-login.html')

        try:
            user = UserModel.objects.get(email=email)

            is_password_valid = check_password(raw_password, user.password)
            # back-compat for legacy plain-text password entries (if any)
            if not is_password_valid and raw_password == user.password:
                is_password_valid = True

            if not is_password_valid:
                messages.error(request, 'Invalid email or password.')
                return render(request, 'user/user-login.html')

            # Check user status
            if user.status == 'rejected':
                user.status = 'pending'
                user.save(update_fields=['status'])
                request.session['user_id'] = user.user_id

                otp_code = _generate_otp(user)
                _send_sms(user.mobile, f'Your CloudHost OTP is: {otp_code}. Please enter this code to complete verification.')

                messages.warning(request, 'Your account was rejected; a new OTP has been sent for re-verification.')
                return redirect('user_otp')

            if user.status != 'accepted':
                # User hasn't verified OTP yet or awaiting admin approval
                request.session['user_id'] = user.user_id

                otp_code = _generate_otp(user)
                _send_sms(user.mobile, f'Your CloudHost OTP is: {otp_code}. Please enter this code to complete verification.')

                messages.info(request, 'Please verify your OTP to complete registration. An OTP has been sent to your registered mobile.')
                return redirect('user_otp')

            # User is accepted and verified
            request.session['user_id'] = user.user_id
            request.session['user_name'] = user.user_name
            messages.success(request, 'Logged in successfully.')
            return redirect('user_dashboard')

        except UserModel.DoesNotExist:
            messages.error(request, 'Invalid email or password.')
            return render(request, 'user/user-login.html')

    return render(request, 'user/user-login.html')


def user_logout(request):
    """Clear session and redirect to login page."""
    request.session.flush()
    messages.success(request, 'Logged out successfully.')
    return redirect('user_login')
