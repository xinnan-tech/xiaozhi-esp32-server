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

// 与 featureManager.INIT_TIMEOUT_MS 保持一致
const INIT_WAIT_MS = 65000;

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
  featureManager.initGeneration = 0;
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
    await vi.advanceTimersByTimeAsync(INIT_WAIT_MS);
    await pending;
    expect(resolved).toBe(true);
    // 失败后允许下次调用重试
    expect(featureManager.initPromise).toBeNull();
  });

  it('初始化失败时 waitForInitialization 返回 false', async () => {
    getPubConfig.mockImplementation(() => {});
    const pending = featureManager.waitForInitialization();
    await vi.advanceTimersByTimeAsync(INIT_WAIT_MS);
    expect(await pending).toBe(false);
  });

  it('超时后晚到的成功响应不会写入缓存，也不会改动内存配置', async () => {
    let lateSuccess;
    getPubConfig.mockImplementation((ok) => {
      lateSuccess = ok;
    });
    const pending = featureManager.waitForInitialization();
    await vi.advanceTimersByTimeAsync(INIT_WAIT_MS);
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

  it('慢网络下 30 秒后才返回的成功响应不应被提前判超时', async () => {
    let lateSuccess;
    getPubConfig.mockImplementation((ok) => {
      lateSuccess = ok;
    });
    const pending = featureManager.waitForInitialization();
    await vi.advanceTimersByTimeAsync(30000);
    lateSuccess(successBody());
    expect(await pending).toBe(true);
    expect(featureManager.getConfig().mcpAccessPoint).toBe(true);
  });

  it('saveConfig 后重新拉取的时间点晚于旧请求时，旧响应不会覆盖新配置', async () => {
    const okCallbacks = [];
    getPubConfig.mockImplementation((ok) => {
      okCallbacks.push(ok);
    });

    // 旧的初始化请求在途
    const oldPending = featureManager.waitForInitialization();
    expect(okCallbacks.length).toBe(1);

    // 保存配置触发 updateParam 成功后重新拉取
    const api = (await import('@/apis/api')).default;
    api.admin.updateParam.mockImplementation((param, ok) => ok({ code: 0 }));
    featureManager.saveConfig(features({ mcpAccessPoint: { enabled: false }, voiceClone: { enabled: true } }));
    await vi.advanceTimersByTimeAsync(0);
    expect(okCallbacks.length).toBe(2);

    // 新请求先返回：mcpAccessPoint 开、voiceClone 关
    okCallbacks[1](successBody(features({ mcpAccessPoint: { enabled: true }, voiceClone: { enabled: false } })));
    await vi.advanceTimersByTimeAsync(0);
    expect(featureManager.getConfig().mcpAccessPoint).toBe(true);
    expect(featureManager.getConfig().voiceClone).toBe(false);

    // 旧请求晚到：应被丢弃，不写缓存也不改内存配置
    okCallbacks[0](successBody(features({ mcpAccessPoint: { enabled: false }, voiceClone: { enabled: true } })));
    await oldPending;
    expect(featureManager.getConfig().mcpAccessPoint).toBe(true);
    expect(featureManager.getConfig().voiceClone).toBe(false);
    const cached = JSON.parse(localStorage.getItem('pubConfig'));
    expect(cached.systemWebMenu.features.mcpAccessPoint.enabled).toBe(true);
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
