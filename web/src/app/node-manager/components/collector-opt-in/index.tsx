'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { message, Switch, Tag, Tooltip } from 'antd';
import {
  CheckCircleFilled,
  ExclamationCircleFilled,
  InboxOutlined,
  MinusCircleFilled
} from '@ant-design/icons';
import { useTranslation } from '@/utils/i18n';
import useNodeManagerApi from '@/app/node-manager/api';
import PermissionWrapper from '@/components/permission';

export interface OptionalCollectorRow {
  collector: string;
  collector_id: string;
  default_assign: boolean;
  installed: boolean;
  driver_ok: boolean;
  enabled: boolean;
}

interface CollectorOptInPanelProps {
  nodeId?: string | number;
  onChanged?: () => void;
}

/**
 * 可选采集器开关：只展示 default_assign=false 的采集器（目前是 Packetbeat）。
 * 启用/停用都走服务端 /collector_opt_in/ 接口，避免前端直接改配置绑定。
 */
const CollectorOptInPanel: React.FC<CollectorOptInPanelProps> = ({
  nodeId,
  onChanged
}) => {
  const { t } = useTranslation();
  const apiRef = useRef(useNodeManagerApi());
  const [rows, setRows] = useState<OptionalCollectorRow[]>([]);
  const [pending, setPending] = useState<string>('');

  const load = useCallback(async () => {
    if (nodeId === undefined || nodeId === null || nodeId === '') {
      setRows([]);
      return;
    }
    try {
      const res = await apiRef.current.getCollectorOptIn(String(nodeId));
      setRows(((res as { collectors?: OptionalCollectorRow[] })?.collectors ||
        []) as OptionalCollectorRow[]);
    } catch {
      // 没有操作权限或接口不可用时整块隐藏，不影响原有详情
      setRows([]);
    }
  }, [nodeId]);

  useEffect(() => {
    void load();
  }, [load]);

  const optionalCollectors = useMemo(
    () => rows.filter((row) => row.default_assign === false),
    [rows]
  );

  if (optionalCollectors.length === 0) {
    return null;
  }

  const statusMeta = (row: OptionalCollectorRow) => {
    if (!row.installed) {
      return {
        text: t('node-manager.cloudregion.node.optInNotInstalled'),
        color: 'default',
        icon: <InboxOutlined />
      };
    }
    if (!row.driver_ok) {
      return {
        text: t('node-manager.cloudregion.node.optInDriverMissing'),
        color: 'orange',
        icon: <ExclamationCircleFilled />
      };
    }
    return row.enabled
      ? {
        text: t('node-manager.cloudregion.node.optInEnabled'),
        color: 'green',
        icon: <CheckCircleFilled />
      }
      : {
        text: t('node-manager.cloudregion.node.optInDisabled'),
        color: 'default',
        icon: <MinusCircleFilled />
      };
  };

  const handleToggle = async (row: OptionalCollectorRow, checked: boolean) => {
    setPending(row.collector);
    try {
      await apiRef.current.toggleCollectorOptIn(String(nodeId), {
        collector: row.collector,
        enabled: checked
      });
      message.success(t('common.operationSuccessful'));
      await load();
      onChanged?.();
    } finally {
      setPending('');
    }
  };

  return (
    <div className="mb-4 rounded border border-[var(--color-border-1)] bg-[var(--color-bg-1)] p-3">
      <div className="mb-1 font-medium text-[14px]">
        {t('node-manager.cloudregion.node.optionalCollectors')}
      </div>
      <div className="mb-2 text-[12px] text-[var(--color-text-3)]">
        {t('node-manager.cloudregion.node.optionalCollectorsHint')}
      </div>
      <div className="space-y-2">
        {optionalCollectors.map((row) => {
          const meta = statusMeta(row);
          const disabled = !row.installed || !row.driver_ok;
          return (
            <div
              key={row.collector}
              className="flex items-center justify-between gap-3"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-sm">
                  <span className="truncate">{row.collector}</span>
                  <Tag color={meta.color} className="mr-0" icon={meta.icon}>
                    {meta.text}
                  </Tag>
                </div>
                {!row.driver_ok && (
                  <div className="mt-1 text-[12px] text-[var(--color-text-3)]">
                    {t('node-manager.cloudregion.node.optInDriverHint')}
                  </div>
                )}
              </div>
              <PermissionWrapper requiredPermissions={['OperateCollector']}>
                <Tooltip
                  title={
                    disabled
                      ? meta.text
                      : row.enabled
                        ? t('node-manager.cloudregion.node.optInSwitchOff')
                        : t('node-manager.cloudregion.node.optInSwitchOn')
                  }
                >
                  <Switch
                    size="small"
                    checked={row.enabled}
                    disabled={disabled}
                    loading={pending === row.collector}
                    onChange={(checked) => void handleToggle(row, checked)}
                  />
                </Tooltip>
              </PermissionWrapper>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default CollectorOptInPanel;
