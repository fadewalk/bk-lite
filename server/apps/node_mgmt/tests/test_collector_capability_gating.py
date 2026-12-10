"""采集器默认下发要同时受"策略"和"节点实际装了什么"约束。"""

import uuid

import pytest

from apps.node_mgmt.management.services.node_init.collector_init import import_collector
from apps.node_mgmt.models.cloud_region import CloudRegion
from apps.node_mgmt.models.sidecar import Collector, CollectorConfiguration, Node
from apps.node_mgmt.services.collector_default_backfill import execute_collector_default_backfill
from apps.node_mgmt.services.sidecar import Sidecar

pytestmark = pytest.mark.django_db


def _region():
    return CloudRegion.objects.create(name=f"cr-capability-{uuid.uuid4().hex[:8]}")


def _node(region, suffix="1", **over):
    data = dict(
        id=f"node-capability-{suffix}",
        name=f"n-{suffix}",
        ip=f"10.9.0.{suffix}",
        operating_system="windows",
        cpu_architecture="x86_64",
        collector_configuration_directory="C:\\fusion-collectors\\generated",
        cloud_region=region,
    )
    data.update(over)
    return Node.objects.create(**data)


def _collector(collector_id, name, **over):
    data = dict(
        id=collector_id,
        name=name,
        service_type="exec",
        node_operating_system="windows",
        cpu_architecture="x86_64",
        executable_path=f"C:\\fusion-collectors\\bin\\{name.lower()}.exe",
        execute_parameters="-c %s",
        controller_default_run=True,
        default_assign=True,
        default_config={"nats": "interval = 10"},
        tags=[],
    )
    data.update(over)
    return Collector.objects.create(**data)


def _seed_windows_bundle():
    _collector("Telegraf_windows_cap", "Telegraf")
    _collector("Filebeat_windows_cap", "Filebeat")
    _collector("Packetbeat_windows_cap", "Packetbeat", executable_path="C:\\fusion-collectors\\bin\\packetbeat\\packetbeat.exe", default_assign=False)
    _collector("Winlogbeat_windows_cap", "Winlogbeat", executable_path="C:\\fusion-collectors\\bin\\winlogbeat\\winlogbeat.exe")


def test_default_assign_false_excludes_collector_from_first_contact_defaults():
    region = _region()
    node = _node(region)
    _seed_windows_bundle()

    selected = Sidecar._get_default_collectors_for_node(node)

    assert set(selected) == {"Telegraf", "Filebeat", "Winlogbeat"}


def test_capability_report_limits_defaults_to_installed_binaries():
    region = _region()
    node = _node(region)
    _seed_windows_bundle()

    selected = Sidecar._get_default_collectors_for_node(
        node,
        capabilities={"collectors": ["Telegraf", "Filebeat"], "install_root": "C:\\fusion-collectors"},
    )

    assert set(selected) == {"Telegraf", "Filebeat"}


def test_capability_report_keeps_collectors_installed_outside_install_root():
    region = _region()
    node = _node(region, operating_system="linux")
    _collector("telegraf_linux_cap", "Telegraf", node_operating_system="linux", executable_path="/opt/fusion-collectors/bin/telegraf")
    _collector("snmptrapd_linux_cap", "Snmptrapd", node_operating_system="linux", executable_path="/usr/sbin/snmptrapd")

    selected = Sidecar._get_default_collectors_for_node(
        node,
        capabilities={"collectors": ["Telegraf"], "install_root": "/opt/fusion-collectors"},
    )

    assert set(selected) == {"Telegraf", "Snmptrapd"}


def test_empty_inventory_with_install_root_skips_all_managed_binaries():
    region = _region()
    node = _node(region)
    _seed_windows_bundle()

    selected = Sidecar._get_default_collectors_for_node(
        node,
        capabilities={"collectors": [], "install_root": "C:\\fusion-collectors"},
    )

    assert selected == {}


def test_node_without_capability_report_keeps_legacy_defaults():
    region = _region()
    node = _node(region)
    _seed_windows_bundle()

    selected = Sidecar._get_default_collectors_for_node(node)

    assert "Winlogbeat" in selected


def test_normalize_capabilities_strips_unknown_keys_and_bounds_values():
    normalized = Sidecar.normalize_capabilities(
        {
            "collectors": ["Telegraf", " Telegraf ", "", "Filebeat", 123],
            "drivers": {"npcap": 1},
            "install_root": "C:\\fusion-collectors",
            "unknown": "drop-me",
        }
    )

    assert normalized["collectors"] == ["Telegraf", "Filebeat", "123"]
    assert normalized["drivers"] == {"npcap": True}
    assert normalized["install_root"] == "C:\\fusion-collectors"
    assert "unknown" not in normalized


def test_backfill_skips_opt_in_collector():
    region = _region()
    _node(region)
    import_collector(
        [
            {
                "id": "packetbeat_optin",
                "name": "Packetbeat",
                "service_type": "exec",
                "node_operating_system": "windows",
                "cpu_architecture": "x86_64",
                "executable_path": "C:\\fusion-collectors\\bin\\packetbeat\\packetbeat.exe",
                "execute_parameters": "-c %s",
                "controller_default_run": True,
                "default_assign": False,
                "default_config": {"nats": "packetbeat.interfaces.device: 0"},
                "tags": [],
            }
        ]
    )

    result = execute_collector_default_backfill("packetbeat_optin")

    assert result["created"] == 0
    assert not CollectorConfiguration.objects.filter(collector_id="packetbeat_optin").exists()
