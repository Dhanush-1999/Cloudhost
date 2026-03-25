from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('userapp', '0018_alter_usermodel_user_image'),
    ]

    operations = [
        migrations.AddField(
            model_name='fileuploadmodel',
            name='file_hash',
            field=models.CharField(help_text='MD5 hash of file content', max_length=32, db_index=True, null=True, blank=True),
        ),
        migrations.AddField(
            model_name='fileuploadmodel',
            name='reference_count',
            field=models.PositiveIntegerField(help_text='Number of deduplicated references', default=1),
        ),
    ]
