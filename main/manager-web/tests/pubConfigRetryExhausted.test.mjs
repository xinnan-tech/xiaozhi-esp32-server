import { describe, it, expect, beforeEach, vi } from 'vitest';

const clearRequestTime = vi.hoisted(() => vi.fn());
const reAjaxFun = vi.hoisted(() => vi.fn());
const networkFailHandler = vi.hoisted(() => ({ fn: null }));

vi.mock('../src/apis/httpRequest', () => ({
  default: {
    clearRequestTime,
    reAjaxFun,
    sendRequest: () => {
      const chain = {
        url: () => chain,
        method: () => chain,
        data: () => chain,
        success: () => chain,
        fail: () => chain,
        networkFail: (fn) => {
          networkFailHandler.fn = fn;
          return chain;
        },
        send: () => chain,
      };
      return chain;
    },
  },
}));
vi.mock('../src/apis/api', () => ({ getServiceUrl: () => 'http://test' }));

import userApi from '../src/apis/module/user.js';

describe('getPubConfig 重试耗尽', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    networkFailHandler.fn = null;
  });

  it('重试耗尽时清零计时并回调 failCallback', () => {
    const failCallback = vi.fn();
    userApi.getPubConfig(vi.fn(), failCallback);
    expect(networkFailHandler.fn).toBeTypeOf('function');

    let gaveUp;
    reAjaxFun.mockImplementation((fn, onGiveUp) => {
      gaveUp = onGiveUp;
    });
    networkFailHandler.fn({ status: 500 });
    expect(gaveUp).toBeTypeOf('function');

    gaveUp();
    expect(clearRequestTime).toHaveBeenCalledTimes(1);
    expect(failCallback).toHaveBeenCalledTimes(1);
  });
});
