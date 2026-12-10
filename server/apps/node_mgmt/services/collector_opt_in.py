"""按节点启用/停用可选采集器。

可选采集器指 `default_assign=False` 的预置项，目前是 Packetbeat：二进制在包里，
但首次纳管不下发，必须由人明确同意（装驱动、允许抓流量）后才启用。
"""

from django.db import IntegrityError, transaction

from apps.core.logger import node_mgmt_logger as logger
from apps.node_mgmt.models.sidecar import Collector, CollectorConfiguration, Node, NodeCollectorConfiguration
from apps.node_mgmt.services.sidecar import Sidecar
from apps.node_mgmt.services.sidecar_cache import invalidate_node_configuration_etags


class CollectorOptInError(Exception):
    """节点或采集器不满足启用条件。"""


def _get_node(node_id: str) -> Node:
    node = Node.objects.filter(id=node_id).first()
    if node is None:
        raise CollectorOptInError(f"节点 {node_id} 不存在")
    return node


def _resolve_collector(node: Node, collector_name: str) -> Collector:
    selected = Sidecar._get_default_collectors_for_node(node, include_opt_in=True)
    collector = selected.get(collector_name)
    if collector is None:
        candidates = sorted(Collector.objects.filter(node_operating_system=node.operating_system).values_list("name", flat=True).distinct())
        raise CollectorOptInError(
            f"节点 {node.id}（{node.operating_system}/{node.cpu_architecture or 'x86_64'}）没有可用的采集器 {collector_name}；"
            f"同系统可用：{', '.join(candidates) or '无'}"
        )
    return collector


def _is_installed(node: Node, collector: Collector) -> bool:
    return Sidecar._collector_available_on_node(collector, node.capabilities)


def _check_driver(node: Node, collector: Collector) -> None:
    """抓包类采集器还依赖内核驱动，节点明确上报缺失时不要放行。"""
    if not _driver_ready(node, collector):
        raise CollectorOptInError(f"节点 {node.id} 未检测到 Npcap 驱动，先安装 Npcap 再启用 {collector.name}")


def _driver_ready(node: Node, collector: Collector) -> bool:
    """只看节点明确上报的驱动状态；没有上报时按可用处理。"""
    if collector.name.lower() != "packetbeat" or node.operating_system != "windows":
        return True
    capabilities = node.capabilities if isinstance(node.capabilities, dict) else {}
    drivers = capabilities.get("drivers")
    if not isinstance(drivers, dict):
        return True
    return bool(drivers.get("npcap"))


def enable_for_node(node_id: str, collector_name: str) -> dict:
    """给单个节点启用可选采集器。已启用时只做模板刷新。"""
    node = _get_node(node_id)
    collector = _resolve_collector(node, collector_name)

    if not _is_installed(node, collector):
        raise CollectorOptInError(f"节点 {node.id} 没有上报采集器 {collector.name} 的二进制，先安装采集包或确认 executable_path")
    if not collector.default_config:
        raise CollectorOptInError(f"采集器 {collector.name} 缺少 default_config，无法生成预置配置")
    _check_driver(node, collector)

    existed = NodeCollectorConfiguration.objects.filter(
        node_id=node.id,
        collector_config__collector_id=collector.id,
    ).exists()

    try:
        Sidecar.create_default_config(
            node,
            [],
            capabilities=node.capabilities,
            only=[collector.name],
            include_opt_in=True,
        )
    except IntegrityError as exc:
        raise CollectorOptInError(f"节点 {node.id} 的 {collector.name} 配置创建冲突：{exc}") from exc

    bound = NodeCollectorConfiguration.objects.filter(
        node_id=node.id,
        collector_config__collector_id=collector.id,
    ).exists()
    if not bound:
        raise CollectorOptInError(f"节点 {node.id} 已有 {collector.name} 的自定义配置但未绑定，请在配置页手动应用，避免覆盖")

    invalidate_node_configuration_etags([node.id])
    config = CollectorConfiguration.objects.filter(nodes=node, collector=collector).order_by("-is_pre", "id").values("id", "name", "is_pre").first()
    logger.info(
        "collector opt-in enabled node_id=%s collector=%s config=%s already_bound=%s",
        node.id,
        collector.name,
        (config or {}).get("id", ""),
        existed,
    )
    return {
        "node_id": node.id,
        "collector": collector.name,
        "collector_id": collector.id,
        "config_id": (config or {}).get("id", ""),
        "already_enabled": existed,
        "packetbeat_device": Sidecar.default_packetbeat_device(node.operating_system) if collector.name == "Packetbeat" else "",
    }


def disable_for_node(node_id: str, collector_name: str, *, keep_config: bool = False) -> dict:
    """停用节点上的可选采集器：解除绑定，默认同时删掉自动生成的预置配置。"""
    node = _get_node(node_id)
    collector = _resolve_collector(node, collector_name)

    configs = list(CollectorConfiguration.objects.filter(collector=collector, nodes=node).values("id", "name", "is_pre"))
    config_ids = [item["id"] for item in configs]

    with transaction.atomic():
        removed = NodeCollectorConfiguration.objects.filter(node_id=node.id, collector_config_id__in=config_ids).delete()[0]
        deleted_configs = 0
        if not keep_config:
            for item in configs:
                shared = NodeCollectorConfiguration.objects.filter(collector_config_id=item["id"]).exclude(node_id=node.id).exists()
                if shared:
                    continue
                CollectorConfiguration.objects.filter(id=item["id"], is_pre=True).delete()
                deleted_configs += 1

    invalidate_node_configuration_etags([node.id])
    logger.info(
        "collector opt-in disabled node_id=%s collector=%s unbound=%s deleted_configs=%s",
        node.id,
        collector.name,
        removed,
        deleted_configs,
    )
    return {
        "node_id": node.id,
        "collector": collector.name,
        "unbound": removed,
        "deleted_configs": deleted_configs,
        "already_disabled": removed == 0 and deleted_configs == 0,
    }


def list_for_node(node_id: str) -> list:
    """节点上可选采集器的启用状态，供 CLI/接口展示。"""
    node = _get_node(node_id)
    selected = Sidecar._get_default_collectors_for_node(node, include_opt_in=True)
    bound_names = set(NodeCollectorConfiguration.objects.filter(node_id=node.id).values_list("collector_config__collector__name", flat=True))
    rows = []
    for name, collector in sorted(selected.items()):
        rows.append(
            {
                "collector": name,
                "collector_id": collector.id,
                "default_assign": collector.default_assign,
                "installed": _is_installed(node, collector),
                "driver_ok": _driver_ready(node, collector),
                "enabled": name in bound_names,
            }
        )
    return rows
