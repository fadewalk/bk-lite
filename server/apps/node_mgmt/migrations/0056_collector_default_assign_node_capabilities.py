from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("node_mgmt", "0055_alter_collectoractiontask_action"),
    ]

    operations = [
        migrations.AddField(
            model_name="collector",
            name="default_assign",
            field=models.BooleanField(default=True, verbose_name="首次纳管默认下发"),
        ),
        migrations.AddField(
            model_name="node",
            name="capabilities",
            field=models.JSONField(blank=True, default=dict, verbose_name="节点能力上报"),
        ),
    ]
