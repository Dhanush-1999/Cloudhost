from django.db import models
from django.contrib.auth.hashers import make_password

# Create your models here.

USER_STATUS_CHOICES = [
    ('pending', 'Pending'),
    ('accepted', 'Accepted'),
    ('rejected', 'Rejected'),
]

FILE_STATUS_CHOICES = [
    ('pending', 'Pending'),
    ('accepted', 'Accepted'),
    ('rejected', 'Rejected'),
]


class UserModel(models.Model):
    user_id = models.AutoField(primary_key=True)
    user_name = models.CharField(help_text='user_name', max_length=50)
    email = models.CharField(help_text='email', max_length=50, unique=True)
    password = models.CharField(help_text='password', max_length=128)  # For hashed passwords
    mobile = models.BigIntegerField(help_text='mobile')
    location = models.CharField(help_text='location', max_length=200)
    dob = models.DateField(help_text='dob')
    user_image = models.ImageField(upload_to='user_image', blank=True, null=True)
    status = models.CharField(max_length=20, choices=USER_STATUS_CHOICES, default='pending')
    reg_date = models.DateField(auto_now_add=True)

    class Meta:
        db_table = 'user_details'

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def __str__(self):
        return self.user_name


class FileUploadModel(models.Model):
    file_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(UserModel, on_delete=models.CASCADE, related_name='files')
    file = models.FileField(upload_to='user_image/')
    file_name = models.CharField(help_text='file_name', max_length=200)
    file_size = models.BigIntegerField(help_text='file_size', null=True)
    file_type = models.CharField(help_text='file_type', max_length=300)
    file_hash = models.CharField(help_text='MD5 hash of file content', max_length=32, db_index=True, null=True, blank=True)
    reference_count = models.PositiveIntegerField(help_text='Number of deduplicated references', default=1)
    download_count = models.PositiveIntegerField(help_text='Number of times this file has been downloaded', default=0)
    status = models.CharField(max_length=20, choices=FILE_STATUS_CHOICES, default='pending')
    file_uploaded_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'file_details'

    def __str__(self):
        return self.file_name


class OTPCode(models.Model):
    user = models.ForeignKey(UserModel, on_delete=models.CASCADE, related_name='otp_codes')
    file = models.ForeignKey(FileUploadModel, on_delete=models.CASCADE, null=True, blank=True, related_name='otp_codes')
    otp_code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)

    class Meta:
        db_table = 'otp_codes'

    def __str__(self):
        return f"OTP for {self.user.user_name}: {self.otp_code}"

    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expires_at



        
