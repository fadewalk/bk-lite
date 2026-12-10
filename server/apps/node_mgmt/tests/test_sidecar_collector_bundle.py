import base64

import pytest

from apps.node_mgmt.models import Node, PackageVersion
from apps.node_mgmt.models.cloud_region import CloudRegion
from apps.node_mgmt.utils.token_auth import generate_node_token

BASE = "/api/v1/node_mgmt/open_api/node/sidecar/collector_bundle"


def _auth(token: str) -> str:
    return "Basic " + base64.b64encode(f"{token}:unused".encode()).decode()


@pytest.mark.django_db
def test_collector_bundle_returns_latest_controller_package(api_client):
    region = CloudRegion.objects.create(name="bundle-region")
    node = Node.objects.create(
        id="bundle-node",
        name="bundle-node",
        ip="127.0.0.1",
        operating_system="linux",
        cpu_architecture="x86_64",
        collector_configuration_directory="/opt/fusion-collectors/generated",
        metrics={},
        status={},
        tags=[],
        log_file_list=[],
        cloud_region=region,
    )
    PackageVersion.objects.create(
        type="controller", os="linux", cpu_architecture="x86_64", object="Controller",
        version="5.0.0", name="fusion-collectors-5.0.0.zip", sha256="a" * 64, status="ready",
    )
    latest = PackageVersion.objects.create(
        type="controller", os="linux", cpu_architecture="x86_64", object="Controller",
        version="5.0.1", name="fusion-collectors-5.0.1.zip", sha256="b" * 64, status="ready",
    )
    token = generate_node_token(node.id, node.ip, "test")
    api_client.credentials(HTTP_AUTHORIZATION=_auth(token))
    resp = api_client.get(f"{BASE}?node_id={node.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["version"] == "5.0.1"
    assert body["package_id"] == latest.id
    assert body["sha256"] == "b" * 64
    assert "token=" in body["bundle_url"]


@pytest.mark.django_db
def test_collector_bundle_rejects_missing_package(api_client):
    region = CloudRegion.objects.create(name="bundle-region-empty")
    node = Node.objects.create(
        id="bundle-node-empty",
        name="bundle-node-empty",
        ip="127.0.0.1",
        operating_system="linux",
        cpu_architecture="x86_64",
        collector_configuration_directory="/opt/fusion-collectors/generated",
        metrics={},
        status={},
        tags=[],
        log_file_list=[],
        cloud_region=region,
    )
    token = generate_node_token(node.id, node.ip, "test")
    api_client.credentials(HTTP_AUTHORIZATION=_auth(token))
    resp = api_client.get(f"{BASE}?node_id={node.id}")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_collector_bundle_download_url_accepts_token(api_client, monkeypatch):
    region = CloudRegion.objects.create(name="bundle-download-region")
    node = Node.objects.create(
        id="bundle-download-node",
        name="bundle-download-node",
        ip="127.0.0.2",
        operating_system="linux",
        cpu_architecture="x86_64",
        collector_configuration_directory="/opt/fusion-collectors/generated",
        metrics={},
        status={},
        tags=[],
        log_file_list=[],
        cloud_region=region,
    )
    package = PackageVersion.objects.create(
        type="controller", os="linux", cpu_architecture="x86_64", object="Controller",
        version="5.0.2", name="fusion-collectors-5.0.2.zip", sha256="c" * 64, status="ready",
    )
    token = generate_node_token(node.id, node.ip, "test")
    api_client.credentials(HTTP_AUTHORIZATION=_auth(token))
    resp = api_client.get(f"{BASE}?node_id={node.id}")
    assert resp.status_code == 200
    bundle_url = resp.json()["bundle_url"]

    # The test suite replaces Django cache with DummyCache, so the real
    # token cannot survive between the two requests. Keep the URL/token
    # contract check and stub only the cache lookup.
    monkeypatch.setattr(
        "apps.node_mgmt.views.sidecar.InstallTokenService.validate_and_get_download_token_data",
        staticmethod(lambda token: {"package_id": package.id, "node_id": node.id}),
    )
    monkeypatch.setattr(
        "apps.node_mgmt.views.sidecar.PackageService.download_file_streaming",
        staticmethod(lambda obj: (iter([b"bundle-bytes"]), obj.name)),
    )
    download = api_client.get(bundle_url)
    assert download.status_code == 200
    assert b"".join(download.streaming_content) == b"bundle-bytes"
