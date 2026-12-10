"""节点级可选采集器开关接口。"""

import uuid
from unittest.mock import patch

import pytest

from apps.node_mgmt.models.cloud_region import CloudRegion
from apps.node_mgmt.models.sidecar import Collector, CollectorConfiguration, Node, NodeCollectorConfiguration
from apps.node_mgmt.services.sidecar import Sidecar

BASE = "/api/v1/node_mgmt"
pytestmark = pytest.mark.django_db


def _region():
    return CloudRegion.objects.create(name=f"cr-optin-api-{uuid.uuid4().hex[:8]}")


def _node(region):
    suffix = uuid.uuid4().hex[:8]
    return Node.objects.create(
        id=f"node-optin-api-{suffix}",
        name=f"n-{suffix}",
        ip="10.22.0.1",
        operating_system="windows",
        cpu_architecture="x86_64",
        collector_configuration_directory="C:\\fusion-collectors\\generated",
        cloud_region=region,
        capabilities={"collectors": ["Packetbeat"], "drivers": {"npcap": True}, "install_root": "C:\\fusion-collectors"},
    )


def _packetbeat():
    return Collector.objects.create(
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


@pytest.fixture
def superuser_client(api_client, authenticated_user, monkeypatch):
    from apps.core.utils.current_team_scope import CurrentTeamDataScope

    authenticated_user.is_superuser = True
    api_client.cookies["current_team"] = "1"
    scope = CurrentTeamDataScope(
        current_team=1,
        data_team_ids=frozenset({1}),
        include_children=False,
        username=authenticated_user.username,
        domain="domain.com",
        is_superuser=True,
    )
    monkeypatch.setattr("apps.node_mgmt.utils.permission.resolve_current_team_data_scope", lambda request: scope)
    monkeypatch.setattr("apps.node_mgmt.utils.permission.get_node_permission", lambda request: {"team": [1], "instance": []})
    return api_client


def test_api_lists_and_toggles_optional_collector(superuser_client):
    region = _region()
    node = _node(region)
    collector = _packetbeat()
    with (
        patch.object(Sidecar, "_get_default_collectors_for_node", return_value={"Packetbeat": collector}),
        patch.object(Sidecar, "get_cloud_region_envconfig", return_value={"SIDECAR_INPUT_MODE": "nats"}),
    ):
        resp = superuser_client.get(f"{BASE}/api/node/{node.id}/collector_opt_in/")
        assert resp.status_code == 200
        rows = resp.json()["data"]["collectors"]
        assert rows[0]["collector"] == "Packetbeat"
        assert rows[0]["enabled"] is False

        resp = superuser_client.post(
            f"{BASE}/api/node/{node.id}/collector_opt_in/",
            {"collector": "Packetbeat", "enabled": True},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["already_enabled"] is False
        assert NodeCollectorConfiguration.objects.filter(node_id=node.id).exists()

        resp = superuser_client.post(
            f"{BASE}/api/node/{node.id}/collector_opt_in/",
            {"collector": "Packetbeat", "enabled": False, "keep_config": True},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["unbound"] == 1
        assert CollectorConfiguration.objects.filter(collector=collector).exists()


def test_api_rejects_non_boolean_enabled(superuser_client):
    region = _region()
    node = _node(region)
    _packetbeat()

    resp = superuser_client.post(
        f"{BASE}/api/node/{node.id}/collector_opt_in/",
        {"collector": "Packetbeat", "enabled": "yes"},
        format="json",
    )

    assert resp.status_code == 400
    assert "布尔" in resp.json()["message"]
