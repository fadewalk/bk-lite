import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import CollectorOptInPanel from '../index';

const apiMocks = vi.hoisted(() => ({
  getCollectorOptIn: vi.fn(),
  toggleCollectorOptIn: vi.fn()
}));

vi.mock('@/app/node-manager/api', () => ({
  default: () => apiMocks
}));

vi.mock('@/utils/i18n', () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const translations: Record<string, string> = {
        'common.operationSuccessful': '操作成功',
        'node-manager.cloudregion.node.optionalCollectors': '可选采集器',
        'node-manager.cloudregion.node.optionalCollectorsHint': '抓包类采集器默认不下发',
        'node-manager.cloudregion.node.optInEnabled': '已启用',
        'node-manager.cloudregion.node.optInDisabled': '未启用',
        'node-manager.cloudregion.node.optInNotInstalled': '未安装采集包',
        'node-manager.cloudregion.node.optInDriverMissing': '缺少 Npcap',
        'node-manager.cloudregion.node.optInDriverHint': '先装 Npcap'
      };
      return translations[key] || key;
    }
  })
}));

vi.mock('@/components/permission', () => ({
  default: ({ children }: React.PropsWithChildren) => <>{children}</>
}));

const baseRow = {
  collector: 'Packetbeat',
  collector_id: 'Packetbeat_windows',
  default_assign: false,
  installed: true,
  driver_ok: true,
  enabled: false
};

describe('CollectorOptInPanel', () => {
  beforeEach(() => {
    apiMocks.getCollectorOptIn.mockReset();
    apiMocks.toggleCollectorOptIn.mockReset();
  });

  afterEach(() => {
    cleanup();
  });

  it('renders optional collector with disabled switch and toggles it on', async () => {
    apiMocks.getCollectorOptIn.mockResolvedValue({ collectors: [baseRow] });
    apiMocks.toggleCollectorOptIn.mockResolvedValue({ enabled: true });

    const onChanged = vi.fn();
    render(<CollectorOptInPanel nodeId="node-1" onChanged={onChanged} />);

    expect(await screen.findByText('可选采集器')).toBeTruthy();
    expect(screen.getByText('未启用')).toBeTruthy();

    fireEvent.click(screen.getByRole('switch'));

    await waitFor(() => {
      expect(apiMocks.toggleCollectorOptIn).toHaveBeenCalledWith('node-1', {
        collector: 'Packetbeat',
        enabled: true
      });
    });
    expect(onChanged).toHaveBeenCalled();
  });

  it('disables the switch when npcap is missing', async () => {
    apiMocks.getCollectorOptIn.mockResolvedValue({
      collectors: [{ ...baseRow, driver_ok: false }]
    });

    render(<CollectorOptInPanel nodeId="node-2" />);

    expect(await screen.findByText('缺少 Npcap')).toBeTruthy();
    expect((screen.getByRole('switch') as HTMLButtonElement).disabled).toBe(true);
  });

  it('hides itself when only default collectors are present', async () => {
    apiMocks.getCollectorOptIn.mockResolvedValue({
      collectors: [{ ...baseRow, collector: 'Telegraf', default_assign: true }]
    });

    const { container } = render(<CollectorOptInPanel nodeId="node-3" />);

    await waitFor(() => {
      expect(apiMocks.getCollectorOptIn).toHaveBeenCalled();
    });
    expect(container.innerHTML).toBe('');
  });
});
