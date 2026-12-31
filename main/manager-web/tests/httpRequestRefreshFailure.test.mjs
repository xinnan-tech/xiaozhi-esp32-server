import { describe, it, expect, beforeEach, vi } from 'vitest';

const storeMock = vi.hoisted(() => ({
  getters: { getToken: null },
  commit: vi.fn(),
}));

const showDangerMock = vi.hoisted(() => vi.fn());
const showWarningMock = vi.hoisted(() => vi.fn());
const goToPageMock = vi.hoisted(() => vi.fn());

vi.mock('flyio/dist/npm/fly', () => ({
  default: class FlyMock {
    constructor() {
      this.config = {};
      this.request = vi.fn((url) => {
        if (url.includes('/user/refresh')) {
          return Promise.reject(new Error('refresh rejected'));
        }
        return Promise.resolve({ status: 200, data: { code: 0, data: {} } });
      });
    }
  },
}));

vi.mock('../src/store/index', () => ({ default: storeMock }));
vi.mock('../src/utils/constant', () => ({ default: { PAGE: { LOGIN: '/login' } } }));
vi.mock('../src/apis/api', () => ({ getServiceUrl: () => 'http://test' }));
vi.mock('../src/utils/index', () => ({
  goToPage: (...args) => goToPageMock(...args),
  isNotNull: (v) => v !== null && v !== undefined && v !== '',
  showDanger: (...args) => showDangerMock(...args),
  showWarning: (...args) => showWarningMock(...args),
}));
vi.mock('../src/i18n/index', () => ({ default: { locale: 'zh_CN' } }));

import RequestService from '../src/apis/httpRequest.js';

describe('httpRequest silent refresh 失败结算', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    // token 快过期 -> 触发 silent refresh；refresh 必然失败
    localStorage.setItem(
      'token',
      JSON.stringify({ token: 'expired-token', expire: 60, _localStoredAt: Date.now() }),
    );
    storeMock.getters.getToken = JSON.stringify({ token: 'expired-token', expire: 60 });
  });

  it('refresh 失败时通过 failCallback 结算等待中的请求，不吞异常', async () => {
    const success = vi.fn();
    const fail = vi.fn();

    RequestService.sendRequest()
      .url('http://test/user/pub-config')
      .method('GET')
      .success(success)
      .fail(fail)
      .send();

    await vi.waitFor(() => expect(fail).toHaveBeenCalledTimes(1));
    expect(success).not.toHaveBeenCalled();
    expect(fail.mock.calls[0][0].status).toBe(401);
    expect(storeMock.commit).toHaveBeenCalledWith('clearAuth');
  });

  it('refresh 失败且只有 networkFail 时不进入重试链路', async () => {
    const success = vi.fn();
    const networkFail = vi.fn();

    RequestService.sendRequest()
      .url('http://test/user/info')
      .method('GET')
      .success(success)
      .networkFail(networkFail)
      .send();

    await vi.waitFor(() => expect(showDangerMock).toHaveBeenCalledTimes(1));
    expect(networkFail).not.toHaveBeenCalled();
    expect(showWarningMock).not.toHaveBeenCalled();
    expect(success).not.toHaveBeenCalled();
    expect(storeMock.commit).toHaveBeenCalledWith('clearAuth');
  });
});
