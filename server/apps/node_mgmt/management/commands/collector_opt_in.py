from django.core.management import BaseCommand

from apps.node_mgmt.services.collector_opt_in import CollectorOptInError, disable_for_node, enable_for_node, list_for_node


class Command(BaseCommand):
    help = "按节点启用/停用可选采集器（如 Packetbeat 抓包），默认只查看状态"

    def add_arguments(self, parser):
        parser.add_argument("--node", required=True, help="节点 ID")
        parser.add_argument("--collector", default="Packetbeat", help="采集器名称，默认 Packetbeat")
        action = parser.add_mutually_exclusive_group()
        action.add_argument("--enable", action="store_true", help="启用")
        action.add_argument("--disable", action="store_true", help="停用")
        parser.add_argument("--keep-config", action="store_true", help="停用时保留自动生成的预置配置")

    def handle(self, *args, **options):
        node_id = options["node"]
        collector = options["collector"]
        try:
            if options["enable"]:
                result = enable_for_node(node_id, collector)
                self.stdout.write(f"enabled: {result}")
            elif options["disable"]:
                result = disable_for_node(node_id, collector, keep_config=options["keep_config"])
                self.stdout.write(f"disabled: {result}")
            else:
                for row in list_for_node(node_id):
                    self.stdout.write(
                        f"{row['collector']:<14} default_assign={str(row['default_assign']):<5} "
                        f"installed={str(row['installed']):<5} enabled={row['enabled']}"
                    )
        except CollectorOptInError as exc:
            self.stderr.write(f"error: {exc}")
            raise SystemExit(1)
