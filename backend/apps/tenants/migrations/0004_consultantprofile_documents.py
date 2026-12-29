import apps.tenants.models
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tenants', '0003_consultantprofile'),
    ]

    operations = [
        migrations.AddField(
            model_name='consultantprofile',
            name='cv_file',
            field=models.FileField(
                blank=True,
                max_length=255,
                upload_to=apps.tenants.models.consultant_document_upload_path,
            ),
        ),
        migrations.AddField(
            model_name='consultantprofile',
            name='experience_file',
            field=models.FileField(
                blank=True,
                max_length=255,
                upload_to=apps.tenants.models.consultant_document_upload_path,
            ),
        ),
        migrations.AddField(
            model_name='consultantprofile',
            name='license_file',
            field=models.FileField(
                blank=True,
                max_length=255,
                upload_to=apps.tenants.models.consultant_document_upload_path,
            ),
        ),
    ]
