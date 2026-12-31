import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';

const getPubConfig = vi.fn();

vi.mock('@/apis/api', () => ({
  default: {
    user: {
      getPubConfig: (...args) => getPubConfig(...args),
    },
    admin: {
      updateParam: vi.fn(),
    },
  },
}));

vi.mock('@/store', () => ({
  default: {
    commit: vi.fn(),
  },
}));

import featureManager from '../src/utils/featureManager.js';

const features = (overrides = {}) => ({
  voiceprintRecognition: { enabled: true },
  voiceClone: { enabled: false },
  knowledgeBase: { enabled: true },
  mcpAccessPoint: { enabled: true },
  vad: { enabled: true },
  asr: { enabled: true },
  addressBook: { enabled: false },
  ...overrides,
});

const successBody = (feats = features()) => ({
  status: 200,
  data: {
    code: 0,
    data: {
      systemWebMenu: { features: feats },
    },
  },
});

function resetManager() {
  const cloned = {};
  Object.keys(featureManager.defaultFeatures).forEach((key) => {
    cloned[key] = { ...featureManager.defaultFeatures[key] };
  });
  featureManager.currentFeatures = cloned;
  featureManager.initialized = false;
  featureManager.fetchSucceeded = false;
  featureManager.initPromise = null;
}

describe('featureManager 初始化健壮性', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    localStorage.clear();
    resetManager();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('请求永远不回调时也会在超时后结算为失败，不会永久挂起', async () => {
    getPubConfig.mockImplementation(() => {}); // 既不 success 也不 fail
    let resolved = false;
    const pending = featureManager.waitForInitialization().then(() => {
      resolved = true;
    });
    await vi.advanceTimersByTimeAsync(10000);
    await pending;
    expect(resolved).toBe(true);
    // 失败后允许下次调用重试
    expect(featureManager.initPromise).toBeNull();
  });

  it('初始化失败时 waitForInitialization 返回 false', async () => {
    getPubConfig.mockImplementation(() => {});
    const pending = featureManager.waitForInitialization();
    await vi.advanceTimersByTimeAsync(10000);
    expect(await pending).toBe(false);
  });

  it('超时后晚到的成功响应不会写入缓存，也不会改动内存配置', async () => {
    let lateSuccess;
    getPubConfig.mockImplementation((ok) => {
      lateSuccess = ok;
    });
    const pending = featureManager.waitForInitialization();
    await vi.advanceTimersByTimeAsync(10000);
    expect(await pending).toBe(false);

    const store = (await import('@/store')).default;
    store.commit.mockClear();
    lateSuccess(successBody());
    expect(store.commit).not.toHaveBeenCalled();
    expect(localStorage.getItem('pubConfig')).toBeNull();
    expect(featureManager.getConfig().mcpAccessPoint).toBe(false);
  });

  it('业务失败（failCallback）时结算并保留可重试能力', async () => {
    getPubConfig.mockImplementation((ok, fail) => fail({ status: 200, data: { code: 500, msg: 'err' } }));
    await featureManager.waitForInitialization();
    expect(featureManager.fetchSucceeded).toBe(false);
    expect(featureManager.getConfig().mcpAccessPoint).toBe(false);
    expect(featureManager.initPromise).toBeNull();

    // 下一次调用（或刷新）能够重新拉取成功
    getPubConfig.mockImplementation((ok) => ok(successBody()));
    const retried = await featureManager.waitForInitialization();
    expect(retried).toBe(true);
    expect(featureManager.getConfig().mcpAccessPoint).toBe(true);
  });

  it('刷新失败时保留上一份有效配置，不会被覆盖为全关', async () => {
    getPubConfig.mockImplementation((ok) => ok(successBody()));
    await featureManager.waitForInitialization();
    expect(featureManager.getConfig().mcpAccessPoint).toBe(true);

    getPubConfig.mockImplementation((ok, fail) => fail({ status: 200, data: { code: 500 } }));
    await featureManager.init();
    expect(featureManager.getConfig().mcpAccessPoint).toBe(true);
    expect(featureManager.getConfig().asr).toBe(true);
  });

  it('缺少的新特性字段会与默认配置合并，不会误判为 false', async () => {
    getPubConfig.mockImplementation((ok) =>
      ok(successBody({ mcpAccessPoint: { enabled: true } })),
    );
    await featureManager.waitForInitialization();
    const config = featureManager.getConfig();
    expect(Object.keys(config).sort()).toEqual([
      'addressBook',
      'asr',
      'knowledgeBase',
      'mcpAccessPoint',
      'vad',
      'voiceClone',
      'voiceprintRecognition',
    ]);
    expect(config.mcpAccessPoint).toBe(true);
    expect(config.vad).toBe(false);
  });
});
