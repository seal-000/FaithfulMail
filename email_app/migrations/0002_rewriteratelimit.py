from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("email_app", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="RewriteRateLimit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("user_key", models.CharField(max_length=64, unique=True)),
                ("day", models.DateField()),
                ("count", models.PositiveIntegerField(default=0)),
            ],
        ),
    ]
