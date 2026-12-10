"""按节点启用/停用可选采集器，以及 Windows Packetbeat 默认网卡口径。"""

import uuid
from unittest.mock import patch

import pytest

from apps.log.utils.plugin_controller import Controller
from apps.node_mgmt.models.cloud_region import CloudRegion
from apps.node_mgmt.models.sidecar import Collector, CollectorConfiguration, Node, NodeCollectorConfiguration
from apps.node_mgmt.services.collector_opt_in import CollectorOptInError, disable_for_node, enable_for_node, list_for_node
from apps.node_mgmt.services.sidecar import Sidecar

pytestmark = pytest.mark.django_db


def _region():
    return CloudRegion.objects.create(name=f"cr-optin-{uuid.uuid4().hex[:8]}")


def _node(region, **over):
    suffix = uuid.uuid4().hex[:8]
    data = dict(
        id=f"node-optin-{suffix}",
        name=f"n-{suffix}",
        ip="10.21.0.1",
        operating_system="windows",
        cpu_architecture="x86_64",
        collector_configuration_directory="C:\\fusion-collectors\\generated",
        cloud_region=region,
        capabilities={"collectors": ["Packetbeat"], "install_root": "C:\\fusion-collectors"},
    )
    data.update(over)
    return Node.objects.create(**data)


def _packetbeat(**over):
    data = dict(
        id=f"Packetbeat_{uuid.uuid4().hex[:8]}",
        name="Packetbeat",
        service_type="exec",
        node_operating_system="windows",
        cpu_architecture="x86_64",
        executable_path="C:\\fusion-collectors\\bin\\packetbeat\\packetbeat.exe",
        execute_parameters="-c %s",
        controller_default_run=True,
        default_assign=False,
        default_config={"nats": 'packetbeat.interfaces.device: "${PACKETBEAT_DEVICE}"\n'},
        tags=[],
    )
    data.update(over)
    return Collector.objects.create(**data)


def _with_node_collector(node, collector, env=None):
    """固定住节点选中的采集器与环境变量，避免依赖 DB 里整套预置。"""
    env = env or {"SIDECAR_INPUT_MODE": "nats", "PACKETBEAT_DEVICE": "default_route"}
    return (
        patch.object(Sidecar, "_get_default_collectors_for_node", return_value={collector.name: collector}),
        patch.object(Sidecar, "get_cloud_region_envconfig", return_value=env),
    )


def test_packetbeat_default_device_is_default_route_on_windows():
    assert Sidecar.default_packetbeat_device("windows") == "default_route"
    assert Sidecar.default_packetbeat_device("linux") == "any"
    assert Controller.default_packetbeat_device("windows") == "default_route"
    assert Controller.normalize_packetbeat_device("", "windows") == "default_route"
    assert Controller.normalize_packetbeat_device("0", "windows") == "0"


def test_enable_creates_pre_config_and_binding():
    region = _region()
    node = _node(region)
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1]:
        result = enable_for_node(node.id, "Packetbeat")

    assert result["already_enabled"] is False
    assert result["packetbeat_device"] == "default_route"
    config = CollectorConfiguration.objects.get(collector=collector)
    assert config.is_pre is True
    rendered = Sidecar.render_template(config.config_template, {"PACKETBEAT_DEVICE": Sidecar.default_packetbeat_device("windows")})
    assert 'device: "default_route"' in rendered
    assert NodeCollectorConfiguration.objects.filter(node_id=node.id, collector_config_id=config.id).exists()


def test_enable_is_idempotent_and_refreshes_template():
    region = _region()
    node = _node(region)
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1]:
        enable_for_node(node.id, "Packetbeat")
        result = enable_for_node(node.id, "Packetbeat")

    assert result["already_enabled"] is True
    assert CollectorConfiguration.objects.filter(collector=collector).count() == 1


def test_enable_rejects_collector_not_reported_by_node():
    region = _region()
    node = _node(region, capabilities={"collectors": ["Telegraf"], "install_root": "C:\\fusion-collectors"})
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1], pytest.raises(CollectorOptInError, match="没有上报采集器"):
        enable_for_node(node.id, "Packetbeat")


def test_enable_rejects_node_without_npcap_driver():
    region = _region()
    node = _node(region, capabilities={"collectors": ["Packetbeat"], "drivers": {"npcap": False}})
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1], pytest.raises(CollectorOptInError, match="Npcap"):
        enable_for_node(node.id, "Packetbeat")


def test_enable_allows_node_that_reported_npcap_driver():
    region = _region()
    node = _node(region, capabilities={"collectors": ["Packetbeat"], "drivers": {"npcap": True}})
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1]:
        result = enable_for_node(node.id, "Packetbeat")

    assert result["already_enabled"] is False


def test_enable_rejects_unknown_node():
    with pytest.raises(CollectorOptInError, match="不存在"):
        enable_for_node("node-does-not-exist", "Packetbeat")


def test_disable_unbinds_and_removes_preset_config():
    region = _region()
    node = _node(region)
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1]:
        enable_for_node(node.id, "Packetbeat")
        result = disable_for_node(node.id, "Packetbeat")

    assert result["unbound"] == 1
    assert result["deleted_configs"] == 1
    assert not CollectorConfiguration.objects.filter(collector=collector).exists()
    assert not NodeCollectorConfiguration.objects.filter(node_id=node.id).exists()


def test_disable_keep_config_keeps_template_but_unbinds():
    region = _region()
    node = _node(region)
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1]:
        enable_for_node(node.id, "Packetbeat")
        result = disable_for_node(node.id, "Packetbeat", keep_config=True)

    assert result["unbound"] == 1
    assert result["deleted_configs"] == 0
    assert CollectorConfiguration.objects.filter(collector=collector).exists()


def test_disable_reports_already_disabled():
    region = _region()
    node = _node(region)
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1]:
        result = disable_for_node(node.id, "Packetbeat")

    assert result["already_disabled"] is True


def test_list_for_node_reports_state_flags():
    region = _region()
    node = _node(region)
    collector = _packetbeat()
    guards = _with_node_collector(node, collector)
    with guards[0], guards[1]:
        before = list_for_node(node.id)
        enable_for_node(node.id, "Packetbeat")
        after = list_for_node(node.id)

    assert before == [
        {"collector": "Packetbeat", "collector_id": collector.id, "default_assign": False, "installed": True, "driver_ok": True, "enabled": False}
    ]
    assert after[0]["enabled"] is True
